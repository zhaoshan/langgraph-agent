"""Compilation internal API：spec 编译/校验。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request

from app.contexts.compilation.presentation.schemas import SpecRequest
from app.shared.internal_auth import require_internal_token

router = APIRouter(prefix="/internal/v1/spec", tags=["compilation"], dependencies=[Depends(require_internal_token)])


def _container(request: Request) -> Any:
    return request.app.state.container


@router.post("/compile")
async def compile_spec(body: SpecRequest, request: Request) -> dict[str, Any]:
    c = _container(request)
    outcome = c.compiler_facade.compile_spec(
        body.spec,
        model_factory=c.model_factory,
        tool_runner=c.tool_runner,
        retriever_port=c.retriever_port,
        checkpointer=c.saver,
        store=c.store,
    )
    return {
        "ok": outcome.ok,
        "spec_hash": outcome.spec_hash,
        "compiler_version": outcome.compiler_version,
        "mermaid": outcome.mermaid,
        "findings": outcome.findings,
        "errors": outcome.errors,
        "warnings": outcome.warnings,
    }


@router.post("/validate")
async def validate_spec(body: SpecRequest, request: Request) -> dict[str, Any]:
    c = _container(request)
    return c.compiler_facade.validate_spec(body.spec)
