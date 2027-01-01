"""阶段 1 Runtime 内部 API 集成测试（需要本地 Postgres；FAKE_MODELS=true）。"""

from __future__ import annotations

import asyncio
import copy
import json
from datetime import datetime
from pathlib import Path

import httpx
import pytest

from app.contexts.execution.domain.entities import RunStatus
from app.contexts.observability.infrastructure.tracer import RecordingTracer
from app.main import app as runtime_app
from tests.conftest import requires_postgres

pytestmark = [pytest.mark.integration, requires_postgres]

SPEC_PATH = Path(__file__).resolve().parents[2] / "examples" / "agent-spec.example.json"


def example_spec() -> dict:
    return json.loads(SPEC_PATH.read_text(encoding="utf-8"))


async def load_spec_api(client: httpx.AsyncClient, agent_id: str, version: str, spec: dict, mode: str = "published") -> dict:
    r = await client.post(f"/internal/v1/agents/{agent_id}/{version}/load", json={"spec": spec, "mode": mode})
    assert r.status_code == 200, r.text
    return r.json()


async def new_thread(client: httpx.AsyncClient, agent_id: str, version: str, mode: str = "published", **extra) -> str:
    r = await client.post(
        "/internal/v1/threads",
        json={"agent_id": agent_id, "version": version, "mode": mode, **extra},
    )
    assert r.status_code == 201, r.text
    return r.json()["thread_id"]


async def collect_sse(client: httpx.AsyncClient, method: str, url: str, body: dict) -> list[dict]:
    events: list[dict] = []
    async with client.stream(method, url, json=body) as resp:
        assert resp.status_code in (200, 201), await resp.aread()
        async for line in resp.aiter_lines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))
    return events


@pytest.mark.asyncio
async def test_compile_validate_and_load_endpoints__AC_P1_01(api_client: httpx.AsyncClient) -> None:
    spec = example_spec()
    r = await api_client.post("/internal/v1/spec/compile", json={"spec": spec})
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert len(body["spec_hash"]) == 64
    assert body["mermaid"] and "intent_router" in body["mermaid"]

    # validate：非法 spec 返回结构化 errors
    bad = copy.deepcopy(spec)
    bad["graph"]["edges"].append({"from": "intent_router", "to": "ghost"})
    r = await api_client.post("/internal/v1/spec/validate", json={"spec": bad})
    assert r.status_code == 200
    v = r.json()
    assert v["ok"] is False
    assert any(e["code"] == "EDGE_TARGET_NOT_FOUND" for e in v["errors"])

    inst = await load_spec_api(api_client, "agent-service-demo", "1.0.0", spec)
    assert inst["instance_id"] == "agent-service-demo@1.0.0"
    listing = await api_client.get("/internal/v1/agents")
    assert any(i["instance_id"] == "agent-service-demo@1.0.0" for i in listing.json()["instances"])


@pytest.mark.asyncio
async def test_stream_events_protocol__AC_P1_03(api_client: httpx.AsyncClient) -> None:
    await load_spec_api(api_client, "agent-service-demo", "1.0.0", example_spec())
    tid = await new_thread(api_client, "agent-service-demo", "1.0.0")
    events = await collect_sse(
        api_client,
        "POST",
        f"/internal/v1/threads/{tid}/runs",
        {"input": {"messages": [{"role": "user", "content": "我想提前结清，怎么办理？"}]}, "stream": True},
    )
    types = [e["type"] for e in events]
    assert types[0] == "run.created"
    assert "node.start" in types and "node.end" in types
    assert "message.delta" in types
    assert "state.update" in types
    assert types[-1] == "run.completed"
    assert events[-1]["data"]["status"] == "success"
    seqs = [e["seq"] for e in events]
    assert seqs == sorted(seqs) and len(set(seqs)) == len(seqs)
    # 所有事件携带统一信封字段
    for e in events:
        assert {"seq", "ts", "run_id", "thread_id", "type", "data"} <= set(e.keys())

    run = (await api_client.get(f"/internal/v1/runs/{events[-1]['run_id']}")).json()
    assert run["status"] == RunStatus.SUCCESS.value
    assert run["output"]["intent"] == "knowledge"


@pytest.mark.asyncio
async def test_interrupt_and_resume__AC_P1_05(api_client: httpx.AsyncClient) -> None:
    await load_spec_api(api_client, "agent-service-demo", "1.0.0", example_spec())
    tid = await new_thread(api_client, "agent-service-demo", "1.0.0")
    events = await collect_sse(
        api_client,
        "POST",
        f"/internal/v1/threads/{tid}/runs",
        {"input": {"messages": [{"role": "user", "content": "查询账户余额"}]}, "stream": True},
    )
    types = [e["type"] for e in events]
    assert "interrupt.requested" in types
    interrupt_ev = next(e for e in events if e["type"] == "interrupt.requested")
    assert interrupt_ev["data"]["response_schema"]["properties"]["approved"]["type"] == "boolean"
    assert events[-1]["type"] == "run.status" and events[-1]["data"]["status"] == "interrupted"

    state = (await api_client.get(f"/internal/v1/threads/{tid}/state")).json()
    assert "approval" in state["next"] or state["interrupts"]
    assert len(state["interrupts"]) == 1
    runs = (await api_client.get(f"/internal/v1/threads/{tid}/runs")).json()["runs"]
    assert runs[0]["status"] == "interrupted"
    interrupted_run_id = runs[0]["run_id"]

    # 非法恢复（未中断）
    other_tid = await new_thread(api_client, "agent-service-demo", "1.0.0")
    other = (await api_client.post(
        f"/internal/v1/threads/{other_tid}/runs",
        json={"input": {"messages": [{"role": "user", "content": "我想提前结清"}]}, "stream": False},
    )).json()
    r = await api_client.post(f"/internal/v1/runs/{other['run']['run_id']}/resume", json={"resume": {"approved": True}})
    assert r.status_code == 409 and r.json()["code"] == "INTERRUPT_NOT_PENDING"

    # 合法恢复：从 checkpoint 继续并完成
    events2 = await collect_sse(
        api_client,
        "POST",
        f"/internal/v1/runs/{interrupted_run_id}/resume",
        {"resume": {"approved": True, "note": "ok"}, "stream": True},
    )
    types2 = [e["type"] for e in events2]
    assert types2[0] == "run.created"
    assert types2[-1] == "run.completed" and events2[-1]["data"]["status"] == "success"
    final_run = (await api_client.get(f"/internal/v1/runs/{events2[-1]['run_id']}")).json()
    assert final_run["status"] == "success"
    assert final_run["output"]["approval"]["approved"] is True


@pytest.mark.asyncio
async def test_state_history_and_fork__AC_P1_06(api_client: httpx.AsyncClient) -> None:
    await load_spec_api(api_client, "agent-service-demo", "1.0.0", example_spec())
    tid = await new_thread(api_client, "agent-service-demo", "1.0.0")
    r = await api_client.post(
        f"/internal/v1/threads/{tid}/runs",
        json={"input": {"messages": [{"role": "user", "content": "我想提前结清，怎么办理？"}]}, "stream": False},
    )
    assert r.status_code == 201
    assert r.json()["run"]["status"] == "success"

    history = (await api_client.get(f"/internal/v1/threads/{tid}/history")).json()["history"]
    assert len(history) >= 2
    assert all("checkpoint_id" in h and "values" in h and "next" in h for h in history)

    # 从 intent_router 之前分叉并改用户消息 → 重跑走 account 分支（停在审批 interrupt）
    target = next(h for h in history if "intent_router" in (h.get("next") or []))
    fork = await api_client.post(
        f"/internal/v1/threads/{tid}/fork",
        json={
            "checkpoint_id": target["checkpoint_id"],
            "update": {"messages": [{"role": "user", "content": "查询账户余额"}]},
        },
    )
    assert fork.status_code == 200, fork.text
    assert "intent_router" in fork.json()["next"]

    after = await api_client.post(
        f"/internal/v1/threads/{tid}/runs",
        json={"input": None, "stream": False},
    )
    assert after.status_code == 201
    run = after.json()["run"]
    assert run["output"]["intent"] == "account"
    assert run["status"] == "interrupted"
    history2 = (await api_client.get(f"/internal/v1/threads/{tid}/history")).json()["history"]
    assert len(history2) > len(history)


@pytest.mark.asyncio
async def test_draft_and_published_instance_isolation__AC_P1_07(api_client: httpx.AsyncClient) -> None:
    published = example_spec()
    draft = copy.deepcopy(published)
    draft["models"]["fast"]["name"] = "deepseek-flash-fast-draft"
    draft["models"]["default"]["name"] = "deepseek-flash-draft"

    await load_spec_api(api_client, "agent-service-demo", "1.0.0", published, mode="published")
    await load_spec_api(api_client, "agent-service-demo", "draft", draft, mode="draft")

    tid_pub = await new_thread(api_client, "agent-service-demo", "1.0.0", mode="published")
    tid_draft = await new_thread(api_client, "agent-service-demo", "draft", mode="draft")

    q = {"input": {"messages": [{"role": "user", "content": "我想提前结清，怎么办理？"}]}, "stream": False}
    pub_run = (await api_client.post(f"/internal/v1/threads/{tid_pub}/runs", json=q)).json()["run"]
    draft_run = (await api_client.post(f"/internal/v1/threads/{tid_draft}/runs", json=q)).json()["run"]

    pub_text = " ".join(m["content"] for m in pub_run["output"]["messages"] if m.get("role") == "assistant")
    draft_text = " ".join(m["content"] for m in draft_run["output"]["messages"] if m.get("role") == "assistant")
    assert "deepseek-flash" in pub_text and "draft" not in pub_text
    assert "deepseek-flash-draft" in draft_text

    threads = {t["thread_id"]: t for t in (await api_client.get("/internal/v1/threads")).json()["threads"]}
    assert threads[tid_pub]["mode"] == "published" and threads[tid_pub]["agent_version"] == "1.0.0"
    assert threads[tid_draft]["mode"] == "draft" and threads[tid_draft]["agent_version"] == "draft"


@pytest.mark.asyncio
async def test_concurrent_runs_same_thread_serialized__AC_P1_04(api_client: httpx.AsyncClient) -> None:
    slow = example_spec()
    slow["models"]["fast"]["name"] = "slow-fast"
    slow["models"]["default"]["name"] = "slow-default"
    await load_spec_api(api_client, "agent-slow", "1.0.0", slow)
    tid = await new_thread(api_client, "agent-slow", "1.0.0")

    async def run(content: str) -> dict:
        r = await api_client.post(
            f"/internal/v1/threads/{tid}/runs",
            json={"input": {"messages": [{"role": "user", "content": content}]}, "stream": False},
        )
        assert r.status_code == 201
        return r.json()["run"]

    runs = await asyncio.gather(run("我想提前结清"), run("我想提前结清"))
    assert all(r["status"] == "success" for r in runs)

    def ts(s: str) -> datetime:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))

    intervals = sorted((ts(r["started_at"]), ts(r["finished_at"])) for r in runs)
    assert intervals[0][1] <= intervals[1][0], "同一 thread 的并发 run 必须串行（enqueue）"


@pytest.mark.asyncio
async def test_trace_summary_recorded__AC_P1_08(api_client: httpx.AsyncClient) -> None:
    await load_spec_api(api_client, "agent-service-demo", "1.0.0", example_spec())
    tid = await new_thread(api_client, "agent-service-demo", "1.0.0", user_id="u1", tenant_id="t1", channel="test")
    r = await api_client.post(
        f"/internal/v1/threads/{tid}/runs",
        json={"input": {"messages": [{"role": "user", "content": "我想提前结清，怎么办理？"}]}, "stream": False},
    )
    run = r.json()["run"]
    tracer = runtime_app.state.container.tracer
    assert isinstance(tracer, RecordingTracer)
    summary = next(s for s in tracer.summaries if s.run_id == run["run_id"])
    assert summary.agent_id == "agent-service-demo"
    assert summary.agent_version == "1.0.0"
    assert summary.mode == "published"
    assert summary.thread_id == tid
    assert summary.run_id == run["run_id"]
    assert summary.node_path and "load_memory" in summary.node_path
    assert summary.token_usage["total_tokens"] > 0
    assert summary.latency_ms >= 0
    assert summary.trace_id == run["run_id"]
    assert summary.empty_reply is False


@pytest.mark.asyncio
async def test_internal_token_required(api_client: httpx.AsyncClient) -> None:
    r = await api_client.get("/internal/v1/agents", headers={"X-Internal-Token": "wrong"})
    assert r.status_code == 401
    assert r.headers["content-type"].startswith("application/problem+json")
    body = r.json()
    assert body["code"] == "UNAUTHORIZED" and body["status"] == 401


@pytest.mark.asyncio
async def test_instance_recursion_limit_from_spec__AC_P1_01(api_client: httpx.AsyncClient) -> None:
    spec = example_spec()
    spec["graph"]["recursion_limit"] = 12
    await load_spec_api(api_client, "agent-rec-limit", "1.0.0", spec)
    instances = (await api_client.get("/internal/v1/agents")).json()["instances"]
    inst = next(i for i in instances if i["instance_id"] == "agent-rec-limit@1.0.0")
    assert inst["recursion_limit"] == 12
