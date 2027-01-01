"""平台工具版本化与 Agent 引用快照测试（AC-P3F-01~04）。"""

from __future__ import annotations

import copy
from contextlib import suppress

import httpx

from tests.conftest import requires_postgres

pytestmark = requires_postgres


def _ref(name: str) -> str:
    return "env:" + name


async def _create_platform_tool(client: httpx.AsyncClient, tool_id: str, url: str) -> dict:
    await client.delete(f"/api/v1/tools/{tool_id}")
    r = await client.post(
        "/api/v1/tools",
        json={
            "id": tool_id,
            "name": "CRM 查询",
            "description": "业务自有 CRM 查询服务",
            "type": "http",
            "config": {"method": "GET", "url": url, "secret_ref": _ref("CRM_TOOL_TOKEN")},
            "input_schema": {"type": "object", "required": ["customer_id"], "properties": {"customer_id": {"type": "string"}}},
            "timeout_seconds": 10,
            "retry": {"max_retries": 1, "backoff_ms": 100},
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


async def test_builtin_tool_catalog__AC_P3F_01(api_client: httpx.AsyncClient) -> None:
    res = await api_client.get("/api/v1/tools/builtin")
    assert res.status_code == 200
    ids = {t["id"] for t in res.json()["tools"]}
    assert ids == {"current_time", "echo", "webfetch", "tavily_search", "retriever_search", "mcp_call", "skill_call", "handoff", "store_memory", "memory_search"}


async def test_platform_tool_versioning_and_agent_ref_snapshot__AC_P3F_02(api_client: httpx.AsyncClient) -> None:
    tool_id = "test_platform_crm"
    try:
        created = await _create_platform_tool(api_client, tool_id, "https://crm.example.com/v1/accounts/{customer_id}")
        assert created["version"] == 1 and created["status"] == "active"
        versions = (await api_client.get(f"/api/v1/tools/{tool_id}/versions")).json()["versions"]
        assert [v["version"] for v in versions] == [1]
        v1 = (await api_client.get(f"/api/v1/tools/{tool_id}/versions/1")).json()
        assert v1["config"]["url"] == "https://crm.example.com/v1/accounts/{customer_id}"

        # 创建 Agent 引用 v1 + allowed override
        created_agent = await api_client.post("/api/v1/agents", json={"name": "工具引用 Agent"})
        assert created_agent.status_code == 201
        aid = created_agent.json()["agent_id"]
        sr = (await api_client.get(f"/api/v1/agents/{aid}/spec")).json()
        draft = copy.deepcopy(sr["spec"])
        draft["tools"] = [
            {"id": "crm_query", "ref": tool_id, "ref_version": 1, "overrides": {"timeout_seconds": 9, "name": "CRM 查询（Agent）"}}
        ]
        save = await api_client.put(f"/api/v1/agents/{aid}/spec", json={"spec": draft, "base_spec_hash": sr["spec_hash"]})
        assert save.status_code == 200, save.text
        base_hash = save.json()["spec_hash"]

        # validate / resolve preview 解析为快照
        v = (await api_client.post(f"/api/v1/agents/{aid}/spec/validate")).json()
        assert v["ok"] is True, v
        preview = (await api_client.post(f"/api/v1/agents/{aid}/spec/resolve-tools")).json()
        resolved_tool = preview["spec"]["tools"][0]
        assert resolved_tool["type"] == "http"
        assert resolved_tool["config"]["url"].startswith("https://crm.example.com/v1/")
        assert resolved_tool["timeout_seconds"] == 9
        assert resolved_tool["name"] == "CRM 查询（Agent）"
        assert resolved_tool["x-source"] == {"tool_id": tool_id, "version": 1, "overrides": ["name", "timeout_seconds"]}
        assert preview["tool_refs"][0]["resolved_version"] == 1
        assert preview["tool_refs"][0]["latest_version"] == 1
        assert preview["tool_refs"][0]["update_available"] is False

        # 平台工具更新 → v2；旧 Agent 引用仍固定 v1，提示可升级
        upd = await api_client.put(f"/api/v1/tools/{tool_id}", json={"config": {"method": "GET", "url": "https://crm.example.com/v2/accounts/{customer_id}", "secret_ref": _ref("CRM_TOOL_TOKEN")}})
        assert upd.status_code == 200 and upd.json()["version"] == 2, upd.text
        versions = (await api_client.get(f"/api/v1/tools/{tool_id}/versions")).json()["versions"]
        assert [x["version"] for x in versions] == [2, 1]
        preview2 = (await api_client.post(f"/api/v1/agents/{aid}/spec/resolve-tools")).json()
        assert preview2["tool_refs"][0]["resolved_version"] == 1
        assert preview2["tool_refs"][0]["latest_version"] == 2
        assert preview2["tool_refs"][0]["update_available"] is True
        assert preview2["spec"]["tools"][0]["config"]["url"].startswith("https://crm.example.com/v1/")

        # 发布 v1.0.0：已发布 spec 固化 v1 快照，不含 ref
        pub = await api_client.post(f"/api/v1/agents/{aid}/publish", json={"version": "1.0.0"})
        assert pub.status_code == 200, pub.text
        pub_spec_v1 = (await api_client.get(f"/api/v1/agents/{aid}/spec?version=1.0.0")).json()["spec"]
        tool_v1 = pub_spec_v1["tools"][0]
        assert "ref" not in tool_v1 and tool_v1["x-source"]["version"] == 1
        assert tool_v1["config"]["url"].startswith("https://crm.example.com/v1/")

        # 显式升级引用到 v2 → 发布 1.0.1；旧版本仍保持 v1 快照
        draft2 = copy.deepcopy(draft)
        draft2["tools"][0]["ref_version"] = 2
        save2 = await api_client.put(f"/api/v1/agents/{aid}/spec", json={"spec": draft2, "base_spec_hash": base_hash})
        assert save2.status_code == 200, save2.text
        pub2 = await api_client.post(f"/api/v1/agents/{aid}/publish", json={})
        assert pub2.status_code == 200 and pub2.json()["version"] == "1.0.1", pub2.text
        pub_spec_v2 = (await api_client.get(f"/api/v1/agents/{aid}/spec?version=1.0.1")).json()["spec"]
        assert pub_spec_v2["tools"][0]["x-source"]["version"] == 2
        assert pub_spec_v2["tools"][0]["config"]["url"].startswith("https://crm.example.com/v2/")
        pub_spec_v1_again = (await api_client.get(f"/api/v1/agents/{aid}/spec?version=1.0.0")).json()["spec"]
        assert pub_spec_v1_again["tools"][0]["x-source"]["version"] == 1
    finally:
        await api_client.delete(f"/api/v1/tools/{tool_id}")
        with suppress(Exception):
            for a in (await api_client.get("/api/v1/agents")).json()["agents"]:
                if a["name"] == "工具引用 Agent":
                    await api_client.delete(f"/api/v1/agents/{a['agent_id']}")


async def test_tool_ref_errors_and_override_denied__AC_P3F_03(api_client: httpx.AsyncClient) -> None:
    created = await api_client.post("/api/v1/agents", json={"name": "工具引用错误 Agent"})
    aid = created.json()["agent_id"]
    try:
        sr = (await api_client.get(f"/api/v1/agents/{aid}/spec")).json()
        bad = copy.deepcopy(sr["spec"])
        bad["tools"] = [
            {"id": "missing_ref", "ref": "no_such_platform_tool", "ref_version": 1},
            {"id": "bad_override", "ref": "no_such_platform_tool_2", "ref_version": 1, "overrides": {"type": "http"}},
        ]
        await api_client.put(f"/api/v1/agents/{aid}/spec", json={"spec": bad, "base_spec_hash": sr["spec_hash"]})
        v = await api_client.post(f"/api/v1/agents/{aid}/spec/validate")
        assert v.status_code == 200
        body = v.json()
        codes = {f["code"] for f in body["findings"]}
        assert "TOOL_REF_NOT_FOUND" in codes
        assert "TOOL_REF_OVERRIDE_DENIED" in codes
        assert body["ok"] is False
        pub = await api_client.post(f"/api/v1/agents/{aid}/publish", json={})
        assert pub.status_code == 422
        assert pub.json()["code"] == "SPEC_COMPILE_FAILED"
    finally:
        await api_client.delete(f"/api/v1/agents/{aid}")
