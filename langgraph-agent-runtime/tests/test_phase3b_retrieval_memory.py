"""阶段 3B：pgvector 检索器、证据融合、memory 工具测试（离线）。"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.store.memory import InMemoryStore

from app.contexts.compilation.application.use_cases import CompileAgentSpecUseCase
from app.contexts.compilation.domain.spec import AgentSpec, RetrieverDef, ToolDef
from app.contexts.compilation.infrastructure.compiler import LangGraphSpecCompiler
from app.contexts.compilation.infrastructure.model_factory import FakeModelFactory
from app.contexts.tools.application.service import ToolExecutionService
from app.contexts.tools.domain.fusion import fuse_evidence
from app.contexts.tools.infrastructure.builtin_tools import BuiltinToolBackend
from app.contexts.tools.infrastructure.embeddings import (
    HashEmbeddingProvider,
    OpenAICompatibleEmbeddingProvider,
    build_embedding_provider,
    load_embedding_model_config,
)
from app.contexts.tools.infrastructure.http_tool import HttpToolBackend
from app.contexts.tools.infrastructure.pg_retriever import PgVectorRetriever
from app.contexts.tools.infrastructure.secret_resolver import EnvSecretResolver


def _service(store: Any = None) -> ToolExecutionService:
    resolver = EnvSecretResolver()
    http_backend = HttpToolBackend(resolver)
    builtin = BuiltinToolBackend(http_backend=http_backend, secret_resolver=resolver, store=store)
    return ToolExecutionService(backends={"builtin": builtin, "http": http_backend})


async def test_pg_retriever_query_and_degrade__AC_P3B_02(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, Any] = {}

    class FakeCursor:
        async def __aenter__(self) -> FakeCursor:
            return self

        async def __aexit__(self, *args: Any) -> None:
            return None

        async def execute(self, sql: str, params: Any) -> None:
            captured["sql"] = sql
            captured["params"] = params

        async def fetchall(self) -> list[dict[str, Any]]:
            return [
                {"chunk_id": "kchk_1", "document_id": "kdoc_1", "collection_id": "help_center", "content": "提前结清可线上办理", "metadata": {"section": "指南"}, "document_title": "指南", "vector_score": 0.82},
            ]

    class FakeConn:
        def cursor(self, row_factory: Any = None) -> FakeCursor:
            return FakeCursor()

        async def __aenter__(self) -> FakeConn:
            return self

        async def __aexit__(self, *args: Any) -> None:
            return None

    async def fake_connect(*args: Any, **kwargs: Any) -> FakeConn:
        captured["dsn"] = args[0]
        return FakeConn()

    monkeypatch.setattr("psycopg.AsyncConnection.connect", fake_connect)
    retriever = RetrieverDef(
        id="kb",
        type="vector",
        config={"collection": "help_center"},
        top_k=3,
        min_score=0.2,
    )
    port = PgVectorRetriever("postgresql://fake/db")
    docs = await port.search(retriever, "提前结清怎么办理")
    assert len(docs) == 1
    assert docs[0]["content"] == "提前结清可线上办理"
    assert docs[0]["source"] == "指南"
    assert docs[0]["section"] == "指南"
    assert docs[0]["vector_score"] == 0.82
    assert docs[0]["keyword_score"] > 0
    assert docs[0]["score"] == docs[0]["hybrid_score"] == round(0.7 * 0.82 + 0.3 * docs[0]["keyword_score"], 6)
    assert captured["params"][1] == "help_center"
    assert captured["params"][2] == 64
    assert captured["params"][3].startswith("[")  # query vector literal

    # 数据库失败 -> 降级 []，不抛异常
    async def failing_connect(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("db down")

    monkeypatch.setattr("psycopg.AsyncConnection.connect", failing_connect)
    assert await port.search(retriever, "提前结清") == []

    # 空 query/collection 直接返回 []
    assert await port.search(retriever, "  ") == []
    assert await port.search(RetrieverDef(id="x", config={}), "q") == []


async def test_fusion_and_retrieval_node__AC_P3B_03() -> None:
    raw = [
        {"content": "提前结清可以在线申请", "source": "A", "score": 0.8},
        {"content": "提前结清可以在线申请", "source": "B", "score": 0.7},  # 重复内容去重
        {"content": "无关文档", "source": "C", "score": 0.9},
    ]
    fused = fuse_evidence(
        raw,
        "提前结清怎么办理",
        {"alpha": 0.4, "beta": 0.5, "gamma": 0.1, "min_final_score": 0.05, "top_k": 2},
    )
    assert len(fused) == 2
    assert fused[0]["content"] == "提前结清可以在线申请"
    assert fused[0]["source"] in {"A"}
    assert fused[0]["fused_score"] > fused[1]["fused_score"]
    assert fused[0]["base_score"] == 0.8

    class FakeRetriever:
        def __init__(self) -> None:
            self.calls: list[dict[str, Any]] = []

        async def search(self, retriever: Any, query: str, *, fusion: dict[str, Any] | None = None) -> list[dict[str, Any]]:
            self.calls.append({"id": retriever.id, "query": query, "fusion": fusion})
            return [{"content": f"doc:{retriever.id}:{query}", "source": retriever.id, "score": 0.9}]

    fake = FakeRetriever()
    spec = AgentSpec.model_validate(
        {
            "schema_version": "1.0",
            "agent": {"id": "rag-agent", "name": "rag"},
            "models": {"default": {"provider": "openai", "name": "fake"}},
            "state": {"channels": [{"name": "messages", "type": "messages", "reducer": "add_messages"}, {"name": "retrieved_docs", "type": "list", "reducer": "replace"}]},
            "retrievers": [{"id": "kb", "type": "vector", "config": {"collection": "help_center"}}],
            "graph": {
                "entry": "retrieve_kb",
                "nodes": [
                    {"id": "retrieve_kb", "type": "retrieval", "retrievers": ["kb"], "query_from": "last_user_message", "fusion": {"enabled": True, "alpha": 0.4, "beta": 0.5, "top_k": 5}},
                    {"id": "finish", "type": "end"},
                ],
                "edges": [{"from": "retrieve_kb", "to": "finish"}],
            },
        }
    )
    use_case = CompileAgentSpecUseCase(LangGraphSpecCompiler(), max_cache=4)
    outcome = use_case.execute(
        spec,
        model_factory=FakeModelFactory(),
        tool_runner=_service(),
        retriever_port=fake,  # type: ignore[arg-type]
        checkpointer=InMemorySaver(),
    )
    assert outcome.ok is True
    state = await outcome.graph.ainvoke(
        {"messages": [{"role": "user", "content": "如何提前结清"}]},
        config={"configurable": {"thread_id": "t-rag"}},
    )
    assert state["retrieved_docs"][0]["content"] == "doc:kb:如何提前结清"
    assert fake.calls[0]["fusion"]["enabled"] is True


async def test_memory_tools__AC_P3B_04() -> None:
    store = InMemoryStore()
    svc = _service(store=store)
    store_tool = ToolDef(id="store_memory", type="builtin", config={"builtin": "store_memory"})
    search_tool = ToolDef(id="memory_search", type="builtin", config={"builtin": "memory_search"})

    bad = await svc.invoke(store_tool, {"namespace": "user:u1"}, state={})
    assert bad["ok"] is False and bad["error_code"] == "TOOL_ARGUMENT_INVALID"

    written = await svc.invoke(
        store_tool,
        {"namespace": "user:u1", "key": "profile", "value": {"name": "张三", "preference": "提前结清咨询"}},
        state={},
    )
    assert written["ok"] is True
    assert written["data"] == {"namespace": ["user", "u1"], "key": "profile", "stored": True}

    found = await svc.invoke(search_tool, {"namespace": "user:u1", "query": "提前结清", "limit": 3}, state={})
    assert found["ok"] is True
    items = found["data"]["items"]
    assert len(items) == 1
    assert items[0]["key"] == "profile"
    assert items[0]["score"] > 0
    assert items[0]["value"]["name"] == "张三"

    # 无 store 时返回结构化未实现/不可用错误
    no_store = await _service().invoke(search_tool, {"namespace": "user:u1", "query": "x"}, state={})
    assert no_store["ok"] is False and no_store["error_code"] == "TOOL_NOT_IMPLEMENTED"


async def test_embedding_provider_and_fallback__AC_P3E_04(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = request.content.decode()
        return httpx.Response(200, json={"data": [{"index": 0, "embedding": [0.5, 0.5]}]})

    provider = OpenAICompatibleEmbeddingProvider(
        model="nvidia/nemotron-3.5-embed-1b",
        base_url="https://openrouter.ai/api/v1",
        api_key="k",
        dims=2,
        transport=httpx.MockTransport(handler),
    )
    assert provider.dims == 2
    vecs = await provider.embed(["提前结清"])
    assert seen["url"].endswith("/embeddings")
    assert seen["auth"] == "Bearer k"
    assert '"input_type":"passage"' in seen["body"]
    assert vecs == [[0.5, 0.5]]
    await provider.embed(["查询"], input_type="query")
    assert '"input_type":"query"' in seen["body"]

    def failing(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="error")

    fb = OpenAICompatibleEmbeddingProvider(model="m", base_url="https://x/v1", api_key="k", dims=4, transport=httpx.MockTransport(failing))
    out = await fb.embed(["fallback text"])
    assert len(out) == 1 and len(out[0]) == 4

    h = HashEmbeddingProvider(dims=6)
    assert len((await h.embed(["x"]))[0]) == 6


async def test_platform_embedding_config_from_db__AC_P3E_04(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEST_PLATFORM_EMB_KEY", "sk-test-emb")
    captured: dict[str, Any] = {}

    class FakeCursor:
        async def __aenter__(self) -> FakeCursor:
            return self

        async def __aexit__(self, *args: Any) -> None:
            return None

        async def execute(self, sql: str, params: Any = None) -> None:
            captured["sql"] = sql

        async def fetchone(self) -> dict[str, Any]:
            return {
                "provider": "openrouter",
                "name": "nvidia/nemotron-3.5-embed-1b",
                "base_url": "https://openrouter.ai/api/v1",
                "secret_ref": "env:" + "TEST_PLATFORM_EMB_KEY",
                "dimensions": 2048,
            }

    class FakeConn:
        def cursor(self, row_factory: Any = None) -> FakeCursor:
            return FakeCursor()

        async def __aenter__(self) -> FakeConn:
            return self

        async def __aexit__(self, *args: Any) -> None:
            return None

    async def fake_connect(*args: Any, **kwargs: Any) -> FakeConn:
        captured["dsn"] = args[0]
        return FakeConn()

    monkeypatch.setattr("psycopg.AsyncConnection.connect", fake_connect)
    row = await load_embedding_model_config("postgresql://fake/db")
    assert row is not None
    assert "platform_models" in captured["sql"] and "embedding" in captured["sql"]
    assert row["name"] == "nvidia/nemotron-3.5-embed-1b"

    settings = SimpleNamespace(
        fake_embeddings=False,
        embedding_model="env-fallback-model",
        embedding_base_url="https://fallback/v1",
        embedding_secret_ref="",  # nosec B106 - 测试占位空值
        embedding_api_key="",
        embedding_dims=64,
        embedding_timeout_seconds=5.0,
    )
    provider = build_embedding_provider(settings, row)
    assert isinstance(provider, OpenAICompatibleEmbeddingProvider)
    assert provider.model == "nvidia/nemotron-3.5-embed-1b"
    assert provider.base_url == "https://openrouter.ai/api/v1"
    assert provider.dims == 2048

    # 假向量模式优先：不受 DB 配置影响
    settings.fake_embeddings = True
    assert isinstance(build_embedding_provider(settings, row), HashEmbeddingProvider)

    # 无 DB 行时回退 env 配置
    settings.fake_embeddings = False
    settings.embedding_secret_ref = "env:" + "TEST_PLATFORM_EMB_KEY"
    fallback = build_embedding_provider(settings, None)
    assert isinstance(fallback, OpenAICompatibleEmbeddingProvider)
    assert fallback.model == "env-fallback-model" and fallback.dims == 64
