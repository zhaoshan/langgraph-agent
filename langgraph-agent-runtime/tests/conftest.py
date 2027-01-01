"""pytest fixtures：集成测试需要本地 docker Postgres（无连接时自动 skip）。"""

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
    """启动真实 app lifespan（Postgres saver/store）+ 内存/ASGI client（FAKE_MODELS=true）。"""
    monkeypatch.setenv("FAKE_MODELS", "true")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "")
    from app.config import get_settings

    get_settings.cache_clear()
    from app.main import app

    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
            timeout=30.0,
            headers={"X-Internal-Token": INTERNAL_TOKEN},
        ) as client:
            yield client
    get_settings.cache_clear()


@pytest.fixture
async def app_instance(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("FAKE_MODELS", "true")
    from app.config import get_settings

    get_settings.cache_clear()
    from app.main import app

    return app


def example_spec_path() -> str:
    return os.path.join(os.path.dirname(__file__), "..", "..", "examples", "agent-spec.example.json")
