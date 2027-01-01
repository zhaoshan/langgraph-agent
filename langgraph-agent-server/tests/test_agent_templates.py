"""预置 Agent 模板 API 测试（AC-FE-05）。"""

from __future__ import annotations

import httpx

from tests.conftest import requires_postgres

pytestmark = requires_postgres


async def test_agent_templates_and_create_from_template__AC_FE_05(api_client: httpx.AsyncClient) -> None:
    res = await api_client.get("/api/v1/agent-templates")
    assert res.status_code == 200
    templates = res.json()["templates"]
    ids = {t["id"] for t in templates}
    assert {"tool_assistant", "approval_flow", "deep_research"} <= ids
    for t in templates:
        assert t["name"] and t["description"] and isinstance(t["spec"], dict)
        assert t["spec"]["graph"]["entry"]

    template = next(t for t in templates if t["id"] == "deep_research")
    created = await api_client.post("/api/v1/agents", json={"name": "模板创建的 Deep Agent", "spec": template["spec"]})
    assert created.status_code == 201, created.text
    aid = created.json()["agent_id"]
    try:
        validate = await api_client.post(f"/api/v1/agents/{aid}/spec/validate")
        assert validate.status_code == 200
        assert validate.json()["ok"] is True, validate.json()
        spec = (await api_client.get(f"/api/v1/agents/{aid}/spec")).json()["spec"]
        assert any(n["type"] == "deep_agent" for n in spec["graph"]["nodes"])
    finally:
        await api_client.delete(f"/api/v1/agents/{aid}")
