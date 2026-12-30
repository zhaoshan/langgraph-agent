"""阶段 0 Spike A：LangGraph OSS 核心原语验证（本地 Postgres + pgvector）。

验证项：
1. StateGraph + typed state/reducer + Command 路由 + Send 扇出
2. AsyncPostgresSaver（checkpointer）+ AsyncPostgresStore（pgvector 语义搜索）
3. astream(stream_mode=[...], version="v2")：values/updates/messages/custom/tasks
4. interrupt() + response_schema + Command(resume=...) 恢复
5. get_state_history + update_state(as_node=...) fork 时间旅行
6. LangChain 1.x create_agent + 内置 middleware（ModelCallLimit/ToolError/ToolRetry/Summarization）
7. RetryPolicy 节点重试

运行：
    cd langgraph-agent-runtime
    .venv/bin/python spikes/spike_phase0.py
环境变量（可选）：
    DATABASE_URL（默认本地 compose: postgresql://langgraph:langgraph_dev_password@127.0.0.1:5433/langgraph_agent）
"""

from __future__ import annotations

import asyncio
import json
import operator
import os
import uuid
from typing import Annotated, Any, Literal, TypedDict
from urllib.parse import quote

from langchain.agents import create_agent
from langchain.agents.middleware import (
    ModelCallLimitMiddleware,
    SummarizationMiddleware,
    ToolErrorMiddleware,
    ToolRetryMiddleware,
)
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.runtime import Runtime
from langgraph.store.postgres.aio import AsyncPostgresStore
from langgraph.types import Command, RetryPolicy, Send, interrupt
from pydantic import BaseModel

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://langgraph:langgraph_dev_password@127.0.0.1:5433/langgraph_agent",
)


def with_search_path(url: str, schema: str) -> str:
    sep = "&" if "?" in url else "?"
    # 保留 public 以可见 vector 扩展类型
    return f"{url}{sep}options={quote(f'-csearch_path={schema},public')}"


class ApprovalDecision(BaseModel):
    approved: bool
    note: str | None = None


class AgentState(TypedDict):
    messages: Annotated[list[Any], add_messages]
    query: str
    intent: str
    docs: Annotated[list[str], operator.add]
    approved: bool
    approval_note: str


# ---------------------------------------------------------------- nodes
async def load_context(state: AgentState, runtime: Runtime) -> dict[str, Any]:
    """从 Store 读用户画像 + 发自定义流式事件。"""
    writer = get_stream_writer()
    writer({"event": "progress", "stage": "load_context", "percent": 10})
    store = runtime.store
    profile = None
    if store is not None:
        item = await store.aget(("user", "u_spike", "profile"), "basic")
        profile = item.value if item else None
    docs = [f"profile:{profile['text']}"] if profile and "text" in profile else []
    return {
        "intent": "account" if "账户" in state.get("query", "") else "knowledge",
        "query": state.get("query", ""),
        "docs": docs,
    }


def classify(state: AgentState) -> Command[Literal["knowledge", "account"]]:
    """Command 路由（同时可 update state + goto）。"""
    if state.get("intent") == "account":
        return Command(update={"docs": ["account_guide"]}, goto="account")
    return Command(goto="knowledge")


async def knowledge(state: AgentState) -> dict[str, Any]:
    model = FakeListChatModel(responses=["根据知识库，提前结清需在 App 内提交申请。"])
    result = await model.ainvoke([HumanMessage(content=state["query"])])
    return {"messages": [result], "docs": ["kb_doc:提前结清政策"]}


async def account(state: AgentState) -> dict[str, Any]:
    model = FakeListChatModel(responses=["已查询到您的账户信息，请确认是否执行操作。"])
    result = await model.ainvoke([HumanMessage(content=state["query"])])
    return {"messages": [result], "docs": ["account:balance=1000"]}


def approval(state: AgentState) -> dict[str, Any]:
    """interrupt + response_schema：节点恢复时会从头重跑（此节点无副作用）。"""
    decision = interrupt(
        {"question": "是否批准执行该操作？", "query": state["query"], "docs": state["docs"]},
        response_schema=ApprovalDecision,
    )
    return {"approved": bool(decision.approved), "approval_note": decision.note or ""}


def finalize(state: AgentState) -> dict[str, Any]:
    writer = get_stream_writer()
    writer({"event": "progress", "stage": "finalize", "percent": 100})
    text = "操作已批准并完成。" if state.get("approved") else "操作未批准。"
    return {"messages": [AIMessage(content=text)]}


def build_graph(checkpointer, store):
    builder = StateGraph(AgentState)
    builder.add_node("load_context", load_context)
    builder.add_node("classify", classify)
    builder.add_node("knowledge", knowledge, retry_policy=RetryPolicy(max_attempts=2))
    builder.add_node("account", account)
    builder.add_node("approval", approval)
    builder.add_node("finalize", finalize)
    builder.add_edge(START, "load_context")
    builder.add_edge("load_context", "classify")
    builder.add_edge("knowledge", "approval")
    builder.add_edge("account", "approval")
    builder.add_edge("approval", "finalize")
    builder.add_edge("finalize", END)
    return builder.compile(checkpointer=checkpointer, store=store)


# ---------------------------------------------------------------- Send fan-out mini graph
class FanState(TypedDict):
    subjects: list[str]
    results: Annotated[list[str], operator.add]


def fan_out(state: FanState):
    return [Send("worker", {"subject": s}) for s in state["subjects"]]


def worker(state: dict[str, Any]) -> dict[str, Any]:
    return {"results": [f"done:{state['subject']}"]}


def build_fanout_graph():
    b = StateGraph(FanState)
    b.add_node("worker", worker)
    b.add_conditional_edges(START, fan_out, ["worker"])
    b.add_edge("worker", END)
    return b.compile()


# ---------------------------------------------------------------- fake embeddings (no external calls)
def fake_embed(texts: list[str]) -> list[list[float]]:
    dims = 8
    vecs = []
    for t in texts:
        v = [0.0] * dims
        for ch in t:
            v[ord(ch) % dims] += 1.0
        norm = sum(x * x for x in v) ** 0.5 or 1.0
        vecs.append([x / norm for x in v])
    return vecs


async def collect_stream(graph, stream_input, config):
    parts: list[dict[str, Any]] = []
    interrupts: list[Any] = []
    async for part in graph.astream(
        stream_input,
        config,
        stream_mode=["updates", "values", "messages", "custom", "tasks"],
        version="v2",
        subgraphs=False,
    ):
        ptype = part.get("type")
        parts.append(ptype)
        if part.get("interrupts"):
            interrupts.extend(part["interrupts"])
        if ptype == "custom":
            pass
    return parts, interrupts


async def main() -> dict[str, Any]:
    summary: dict[str, Any] = {}
    cp_url = with_search_path(DATABASE_URL, "lg_checkpoints")
    st_url = with_search_path(DATABASE_URL, "lg_store")

    async with AsyncPostgresSaver.from_conn_string(cp_url) as saver:
        await saver.setup()
        async with AsyncPostgresStore.from_conn_string(
            st_url,
            index={"dims": 8, "embed": fake_embed, "fields": ["text"], "distance_type": "cosine"},
        ) as store:
            await store.setup()
            graph = build_graph(saver, store)

            # ---- Store：写入 + 语义搜索
            await store.aput(("user", "u_spike", "profile"), "basic", {"text": "客户偏好手机银行，关注提前结清"})
            await store.aput(("user", "u_spike", "memories"), "m1", {"text": "i love pizza"})
            await store.aput(("user", "u_spike", "memories"), "m2", {"text": "账户余额查询偏好"})
            hits = await store.asearch(("user", "u_spike", "memories"), query="pizza", limit=2)
            summary["store_semantic_search"] = [h.key for h in hits]
            summary["store_get"] = (await store.aget(("user", "u_spike", "profile"), "basic")).value

            # ---- 1) 首次运行：流式到 interrupt 暂停
            thread_id = f"spike-{uuid.uuid4().hex[:8]}"
            config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 25}
            input_state = {"messages": [HumanMessage("我想提前结清，怎么办理？")], "query": "我想提前结清，怎么办理？"}

            parts1, interrupts1 = await collect_stream(graph, input_state, config)
            summary["stream_part_types"] = sorted(set(parts1))
            summary["interrupt_payloads"] = [getattr(i, "value", i) for i in interrupts1]
            summary["response_schema_present"] = bool(interrupts1 and getattr(interrupts1[0], "response_schema", None))

            snap_paused = await graph.aget_state(config)
            summary["paused_next"] = list(snap_paused.next)
            summary["paused_values_keys"] = sorted(snap_paused.values.keys())
            assert interrupts1, "expected interrupt at approval node"

            # ---- 2) resume（Command(resume=...)）
            parts2, _ = await collect_stream(
                graph, Command(resume={"approved": True, "note": "approved by spike"}), config
            )
            summary["resume_part_types"] = sorted(set(parts2))
            snap_done = await graph.aget_state(config)
            summary["approved"] = snap_done.values.get("approved")
            summary["final_messages"] = [m.content for m in snap_done.values.get("messages", [])]
            summary["resume_next"] = list(snap_done.next)
            assert snap_done.values.get("approved") is True

            # ---- 3) 时间旅行：历史 + fork
            history = [s async for s in graph.aget_state_history(config)]
            summary["history_checkpoints"] = len(history)
            # 选一个很早的 checkpoint（next == ('load_context',)）作为 fork 点：
            # 从 load_context 之前分叉并改 query，让 load_context 重新计算 intent
            target = next((s for s in history if "load_context" in (s.next or ())), None)
            if target is None:
                target = next((s for s in history if "classify" in (s.next or ())), None)
            assert target is not None, "expected checkpoint before load_context/classify"
            fork_config = await graph.aupdate_state(target.config, {"query": "查询账户余额"})
            parts3, interrupts3 = await collect_stream(graph, None, fork_config)
            fork_state = await graph.aget_state(config)
            summary["fork_query"] = fork_state.values.get("query")
            summary["fork_intent"] = fork_state.values.get("intent")
            summary["fork_paused_at_interrupt"] = bool(interrupts3)
            summary["fork_part_types"] = sorted(set(parts3))
            history_after = [s async for s in graph.aget_state_history(config)]
            summary["history_checkpoints_after_fork"] = len(history_after)

            # ---- 4) Send 扇出
            fan_graph = build_fanout_graph()
            fan_out_result = await fan_graph.ainvoke({"subjects": ["a", "b", "c"], "results": []})
            summary["send_fanout_results"] = sorted(fan_out_result["results"])

            # ---- 5) RetryPolicy（第一次失败，第二次成功）
            attempts = {"n": 0}

            def flaky(state: dict[str, Any]) -> dict[str, Any]:
                attempts["n"] += 1
                if attempts["n"] == 1:
                    raise ConnectionError("transient")
                return {"ok": True}

            class RetryState(TypedDict):
                ok: bool

            rb = StateGraph(RetryState)
            rb.add_node("flaky", flaky, retry_policy=RetryPolicy(max_attempts=2, initial_interval=0.01))
            rb.add_edge(START, "flaky")
            rb.add_edge("flaky", END)
            retry_graph = rb.compile()
            retry_result = await retry_graph.ainvoke({"ok": False})
            summary["retry_attempts"] = attempts["n"]
            summary["retry_ok"] = retry_result["ok"]

            # ---- 6) create_agent + middleware（假模型）
            agent = create_agent(
                model=FakeListChatModel(responses=["middleware ok"]),
                tools=[],
                system_prompt="You are a test agent.",
                middleware=[
                    ModelCallLimitMiddleware(run_limit=3),
                    ToolErrorMiddleware(on_error=lambda exc, req: f"tool error: {type(exc).__name__}"),
                    ToolRetryMiddleware(max_retries=1),
                    SummarizationMiddleware(
                        model=FakeListChatModel(responses=["summary"]), trigger=("messages", 50)
                    ),
                ],
            )
            agent_result = await agent.ainvoke({"messages": [HumanMessage("hello")]})
            summary["middleware_agent_reply"] = agent_result["messages"][-1].content

            # ---- 7) 模型/运行 metadata 汇总
            summary["thread_id"] = thread_id
            print(json.dumps(summary, ensure_ascii=False, indent=2, default=str))
            return summary


if __name__ == "__main__":
    asyncio.run(main())
