"""Assets 工具注册表 API 测试（真实 Postgres + FastAPI lifespan）。"""

from __future__ import annotations

import httpx

from tests.conftest import requires_postgres

pytestmark = requires_postgres


def _ref(name: str) -> str:
    return "env:" + name


async def test_tools_registry_crud__AC_P3A_01(api_client: httpx.AsyncClient) -> None:
    tool_id = "test_tool_crud_verify"
    await api_client.delete(f"/api/v1/tools/{tool_id}")
    try:
        created = await api_client.post(
            "/api/v1/tools",
            json={
                "id": tool_id,
                "name": "Echo Tool",
                "description": "test runtime echo",
                "type": "http",
                "config": {"method": "GET", "url": "https://api.example.com/echo/{id}"},
                "input_schema": {"type": "object", "properties": {"text": {"type": "string"}}},
                "timeout_seconds": 5,
                "retry": {"max_retries": 1, "backoff_ms": 0},
                "consequential": False,
                "approval_required": False,
            },
        )
        assert created.status_code == 201, created.text
        assert created.headers.get("location") == f"/api/v1/tools/{tool_id}"
        body = created.json()
        assert body["id"] == tool_id and body["tool_id"] == tool_id
        assert body["type"] == "http"
        assert body["config"] == {"method": "GET", "url": "https://api.example.com/echo/{id}"}
        assert body["retry"] == {"max_retries": 1, "backoff_ms": 0}
        assert body["enabled"] is True

        # duplicate -> 409
        dup = await api_client.post(
            "/api/v1/tools",
            json={"id": tool_id, "type": "http", "config": {"url": "https://api.example.com/echo/{id}"}},
        )
        assert dup.status_code == 409
        assert dup.json()["code"] == "TOOL_ALREADY_EXISTS"

        # list / get
        listing = (await api_client.get("/api/v1/tools")).json()["tools"]
        assert any(t["id"] == tool_id for t in listing)
        got = await api_client.get(f"/api/v1/tools/{tool_id}")
        assert got.status_code == 200
        assert got.json()["name"] == "Echo Tool"

        # update + disable
        updated = await api_client.put(
            f"/api/v1/tools/{tool_id}",
            json={"description": "updated desc", "timeout_seconds": 12, "enabled": False},
        )
        assert updated.status_code == 200
        assert updated.json()["description"] == "updated desc"
        assert updated.json()["timeout_seconds"] == 12
        assert updated.json()["enabled"] is False
        assert tool_id not in {t["id"] for t in (await api_client.get("/api/v1/tools")).json()["tools"]}
        assert tool_id in {t["id"] for t in (await api_client.get("/api/v1/tools?include_disabled=true")).json()["tools"]}
        # type filter
        assert tool_id in {t["id"] for t in (await api_client.get("/api/v1/tools?type=http&include_disabled=true")).json()["tools"]}

        # delete -> 204, then 404
        deleted = await api_client.delete(f"/api/v1/tools/{tool_id}")
        assert deleted.status_code == 204
        missing = await api_client.get(f"/api/v1/tools/{tool_id}")
        assert missing.status_code == 404
        assert missing.json()["code"] == "TOOL_NOT_FOUND"
        missing_put = await api_client.put(f"/api/v1/tools/{tool_id}", json={"name": "x"})
        assert missing_put.status_code == 404
        missing_del = await api_client.delete(f"/api/v1/tools/{tool_id}")
        assert missing_del.status_code == 404
    finally:
        await api_client.delete(f"/api/v1/tools/{tool_id}")


async def test_tools_validation_errors__AC_P3A_01(api_client: httpx.AsyncClient) -> None:
    # 非法 type
    bad_type = await api_client.post(
        "/api/v1/tools", json={"id": "test_tool_bad_type", "type": "shell", "config": {}}
    )
    assert bad_type.status_code == 422

    # 平台工具只允许 http；内置执行器走只读 builtin 目录 / Agent 内联引用
    builtin_type = await api_client.post("/api/v1/tools", json={"id": "test_tool_no_builtin", "type": "builtin", "config": {"builtin": "echo"}})
    assert builtin_type.status_code == 422

    # http 缺 url / 非法 url
    no_url = await api_client.post("/api/v1/tools", json={"id": "test_tool_no_url", "type": "http", "config": {}})
    assert no_url.status_code == 422
    bad_url = await api_client.post(
        "/api/v1/tools",
        json={"id": "test_tool_bad_url", "type": "http", "config": {"url": "ftp://example.com"}},
    )
    assert bad_url.status_code == 422

    # 明文密钥（禁止入库）与合法引用
    invalid_ref = "plain" + "text-secret"
    raw_secret = await api_client.post(
        "/api/v1/tools",
        json={"id": "test_tool_raw_secret", "type": "http", "config": {"url": "https://api.example.com", "secret_ref": invalid_ref}},
    )
    assert raw_secret.status_code == 422
    raw_header_secret = await api_client.post(
        "/api/v1/tools",
        json={
            "id": "test_tool_nested_secret",
            "type": "http",
            "config": {"url": "https://api.example.com", "headers": {"Authorization": "Bearer x"}, "nested": {"secret_ref": invalid_ref}},
        },
    )
    assert raw_header_secret.status_code == 422

    valid_ref = _ref("TEST_TOOL_KEY")
    created = await api_client.post(
        "/api/v1/tools",
        json={
            "id": "test_tool_valid_ref",
            "type": "http",
            "config": {"url": "https://api.example.com/{id}", "secret_ref": valid_ref, "headers": {"X-Key": "{{secret:TEST_TOOL_KEY}}"}},
        },
    )
    assert created.status_code == 201, created.text
    try:
        # 超时范围 / 重试范围 / 未知字段
        bad_timeout = await api_client.put("/api/v1/tools/test_tool_valid_ref", json={"timeout_seconds": 0})
        assert bad_timeout.status_code == 422
        bad_retry = await api_client.put("/api/v1/tools/test_tool_valid_ref", json={"retry": {"max_retries": 99}})
        assert bad_retry.status_code == 422
        extra = await api_client.post(
            "/api/v1/tools", json={"id": "test_tool_extra", "type": "http", "config": {"url": "https://api.example.com"}, "unknown_field": 1}
        )
        assert extra.status_code == 422
    finally:
        await api_client.delete("/api/v1/tools/test_tool_valid_ref")
