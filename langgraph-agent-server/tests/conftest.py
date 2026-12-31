"""Server 测试 fixtures：本地 Postgres + FakeRuntimeClient 注入。"""

from __future__ import annotations

import os
import socket
from collections.abc import AsyncIterator

import httpx
import pytest

INTERNAL_TOKEN = "dev-internal" + "-token-change-me"

# 测试/CI 环境默认值（生产配置走 .env / 环境变量；见 .env.example）
os.environ.setdefault(
    "DATABASE_URL", "postgresql://langgraph:langgraph_dev_password@127.0.0.1:5433/langgraph_agent"
)
os.environ.setdefault("INTERNAL_TOKEN", INTERNAL_TOKEN)
os.environ.setdefault("RUNTIME_BASE_URL", "http://127.0.0.1:8010")
os.environ.setdefault("FAKE_EMBEDDINGS", "true")
os.environ.setdefault("EMBEDDING_DIMS", "64")


def pg_reachable(host: str = "127.0.0.1", port: int = 5433) -> bool:
    try:
        with socket.create_connection((host, port), timeout=1):
            return True
    except OSError:
        return False


requires_postgres = pytest.mark.skipif(not pg_reachable(), reason="local postgres (127.0.0.1:5433) not running")


@pytest.fixture
async def api_client(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[httpx.AsyncClient]:
    """启动 server lifespan（真实 Postgres + FakeRuntimeClient）→ ASGI client。"""
    from app.config import get_settings

    get_settings.cache_clear()

    import app.bootstrap as bootstrap_mod
    from tests.fakes import FakeRuntimeClient

    fake = FakeRuntimeClient()
    monkeypatch.setattr(bootstrap_mod, "RuntimeClient", lambda *a, **k: fake)

    from app.main import app

    async with app.router.lifespan_context(app):
        app.state.container.runtime_client = fake  # 便于测试断言
        app.state.fake_runtime = fake
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test", timeout=30.0) as client:
            yield client
    get_settings.cache_clear()
