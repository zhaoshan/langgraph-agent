"""Runtime composition root：唯一装配 Settings / Postgres saver+store / 编译器 / 注册表 / 引擎 / 服务。"""

from __future__ import annotations

from contextlib import AsyncExitStack
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

from app.config import Settings, get_settings
from app.contexts.compilation.application.contracts import AgentSpecCompilerFacade
from app.contexts.compilation.application.use_cases import CompileAgentSpecUseCase
from app.contexts.compilation.infrastructure.compiler import LangGraphSpecCompiler
from app.contexts.compilation.infrastructure.model_factory import FakeModelFactory, LangChainModelFactory
from app.contexts.execution.application.use_cases.runtime_service import RuntimeService
from app.contexts.execution.infrastructure.engine.langgraph_engine import LangGraphEngine
from app.contexts.execution.infrastructure.engine.registry import GraphRegistry
from app.contexts.execution.infrastructure.persistence.memory_repo import InMemoryRuntimeRepository
from app.contexts.observability.infrastructure.tracer import LangfuseTracer, RecordingTracer
from app.contexts.tools.application.service import ToolExecutionService
from app.contexts.tools.infrastructure.builtin_tools import BuiltinToolBackend
from app.contexts.tools.infrastructure.embeddings import build_embedding_provider, load_embedding_model_config
from app.contexts.tools.infrastructure.http_tool import HttpToolBackend
from app.contexts.tools.infrastructure.mcp_tool import McpToolBackend
from app.contexts.tools.infrastructure.pg_retriever import PgVectorRetriever
from app.contexts.tools.infrastructure.secret_resolver import EnvSecretResolver
from app.shared.logging import log_info, setup_logging


def with_search_path(url: str, schema: str) -> str:
    """附加 search_path=<schema>,public（保留 public 以可见 vector 类型）。"""
    sep = "&" if "?" in url else "?"
    return f"{url}{sep}options={quote(f'-csearch_path={schema},public')}"


@dataclass
class RuntimeContainer:
    settings: Settings
    saver: Any
    store: Any
    model_factory: Any
    tool_runner: Any
    retriever_port: Any
    compiler_facade: AgentSpecCompilerFacade
    registry: GraphRegistry
    engine: LangGraphEngine
    repo: InMemoryRuntimeRepository
    tracer: Any
    service: RuntimeService


async def startup(app: Any) -> None:
    """lifespan 启动：建 Postgres saver/store、装配容器。"""
    settings = get_settings()
    setup_logging(settings.log_level)
    stack = AsyncExitStack()
    cp_url = with_search_path(settings.database_url, settings.checkpointer_schema)
    st_url = with_search_path(settings.database_url, settings.store_schema)

    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
    from langgraph.store.postgres.aio import AsyncPostgresStore

    saver = await stack.enter_async_context(AsyncPostgresSaver.from_conn_string(cp_url))
    await saver.setup()
    store = await stack.enter_async_context(AsyncPostgresStore.from_conn_string(st_url))
    await store.setup()

    model_factory = FakeModelFactory() if settings.fake_models else LangChainModelFactory()
    secret_resolver = EnvSecretResolver()
    embedding_model_row = None
    if not settings.fake_embeddings:
        embedding_model_row = await load_embedding_model_config(settings.database_url)
    embedding_provider = build_embedding_provider(settings, embedding_model_row)
    retriever_port = PgVectorRetriever(settings.database_url, embedding=embedding_provider)
    http_tool_backend = HttpToolBackend(secret_resolver)
    mcp_tool_backend = McpToolBackend(secret_resolver)
    builtin_tool_backend = BuiltinToolBackend(
        http_backend=http_tool_backend,
        secret_resolver=secret_resolver,
        store=store,
        retriever_port=retriever_port,
        mcp_backend=mcp_tool_backend,
        database_url=settings.database_url,
        model_factory=model_factory,
    )
    tool_runner = ToolExecutionService(
        backends={"builtin": builtin_tool_backend, "http": http_tool_backend}
    )
    use_case = CompileAgentSpecUseCase(LangGraphSpecCompiler(), max_cache=settings.compile_cache_size)
    compiler_facade = AgentSpecCompilerFacade(use_case)
    registry = GraphRegistry(
        compiler_facade,
        model_factory=model_factory,
        tool_runner=tool_runner,
        retriever_port=retriever_port,
        checkpointer=saver,
        store=store,
        max_instances=settings.max_instances,
    )
    engine = LangGraphEngine()
    repo = InMemoryRuntimeRepository()
    if settings.langfuse_public_key and settings.langfuse_secret_key:
        tracer: Any = LangfuseTracer(
            public_key=settings.langfuse_public_key,
            secret_key=settings.langfuse_secret_key,
            base_url=settings.langfuse_base_url,
        )
    else:
        tracer = RecordingTracer()
    service = RuntimeService(
        registry=registry,
        engine=engine,
        repo=repo,
        tracer=tracer,
        default_recursion_limit=settings.default_recursion_limit,
    )
    app.state.container = RuntimeContainer(
        settings=settings,
        saver=saver,
        store=store,
        model_factory=model_factory,
        tool_runner=tool_runner,
        retriever_port=retriever_port,
        compiler_facade=compiler_facade,
        registry=registry,
        engine=engine,
        repo=repo,
        tracer=tracer,
        service=service,
    )
    app.state.exit_stack = stack
    log_info("bootstrap", "runtime started", fake_models=settings.fake_models, tracer=type(tracer).__name__)


async def shutdown(app: Any) -> None:
    stack: AsyncExitStack | None = getattr(app.state, "exit_stack", None)
    if stack is not None:
        await stack.aclose()
    log_info("bootstrap", "runtime stopped")
