"""汇总各 context 的 internal 路由。"""

from __future__ import annotations

from fastapi import APIRouter

from app.contexts.compilation.presentation.router import router as compilation_router
from app.contexts.execution.presentation.router import router as execution_router

api_router = APIRouter()
api_router.include_router(compilation_router)
api_router.include_router(execution_router)
