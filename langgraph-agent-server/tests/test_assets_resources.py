"""Assets MCP 服务器 / 技能注册表 CRUD 测试（真实 Postgres）。"""

from __future__ import annotations

import httpx

from tests.conftest import requires_postgres

pytestmark = requires_postgres


def _ref(name: str) -> str:
    return "env:" + name


async def test_mcp_servers_crud_and_validation__AC_P3C_02(api_client: httpx.AsyncClient) -> None:
    sid = "test_mcp_server_verify"
    await api_client.delete(f"/api/v1/mcp-servers/{sid}")
    try:
        created = await api_client.post(
            "/api/v1/mcp-servers",
            json={
                "id": sid,
                "name": "Test MCP",
                "transport": "http",
                "url": "https://mcp.example.com/mcp",
                "auth_ref": _ref("TEST_MCP_TOKEN"),
                "tools_allowlist": ["search", "fetch"],
            },
        )
        assert created.status_code == 201, created.text
        assert created.headers.get("location") == f"/api/v1/mcp-servers/{sid}"
        item = created.json()
        assert item["id"] == sid and item["transport"] == "http"
        assert item["tools_allowlist"] == ["search", "fetch"]
        # 响应不含明文密钥
        assert "secret" not in item["auth_ref"].lower() or item["auth_ref"].startswith("env:")

        dup = await api_client.post(
            "/api/v1/mcp-servers", json={"id": sid, "transport": "http", "url": "https://mcp.example.com/mcp"}
        )
        assert dup.status_code == 409 and dup.json()["code"] == "RESOURCE_ALREADY_EXISTS"

        listing = (await api_client.get("/api/v1/mcp-servers")).json()["mcp_servers"]
        assert any(x["id"] == sid for x in listing)
        assert (await api_client.get(f"/api/v1/mcp-servers/{sid}")).status_code == 200

        updated = await api_client.put(
            f"/api/v1/mcp-servers/{sid}", json={"description": "updated", "enabled": False}
        )
        assert updated.status_code == 200 and updated.json()["enabled"] is False
        assert sid not in {x["id"] for x in (await api_client.get("/api/v1/mcp-servers")).json()["mcp_servers"]}
        assert sid in {x["id"] for x in (await api_client.get("/api/v1/mcp-servers?include_disabled=true")).json()["mcp_servers"]}

        # 校验错误
        bad_transport = await api_client.post("/api/v1/mcp-servers", json={"id": "test_mcp_bad", "transport": "ws"})
        assert bad_transport.status_code == 422
        bad_url = await api_client.post("/api/v1/mcp-servers", json={"id": "test_mcp_badurl", "transport": "http", "url": "ftp://x"})
        assert bad_url.status_code == 422
        no_cmd = await api_client.post("/api/v1/mcp-servers", json={"id": "test_mcp_nocmd", "transport": "stdio"})
        assert no_cmd.status_code == 422
        raw_auth = await api_client.post(
            "/api/v1/mcp-servers",
            json={"id": "test_mcp_rawauth", "transport": "http", "url": "https://x.example.com", "auth_ref": "plain" + "text-token"},
        )
        assert raw_auth.status_code == 422

        deleted = await api_client.delete(f"/api/v1/mcp-servers/{sid}")
        assert deleted.status_code == 204
        missing = await api_client.get(f"/api/v1/mcp-servers/{sid}")
        assert missing.status_code == 404 and missing.json()["code"] == "RESOURCE_NOT_FOUND"
        assert (await api_client.put(f"/api/v1/mcp-servers/{sid}", json={"name": "x"})).status_code == 404
    finally:
        await api_client.delete(f"/api/v1/mcp-servers/{sid}")


async def test_skills_registry_crud_and_validation__AC_P3C_03(api_client: httpx.AsyncClient) -> None:
    kid = "test_skill_verify"
    await api_client.delete(f"/api/v1/skills/{kid}")
    try:
        created = await api_client.post(
            "/api/v1/skills",
            json={
                "id": kid,
                "name": "摘要技能",
                "mode": "llm",
                "prompt": "请总结：{{input}}",
                "input_schema": {"type": "object", "properties": {"input": {"type": "string"}}},
            },
        )
        assert created.status_code == 201, created.text
        assert created.json()["id"] == kid
        dup = await api_client.post("/api/v1/skills", json={"id": kid, "mode": "llm", "prompt": "x"})
        assert dup.status_code == 409
        updated = await api_client.put(f"/api/v1/skills/{kid}", json={"description": "updated", "enabled": False})
        assert updated.status_code == 200 and updated.json()["enabled"] is False
        assert kid not in {x["id"] for x in (await api_client.get("/api/v1/skills")).json()["skills"]}
        assert kid in {x["id"] for x in (await api_client.get("/api/v1/skills?include_disabled=true")).json()["skills"]}
        # llm 缺 prompt / script 缺 script / 非法 mode
        assert (await api_client.post("/api/v1/skills", json={"id": "test_skill_bad1", "mode": "llm"})).status_code == 422
        assert (await api_client.post("/api/v1/skills", json={"id": "test_skill_bad2", "mode": "script"})).status_code == 422
        assert (await api_client.post("/api/v1/skills", json={"id": "test_skill_bad3", "mode": "magic", "prompt": "x"})).status_code == 422
        assert (await api_client.delete(f"/api/v1/skills/{kid}")).status_code == 204
        missing = await api_client.get(f"/api/v1/skills/{kid}")
        assert missing.status_code == 404 and missing.json()["code"] == "RESOURCE_NOT_FOUND"
    finally:
        await api_client.delete(f"/api/v1/skills/{kid}")
