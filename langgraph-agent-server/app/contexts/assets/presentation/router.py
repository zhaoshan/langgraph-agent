"""Assets API：工具注册表（/api/v1/tools）。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request, Response

from app.contexts.assets.presentation.schemas import CreateToolRequest, UpdateToolRequest
from app.shared.authz import AuthContext, require

router = APIRouter(prefix="/api/v1/tools", tags=["assets"])


def _svc(request: Request) -> Any:
    return request.app.state.container.tool_registry


@router.get("", summary="列出工具注册表")
async def list_tools(
    request: Request,
    type: str | None = Query(default=None),
    include_disabled: bool = Query(default=False),
    _: AuthContext = Depends(require("tool:read")),
) -> dict[str, Any]:
    return {"tools": await _svc(request).list_tools(type=type, include_disabled=include_disabled)}


@router.post("", status_code=201, summary="注册工具")
async def create_tool(
    body: CreateToolRequest,
    request: Request,
    response: Response,
    auth: AuthContext = Depends(require("tool:manage")),
) -> dict[str, Any]:
    payload = body.model_dump()
    payload["tool_id"] = payload.pop("id")
    created = await _svc(request).create_tool(**payload, created_by=auth.user_id)
    response.headers["Location"] = f"/api/v1/tools/{created['id']}"
    return created


@router.get("/{tool_id}", summary="查看工具")
async def get_tool(
    tool_id: str,
    request: Request,
    _: AuthContext = Depends(require("tool:read")),
) -> dict[str, Any]:
    return await _svc(request).get_tool(tool_id)


@router.put("/{tool_id}", summary="更新工具")
async def update_tool(
    tool_id: str,
    body: UpdateToolRequest,
    request: Request,
    _: AuthContext = Depends(require("tool:manage")),
) -> dict[str, Any]:
    return await _svc(request).update_tool(tool_id, **body.model_dump())


@router.delete("/{tool_id}", status_code=204, summary="删除工具")
async def delete_tool(
    tool_id: str,
    request: Request,
    _: AuthContext = Depends(require("tool:manage")),
) -> Response:
    await _svc(request).delete_tool(tool_id)
    return Response(status_code=204)
