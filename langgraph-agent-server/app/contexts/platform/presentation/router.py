"""Platform API：系统维护的可支持模型目录（工作台「基础信息 → 模型」从此选择）。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request, Response

from app.contexts.platform.presentation.schemas import CreateSupportedModelRequest, UpdateSupportedModelRequest
from app.shared.authz import AuthContext, require

router = APIRouter(prefix="/api/v1/platform", tags=["platform"])


def _svc(request: Request) -> Any:
    return request.app.state.container.model_catalog


@router.get("/models", summary="列出系统支持的模型目录")
async def list_supported_models(
    request: Request,
    include_disabled: bool = Query(default=False),
    kind: str = Query(default="chat", description="chat / embedding / all"),
    _: AuthContext = Depends(require("agent:read")),
) -> dict[str, Any]:
    if kind not in {"chat", "embedding", "all"}:
        from app.contexts.platform.domain.models import InvalidModelError

        raise InvalidModelError("kind 必须为 chat / embedding / all")
    filter_kind = None if kind == "all" else kind
    return {"models": await _svc(request).list_models(include_disabled=include_disabled, kind=filter_kind)}


@router.post("/models", status_code=201, summary="新增系统支持的模型")
async def create_supported_model(
    body: CreateSupportedModelRequest,
    request: Request,
    response: Response,
    _: AuthContext = Depends(require("settings:write")),
) -> dict[str, Any]:
    payload = body.model_dump()
    payload["model_id"] = payload.pop("id")
    created = await _svc(request).create_model(**payload)
    response.headers["Location"] = f"/api/v1/platform/models/{created['id']}"
    return created


@router.put("/models/{model_id}", summary="更新系统支持的模型")
async def update_supported_model(
    model_id: str,
    body: UpdateSupportedModelRequest,
    request: Request,
    _: AuthContext = Depends(require("settings:write")),
) -> dict[str, Any]:
    return await _svc(request).update_model(model_id, **body.model_dump())


@router.delete("/models/{model_id}", status_code=204, summary="删除系统支持的模型")
async def delete_supported_model(
    model_id: str,
    request: Request,
    _: AuthContext = Depends(require("settings:write")),
) -> Response:
    await _svc(request).delete_model(model_id)
    return Response(status_code=204)
