"""阶段 2 BFF API 集成测试（真实 Postgres + FakeRuntimeClient；AC-P2-01 ~ AC-P2-10）。"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from tests.conftest import requires_postgres

pytestmark = [pytest.mark.integration, requires_postgres]

SPEC_PATH = Path(__file__).resolve().parents[2] / "examples" / "agent-spec.example.json"


def example_spec() -> dict:
    return json.loads(SPEC_PATH.read_text(encoding="utf-8"))


async def create_agent(client, spec: dict | None = None) -> dict:
    body: dict = {"name": "测试 Agent", "description": "phase2 测试"}
    if spec is not None:
        body["spec"] = spec
    r = await client.post("/api/v1/agents", json=body)
    assert r.status_code == 201, r.text
    return r.json()


async def create_session(client, agent_id: str, **extra) -> dict:
    r = await client.post("/api/v1/threads", json={"agent_id": agent_id, "channel": "test", **extra})
    assert r.status_code == 201, r.text
    return r.json()


async def collect_sse(client, method: str, url: str, body: dict) -> list[dict]:
    events: list[dict] = []
    async with client.stream(method, url, json=body) as resp:
        assert resp.status_code in (200, 201), await resp.aread()
        async for line in resp.aiter_lines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))
    return events


@pytest.mark.asyncio
async def test_spec_draft_save_and_conflicts__AC_P2_01(api_client) -> None:
    agent = await create_agent(api_client, example_spec())
    agent_id = agent["agent_id"]
    assert agent_id.startswith("agt_")
    listing = (await api_client.get("/api/v1/agents")).json()["agents"]
    assert any(a["agent_id"] == agent_id for a in listing)

    spec_resp = await api_client.get(f"/api/v1/agents/{agent_id}/spec")
    assert spec_resp.status_code == 200
    data = spec_resp.json()
    assert data["version"] == "draft" and len(data["spec_hash"]) == 64
    base_hash = data["spec_hash"]

    spec = data["spec"]
    spec["agent"]["name"] = "改名后的 Agent"
    r = await api_client.put(f"/api/v1/agents/{agent_id}/spec", json={"spec": spec, "base_spec_hash": base_hash})
    assert r.status_code == 200, r.text
    new_hash = r.json()["spec_hash"]
    assert new_hash != base_hash

    # base_spec_hash 过期 → 409 SPEC_HASH_MISMATCH
    r = await api_client.put(f"/api/v1/agents/{agent_id}/spec", json={"spec": spec, "base_spec_hash": base_hash})
    assert r.status_code == 409 and r.json()["code"] == "SPEC_HASH_MISMATCH"
    # If-Match 过期 → 412 ETAG_MISMATCH
    r = await api_client.put(
        f"/api/v1/agents/{agent_id}/spec", json={"spec": spec}, headers={"If-Match": '"stale-etag"'}
    )
    assert r.status_code == 412 and r.json()["code"] == "ETAG_MISMATCH"


@pytest.mark.asyncio
async def test_validate_and_audit_and_block_publish__AC_P2_02(api_client) -> None:
    agent = await create_agent(api_client, example_spec())
    agent_id = agent["agent_id"]
    v = await api_client.post(f"/api/v1/agents/{agent_id}/spec/validate")
    assert v.status_code == 200
    assert v.json()["ok"] is True

    audit = await api_client.post(f"/api/v1/agents/{agent_id}/audit")
    assert audit.status_code == 200
    audit_body = audit.json()
    assert "findings" in audit_body and audit_body["ok"] is True
    assert all({"severity", "code", "path", "message"} <= set(f.keys()) for f in audit_body["findings"])

    # 破坏 draft：entry 指向不存在节点 → validate error + publish 被拒
    spec_resp = (await api_client.get(f"/api/v1/agents/{agent_id}/spec")).json()
    bad = copy.deepcopy(spec_resp["spec"])
    bad["graph"]["entry"] = "not_exists"
    r = await api_client.put(
        f"/api/v1/agents/{agent_id}/spec", json={"spec": bad, "base_spec_hash": spec_resp["spec_hash"]}
    )
    assert r.status_code == 200
    v = await api_client.post(f"/api/v1/agents/{agent_id}/spec/validate")
    assert v.json()["ok"] is False
    assert any(e["code"] == "ENTRY_NOT_FOUND" for e in v.json()["errors"])
    pub = await api_client.post(f"/api/v1/agents/{agent_id}/publish", json={})
    assert pub.status_code == 422 and pub.json()["code"] == "SPEC_COMPILE_FAILED"
    assert pub.json()["findings"]


@pytest.mark.asyncio
async def test_publish_versions_and_pointer__AC_P2_03(api_client) -> None:
    agent = await create_agent(api_client, example_spec())
    agent_id = agent["agent_id"]
    r = await api_client.post(f"/api/v1/agents/{agent_id}/publish", json={})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["version"] == "1.0.0"
    detail = (await api_client.get(f"/api/v1/agents/{agent_id}")).json()
    assert detail["published"]["version"] == "1.0.0"
    assert detail["published_spec_hash"] == body["spec_hash"]

    # 修改草稿再发布 → 1.0.1
    spec_resp = (await api_client.get(f"/api/v1/agents/{agent_id}/spec")).json()
    spec = spec_resp["spec"]
    spec["prompts"]["p_system"]["template"] += "\n补充规则。"
    await api_client.put(f"/api/v1/agents/{agent_id}/spec", json={"spec": spec, "base_spec_hash": spec_resp["spec_hash"]})
    r = await api_client.post(f"/api/v1/agents/{agent_id}/publish", json={})
    assert r.status_code == 200
    assert r.json()["version"] == "1.0.1"

    versions = (await api_client.get(f"/api/v1/agents/{agent_id}/versions")).json()
    assert versions["published_version"] == "1.0.1"
    assert {v["version"] for v in versions["versions"]} == {"1.0.0", "1.0.1"}
    assert sum(1 for v in versions["versions"] if v["is_current"]) == 1

    detail = (await api_client.get(f"/api/v1/agents/{agent_id}")).json()
    assert detail["has_unpublished_changes"] is False or detail["draft"]["spec_hash"] == detail["published_spec_hash"]


@pytest.mark.asyncio
async def test_rollback_and_session_version_pinning__AC_P2_04(api_client) -> None:
    agent = await create_agent(api_client, example_spec())
    agent_id = agent["agent_id"]
    assert (await api_client.post(f"/api/v1/agents/{agent_id}/publish", json={})).status_code == 200
    spec_resp = (await api_client.get(f"/api/v1/agents/{agent_id}/spec")).json()
    spec = spec_resp["spec"]
    spec["prompts"]["p_system"]["template"] += "\nv2"
    await api_client.put(f"/api/v1/agents/{agent_id}/spec", json={"spec": spec, "base_spec_hash": spec_resp["spec_hash"]})
    assert (await api_client.post(f"/api/v1/agents/{agent_id}/publish", json={})).json()["version"] == "1.0.1"

    old_session = await create_session(api_client, agent_id)
    assert old_session["agent_version"] == "1.0.1"

    rb = await api_client.post(f"/api/v1/agents/{agent_id}/rollback", json={"version": "1.0.0"})
    assert rb.status_code == 200, rb.text
    assert rb.json()["version"] == "1.0.0"
    assert (await api_client.get(f"/api/v1/agents/{agent_id}")).json()["published"]["version"] == "1.0.0"

    new_session = await create_session(api_client, agent_id)
    assert new_session["agent_version"] == "1.0.0"
    # 已创建会话保持原版本（in-flight / 历史会话不被回滚影响）
    old_after = (await api_client.get(f"/api/v1/threads/{old_session['thread_id']}")).json()
    assert old_after["agent_version"] == "1.0.1"


@pytest.mark.asyncio
async def test_playground_draft_stream_and_published_untouched__AC_P2_05(api_client) -> None:
    agent = await create_agent(api_client, example_spec())
    agent_id = agent["agent_id"]
    session = await create_session(api_client, agent_id, mode="draft")
    assert session["mode"] == "draft" and session["agent_version"] == "draft"
    assert session["source"] == "manual"

    events = await collect_sse(
        api_client,
        "POST",
        f"/api/v1/threads/{session['thread_id']}/runs",
        {"input": {"messages": [{"role": "user", "content": "你好"}]}, "stream": True},
    )
    types = [e["type"] for e in events]
    assert types[0] == "run.created" and types[-1] == "run.completed"
    assert {"node.start", "message.delta", "state.update"} <= set(types)
    assert any(e["type"] == "message.delta" and e["data"].get("delta") for e in events)
    # draft 试跑不改变 published 指针
    detail = (await api_client.get(f"/api/v1/agents/{agent_id}")).json()
    assert detail["published"] is None


@pytest.mark.asyncio
async def test_interrupt_resume_and_messages_ledger__AC_P2_06(api_client) -> None:
    agent = await create_agent(api_client, example_spec())
    agent_id = agent["agent_id"]
    await api_client.post(f"/api/v1/agents/{agent_id}/publish", json={})
    session = await create_session(api_client, agent_id)
    tid = session["thread_id"]

    events = await collect_sse(
        api_client,
        "POST",
        f"/api/v1/threads/{tid}/runs",
        {"input": {"messages": [{"role": "user", "content": "查询账户余额"}]}, "stream": True},
    )
    intr = [e for e in events if e["type"] == "interrupt.requested"]
    assert len(intr) == 1
    assert intr[0]["data"]["response_schema"]["properties"]["approved"]["type"] == "boolean"
    assert events[-1]["type"] == "run.status" and events[-1]["data"]["status"] == "interrupted"
    interrupted_run_id = intr[0]["run_id"]

    run = (await api_client.get(f"/api/v1/runs/{interrupted_run_id}")).json()
    assert run["status"] == "interrupted" and len(run["interrupts"]) == 1

    msgs1 = (await api_client.get(f"/api/v1/threads/{tid}/messages")).json()["messages"]
    assert [m["role"] for m in msgs1] == ["user", "assistant"]

    ev2 = await collect_sse(
        api_client,
        "POST",
        f"/api/v1/runs/{interrupted_run_id}/resume",
        {"resume": {"approved": True, "note": "ok"}, "stream": True},
    )
    assert ev2[-1]["type"] == "run.completed"
    new_run_id = ev2[-1]["run_id"]
    assert new_run_id != interrupted_run_id
    run2 = (await api_client.get(f"/api/v1/runs/{new_run_id}")).json()
    assert run2["status"] == "success"
    assert run2["output"]["approval"]["approved"] is True

    msgs2 = (await api_client.get(f"/api/v1/threads/{tid}/messages")).json()["messages"]
    assert len(msgs2) == 3
    assert msgs2[-1]["content"] == "approved-and-done"


@pytest.mark.asyncio
async def test_state_history_and_fork_proxy__AC_P2_07(api_client) -> None:
    agent = await create_agent(api_client, example_spec())
    agent_id = agent["agent_id"]
    await api_client.post(f"/api/v1/agents/{agent_id}/publish", json={})
    session = await create_session(api_client, agent_id)
    tid = session["thread_id"]
    r = await api_client.post(
        f"/api/v1/threads/{tid}/runs",
        json={"input": {"messages": [{"role": "user", "content": "你好"}]}, "stream": False},
    )
    assert r.status_code == 201 and r.json()["run"]["status"] == "success"

    state = (await api_client.get(f"/api/v1/threads/{tid}/state")).json()
    assert state["thread_id"] == tid and "values" in state
    history = (await api_client.get(f"/api/v1/threads/{tid}/history?limit=10")).json()["history"]
    assert len(history) >= 1 and "checkpoint_id" in history[0]

    fork = await api_client.post(
        f"/api/v1/threads/{tid}/fork",
        json={"checkpoint_id": history[0]["checkpoint_id"], "update": {"messages": [{"role": "user", "content": "查询账户余额"}]}},
    )
    assert fork.status_code == 200 and fork.json()["next"] == ["intent_router"]

    after = await api_client.post(
        f"/api/v1/threads/{tid}/runs", json={"input": None, "stream": False}
    )
    assert after.status_code == 201 and after.json()["run"]["run_id"]


@pytest.mark.asyncio
async def test_diff_between_versions__AC_P2_08(api_client) -> None:
    agent = await create_agent(api_client, example_spec())
    agent_id = agent["agent_id"]
    await api_client.post(f"/api/v1/agents/{agent_id}/publish", json={})
    spec_resp = (await api_client.get(f"/api/v1/agents/{agent_id}/spec")).json()
    spec = spec_resp["spec"]
    spec["agent"]["name"] = "新名称"
    spec["prompts"]["p_system"]["template"] = "新的系统提示"
    for node in spec["graph"]["nodes"]:
        if node["id"] == "intent_router":
            node["title"] = "新路由标题"
    spec["graph"]["nodes"].append({"id": "extra_node", "type": "template", "title": "新节点", "template": "hi"})
    spec["state"]["channels"].append({"name": "extra_channel", "type": "string", "default": ""})
    spec["tools"] = [t for t in spec["tools"] if t["id"] != "tavily_search"]
    await api_client.put(f"/api/v1/agents/{agent_id}/spec", json={"spec": spec, "base_spec_hash": spec_resp["spec_hash"]})

    diff = (await api_client.get(f"/api/v1/agents/{agent_id}/diff")).json()
    assert diff["count"] > 0
    paths = {c["path"] for c in diff["changes"]}
    assert "agent.name" in paths
    assert "prompts[p_system].template" in paths
    assert any(p.startswith("graph.nodes[intent_router].title") for p in paths)
    assert any("extra_node" in p for p in paths)
    assert "state.channels[extra_channel]" in paths
    assert "tools[tavily_search]" in paths
    kinds = {c["path"]: c["kind"] for c in diff["changes"]}
    assert kinds["agent.name"] == "change"
    assert kinds["tools[tavily_search]"] == "remove"


@pytest.mark.asyncio
async def test_replay_stream_by_last_event_id__AC_P2_09(api_client) -> None:
    agent = await create_agent(api_client, example_spec())
    agent_id = agent["agent_id"]
    assert (await api_client.post(f"/api/v1/agents/{agent_id}/publish", json={})).status_code == 200
    session = await create_session(api_client, agent_id)
    tid = session["thread_id"]
    events = await collect_sse(
        api_client,
        "POST",
        f"/api/v1/threads/{tid}/runs",
        {"input": {"messages": [{"role": "user", "content": "你好"}]}, "stream": True},
    )
    run_id = events[-1]["run_id"]
    all_replay = await collect_sse(api_client, "GET", f"/api/v1/runs/{run_id}/stream", {})
    assert [e["seq"] for e in all_replay] == [e["seq"] for e in events]

    tail = await collect_sse(api_client, "GET", f"/api/v1/runs/{run_id}/stream?last_event_id=2", {})
    assert [e["seq"] for e in tail] == [e["seq"] for e in events if e["seq"] > 2]
    assert all(e["seq"] > 2 for e in tail)


@pytest.mark.asyncio
async def test_eval_reserved_data_model_and_source_isolation__AC_P2_10(api_client) -> None:
    agent = await create_agent(api_client, example_spec())
    agent_id = agent["agent_id"]

    ds = await api_client.post(
        "/api/v1/eval/datasets", json={"agent_id": agent_id, "name": "回归集 v1", "description": "阶段 5 预留"}
    )
    assert ds.status_code == 201, ds.text
    dataset_id = ds.json()["dataset_id"]
    item = await api_client.post(
        f"/api/v1/eval/datasets/{dataset_id}/items",
        json={"input": {"messages": [{"role": "user", "content": "你好"}]}, "expected_output": {"must_contain": ["echo"]}, "metadata": {"origin": "spec_synthetic"}},
    )
    assert item.status_code == 201 and item.json()["dataset_id"] == dataset_id
    items = (await api_client.get(f"/api/v1/eval/datasets/{dataset_id}/items")).json()["items"]
    assert len(items) == 1 and items[0]["metadata"]["origin"] == "spec_synthetic"

    status = (await api_client.get("/api/v1/eval/status")).json()
    assert status["reserved"] is True and status["phase"] == 5 and status["isolation"]["source"] == "eval"
    assert (await api_client.get("/api/v1/eval/experiments")).json()["experiments"] == []
    exp = await api_client.post(
        "/api/v1/eval/experiments", json={"dataset_id": dataset_id, "agent_id": agent_id}
    )
    assert exp.status_code == 501 and exp.json()["code"] == "EVAL_NOT_IMPLEMENTED"

    # source=eval 隔离：会话/消息记录 source，线上口径可过滤
    assert (await api_client.post(f"/api/v1/agents/{agent_id}/publish", json={})).status_code == 200
    eval_session = await create_session(api_client, agent_id, source="eval")
    assert eval_session["source"] == "eval"
    threads = (await api_client.get("/api/v1/threads", params={"agent_id": agent_id})).json()["threads"]
    assert any(t["thread_id"] == eval_session["thread_id"] and t["source"] == "eval" for t in threads)
    bad = await api_client.post("/api/v1/threads", json={"agent_id": agent_id, "source": "unknown"})
    assert bad.status_code == 422 and bad.json()["code"] == "VALIDATION_FAILED"


@pytest.mark.asyncio
async def test_default_spec_presets__AC_P2_12(api_client) -> None:
    r = await api_client.post("/api/v1/agents", json={"name": "空白新建 Agent", "description": "无 spec 手动创建"})
    assert r.status_code == 201, r.text
    agent_id = r.json()["agent_id"]
    spec = (await api_client.get(f"/api/v1/agents/{agent_id}/spec")).json()["spec"]

    channels = {c["name"] for c in spec["state"]["channels"]}
    assert {"messages", "intent", "_route", "approval", "handoff", "tool_results", "retrieved_docs"} <= channels
    assert {"p_system", "p_greeting"} <= set(spec["prompts"].keys())
    assert spec["graph"]["entry"] == "reply"
    assert {n["id"] for n in spec["graph"]["nodes"]} == {"reply", "finish"}
    assert spec["graph"]["edges"] == [{"from": "reply", "to": "finish"}]
    # 默认模型必须来自系统支持模型目录（不能是已下线/不存在的模型）
    catalog = (await api_client.get("/api/v1/platform/models")).json()["models"]
    catalog_keys = {(m["provider"], m["name"], m.get("base_url", ""), m.get("secret_ref", "")) for m in catalog}
    assert set(spec["models"].keys()) == {"default", "fast"}
    for cfg in spec["models"].values():
        assert (cfg["provider"], cfg["name"], cfg.get("base_url", ""), cfg.get("secret_ref", "")) in catalog_keys
    # 默认预设可直接通过编译校验
    v = await api_client.post(f"/api/v1/agents/{agent_id}/spec/validate")
    assert v.json()["ok"] is True, v.json()
