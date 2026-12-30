"""阶段 0 骨架健康检查测试（AC-P0-08）。"""

import httpx
import pytest

from app.main import app


@pytest.mark.asyncio
async def test_health_returns_ok__AC_P0_08() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["service"] == "langgraph-agent-runtime"
