"""Server 测试 fixtures：本地 Postgres + FakeRuntimeClient 注入。"""

from __future__ import annotations

import os
import socket
from collections.abc import AsyncIterator

import httpx
import pytest

INTERNAL_TOKEN = "dev-internal" + "-token-change-me"

# 集成测试写入真实本地 Postgres：测试夹具结束后仅清理本测试新增的行，避免污染开发库。
# （platform_models 与 *_migrations 不在清理范围内）
_CLEANUP_QUERIES: list[tuple[str, str, str]] = [
    ("session_messages", "SELECT id FROM public.session_messages", "DELETE FROM public.session_messages WHERE id = %s"),
    ("session_runs", "SELECT run_id FROM public.session_runs", "DELETE FROM public.session_runs WHERE run_id = %s"),
    ("user_sessions", "SELECT session_id FROM public.user_sessions", "DELETE FROM public.user_sessions WHERE session_id = %s"),
    ("eval_results", "SELECT result_id FROM public.eval_results", "DELETE FROM public.eval_results WHERE result_id = %s"),
    ("eval_items", "SELECT item_id FROM public.eval_items", "DELETE FROM public.eval_items WHERE item_id = %s"),
    ("eval_experiments", "SELECT experiment_id FROM public.eval_experiments", "DELETE FROM public.eval_experiments WHERE experiment_id = %s"),
    ("eval_evaluators", "SELECT evaluator_id FROM public.eval_evaluators", "DELETE FROM public.eval_evaluators WHERE evaluator_id = %s"),
    ("eval_datasets", "SELECT dataset_id FROM public.eval_datasets", "DELETE FROM public.eval_datasets WHERE dataset_id = %s"),
    ("knowledge_chunks", "SELECT chunk_id FROM public.knowledge_chunks", "DELETE FROM public.knowledge_chunks WHERE chunk_id = %s"),
    ("knowledge_documents", "SELECT document_id FROM public.knowledge_documents", "DELETE FROM public.knowledge_documents WHERE document_id = %s"),
    ("knowledge_collections", "SELECT collection_id FROM public.knowledge_collections", "DELETE FROM public.knowledge_collections WHERE collection_id = %s"),
    ("platform_tool_versions", "SELECT tool_id, version FROM public.platform_tool_versions", "DELETE FROM public.platform_tool_versions WHERE tool_id = %s AND version = %s"),
    ("tools", "SELECT tool_id FROM public.tools", "DELETE FROM public.tools WHERE tool_id = %s"),
    ("mcp_servers", "SELECT server_id FROM public.mcp_servers", "DELETE FROM public.mcp_servers WHERE server_id = %s"),
    ("skills", "SELECT skill_id FROM public.skills", "DELETE FROM public.skills WHERE skill_id = %s"),
    ("graph_layouts", "SELECT agent_id, graph_id FROM public.graph_layouts", "DELETE FROM public.graph_layouts WHERE agent_id = %s AND graph_id = %s"),
    ("agent_audits", "SELECT id FROM public.agent_audits", "DELETE FROM public.agent_audits WHERE id = %s"),
    ("published_pointers", "SELECT agent_id FROM public.published_pointers", "DELETE FROM public.published_pointers WHERE agent_id = %s"),
    ("agent_specs", "SELECT spec_id FROM public.agent_specs", "DELETE FROM public.agent_specs WHERE spec_id = %s"),
    ("agents", "SELECT agent_id FROM public.agents", "DELETE FROM public.agents WHERE agent_id = %s"),
]


async def _existing_public_tables(conn: object) -> set[str]:
    cur = await conn.execute("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'")  # type: ignore[attr-defined]
    return {str(row[0]) for row in await cur.fetchall()}


async def _snapshot_test_rows() -> dict[str, set[tuple[object, ...]]]:
    import psycopg

    snapshot: dict[str, set[tuple[object, ...]]] = {}
    async with await psycopg.AsyncConnection.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        existing = await _existing_public_tables(conn)
        for table, select_sql, _ in _CLEANUP_QUERIES:
            if table not in existing:
                snapshot[table] = set()
                continue
            cur = await conn.execute(select_sql)
            snapshot[table] = {tuple(row) for row in await cur.fetchall()}
    return snapshot


async def _cleanup_new_rows(before: dict[str, set[tuple[object, ...]]]) -> None:
    import psycopg

    async with await psycopg.AsyncConnection.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        existing = await _existing_public_tables(conn)
        for table, select_sql, delete_sql in _CLEANUP_QUERIES:
            if table not in existing:
                continue
            cur = await conn.execute(select_sql)
            current = {tuple(row) for row in await cur.fetchall()}
            new_keys = current - before.get(table, set())
            for key in sorted(new_keys, key=str):
                await conn.execute(delete_sql, key)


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
            before = await _snapshot_test_rows()
            try:
                yield client
            finally:
                await _cleanup_new_rows(before)
    get_settings.cache_clear()
