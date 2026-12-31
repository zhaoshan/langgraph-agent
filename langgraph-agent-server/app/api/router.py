"""汇总各 context 的 API 路由（/api/v1）。"""

from __future__ import annotations

from fastapi import APIRouter

from app.contexts.assets.presentation.knowledge_router import router as knowledge_router
from app.contexts.assets.presentation.resources_router import router as resources_router
from app.contexts.assets.presentation.router import router as assets_router
from app.contexts.authoring.presentation.router import router as authoring_router
from app.contexts.execution.presentation.router import router as execution_router
from app.contexts.platform.presentation.router import router as platform_router
from app.contexts.quality.presentation.router import router as quality_router

api_router = APIRouter()
api_router.include_router(authoring_router)
api_router.include_router(execution_router)
api_router.include_router(quality_router)
api_router.include_router(platform_router)
api_router.include_router(assets_router)
api_router.include_router(knowledge_router)
api_router.include_router(resources_router)
