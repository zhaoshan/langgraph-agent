"""Server composition root：Settings / Postgres / 仓储 / runtime client / 领域服务装配。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.boundary.publish_lock import PublishLock
from app.boundary.runtime_client import RuntimeClient
from app.config import Settings, get_settings
from app.contexts.assets.application.contracts import ToolCatalogFacade
from app.contexts.assets.application.knowledge_service import KnowledgeService
from app.contexts.assets.application.resource_service import ResourceRegistryService
from app.contexts.assets.application.service import ToolRegistryService
from app.contexts.assets.infrastructure.embeddings import build_embedding_provider
from app.contexts.assets.infrastructure.repository import AssetsRepository
from app.contexts.authoring.application.contracts import AuthoringCatalogFacade
from app.contexts.authoring.application.service import AuthoringService
from app.contexts.authoring.infrastructure.repository import AuthoringRepository
from app.contexts.execution.application.service import ExecutionService
from app.contexts.execution.infrastructure.repository import ExecutionRepository
from app.contexts.platform.application.service import ModelCatalogService
from app.contexts.platform.infrastructure.repository import PlatformRepository
from app.contexts.quality.application.service import EvalService
from app.contexts.quality.infrastructure.repository import EvalRepository
from app.databases.pg import PgDatabase
from app.shared.logging import log_info, setup_logging


@dataclass
class ServerContainer:
    settings: Settings
    db: PgDatabase
    runtime_client: RuntimeClient
    authoring_repo: AuthoringRepository
    authoring: AuthoringService
    catalog: AuthoringCatalogFacade
    execution_repo: ExecutionRepository
    execution: ExecutionService
    eval_repo: EvalRepository
    eval_service: EvalService
    platform_repo: PlatformRepository
    model_catalog: ModelCatalogService
    assets_repo: AssetsRepository
    tool_registry: ToolRegistryService
    tool_catalog: ToolCatalogFacade
    knowledge: KnowledgeService
    resource_registry: ResourceRegistryService


async def startup(app: Any) -> None:
    settings = get_settings()
    setup_logging(settings.log_level)
    db = PgDatabase(settings.database_url)
    await db.open()

    authoring_repo = AuthoringRepository(db)
    await authoring_repo.ensure_schema()
    execution_repo = ExecutionRepository(db)
    await execution_repo.ensure_schema()
    eval_repo = EvalRepository(db)
    await eval_repo.ensure_schema()
    platform_repo = PlatformRepository(db)
    await platform_repo.ensure_schema()
    assets_repo = AssetsRepository(db)
    await assets_repo.ensure_schema()
    tool_registry = ToolRegistryService(repo=assets_repo)
    tool_catalog = ToolCatalogFacade(tool_registry)
    resource_registry = ResourceRegistryService(repo=assets_repo)
    model_catalog = ModelCatalogService(repo=platform_repo)
    await model_catalog.ensure_seed(settings.supported_models_seed)
    embedding_model = await platform_repo.get_embedding_model()
    embedding_provider = build_embedding_provider(settings, embedding_model)
    knowledge = KnowledgeService(repo=assets_repo, embedding=embedding_provider)

    runtime_client = RuntimeClient(
        settings.runtime_base_url,
        internal_token=settings.internal_token,
        timeout=settings.runtime_timeout_seconds,
        load_timeout=settings.runtime_load_timeout_seconds,
    )
    publish_lock = PublishLock(
        settings.redis_url, ttl_seconds=settings.publish_lock_ttl_seconds, key_prefix=settings.redis_key_prefix
    )
    authoring = AuthoringService(repo=authoring_repo, runtime=runtime_client, lock=publish_lock, tool_catalog=tool_catalog)
    catalog = AuthoringCatalogFacade(authoring)
    execution = ExecutionService(runtime=runtime_client, repo=execution_repo, catalog=catalog)
    eval_service = EvalService(repo=eval_repo)

    app.state.container = ServerContainer(
        settings=settings,
        db=db,
        runtime_client=runtime_client,
        authoring_repo=authoring_repo,
        authoring=authoring,
        catalog=catalog,
        execution_repo=execution_repo,
        execution=execution,
        eval_repo=eval_repo,
        eval_service=eval_service,
        platform_repo=platform_repo,
        model_catalog=model_catalog,
        assets_repo=assets_repo,
        tool_registry=tool_registry,
        tool_catalog=tool_catalog,
        knowledge=knowledge,
        resource_registry=resource_registry,
    )
    log_info("bootstrap", "server started", runtime=settings.runtime_base_url, auth_mode=settings.auth_mode)


async def shutdown(app: Any) -> None:
    container: ServerContainer | None = getattr(app.state, "container", None)
    if container is not None:
        try:
            await container.runtime_client.close()
        finally:
            await container.db.close()
    log_info("bootstrap", "server stopped")
