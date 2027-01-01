"""基础节点：llm / template / handoff / end / retrieval / tool / condition。"""

from __future__ import annotations

from typing import Any

from langchain_core.messages import AIMessage, SystemMessage

from app.contexts.compilation.domain.expressions import evaluate_condition
from app.contexts.compilation.domain.spec import NodeDef
from app.contexts.compilation.infrastructure.node_types.common import node_options
from app.contexts.compilation.infrastructure.rendering import last_user_text, render_template


def _short_intent(target: str) -> str:
    return target[: -len("_agent")] if target.endswith("_agent") else target


def compile_llm(ctx: Any, node: NodeDef) -> tuple[Any, dict[str, Any]]:
    async def fn(state: dict[str, Any]) -> dict[str, Any]:
        prompt = ctx.spec.prompts.get(node.prompt or "")
        system_text = render_template(prompt.template, ctx.render_values(state)) if prompt else ""
        messages: list[Any] = []
        if system_text:
            messages.append(SystemMessage(content=system_text))
        messages.extend(state.get("messages", []) or [])
        model = ctx.create_model(node.model)
        response = await model.ainvoke(messages)
        return {"messages": [response]}

    return fn, node_options(node)


def compile_template(ctx: Any, node: NodeDef) -> tuple[Any, dict[str, Any]]:
    def fn(state: dict[str, Any]) -> dict[str, Any]:
        text = render_template(node.template, ctx.render_values(state))
        return {"messages": [AIMessage(content=text)]}

    return fn, node_options(node)


def compile_handoff(ctx: Any, node: NodeDef) -> tuple[Any, dict[str, Any]]:
    def fn(state: dict[str, Any]) -> dict[str, Any]:
        return {
            "handoff": {"queue": node.queue, "reason": node.reason or f"node:{node.id}", "node_id": node.id},
            "messages": [AIMessage(content=node.message or "已为您转接人工客服。")],
        }

    return fn, node_options(node)


def compile_end(ctx: Any, node: NodeDef) -> tuple[Any, dict[str, Any]]:
    def fn(state: dict[str, Any]) -> dict[str, Any]:
        return {}

    return fn, node_options(node)


def compile_condition(ctx: Any, node: NodeDef) -> tuple[Any, dict[str, Any]]:
    def fn(state: dict[str, Any]) -> dict[str, Any]:
        target = ""
        for case in node.cases:
            if case.when and evaluate_condition(case.when, state):
                target = case.to
                break
        if not target and node.default:
            target = node.default
        if not target and node.expr and evaluate_condition(node.expr, state):
            target = node.metadata.get("true_to", "")
        if target:
            return {"_route": target, "intent": _short_intent(target)}
        return {}

    return fn, node_options(node)


def compile_retrieval(ctx: Any, node: NodeDef) -> tuple[Any, dict[str, Any]]:
    async def fn(state: dict[str, Any]) -> dict[str, Any]:
        if node.query_from == "last_user_message":
            query = last_user_text(state)
        else:
            query = render_template(node.query_from, ctx.render_values(state))
        docs: list[dict[str, Any]] = []
        fusion = getattr(node, "fusion", None)
        fusion_cfg = fusion if isinstance(fusion, dict) else None
        for rid in node.retrievers:
            rdef = ctx.spec.retriever_map().get(rid)
            if rdef is None:
                continue
            try:
                found = await ctx.retriever_port.search(rdef, query, fusion=fusion_cfg)
                docs.extend(found)
            except Exception as exc:  # noqa: BLE001 - 检索失败降级不中断主链路
                ctx.log_warning("retrieval failed", retriever=rid, error=type(exc).__name__)
        return {"retrieved_docs": docs}

    return fn, node_options(node)


def compile_tool(ctx: Any, node: NodeDef) -> tuple[Any, dict[str, Any]]:
    async def fn(state: dict[str, Any]) -> dict[str, Any]:
        results: list[dict[str, Any]] = []
        args = node.metadata.get("args") if isinstance(node.metadata, dict) else None
        args = args if isinstance(args, dict) else {}
        for tid in node.tools:
            tdef = ctx.spec.tool_map().get(tid)
            if tdef is None:
                continue
            resolved = ctx.resolve_tool_def(tdef) if hasattr(ctx, "resolve_tool_def") else tdef
            try:
                res = await ctx.tool_runner.invoke(resolved, args, state=state)
            except Exception as exc:  # noqa: BLE001 - 工具失败返回结构化错误
                res = {"error": f"{type(exc).__name__}: {exc}"}
            results.append({"tool_id": tid, "result": res})
        return {"tool_results": results}

    return fn, node_options(node)
