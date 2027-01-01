"""Assets API：工具注册表（/api/v1/tools）。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request, Response

from app.contexts.assets.domain.models import DEFAULT_BUILTIN_TOOLS
from app.contexts.assets.presentation.schemas import CreateToolRequest, UpdateToolRequest
from app.shared.authz import AuthContext, require

router = APIRouter(prefix="/api/v1/tools", tags=["assets"])


def _svc(request: Request) -> Any:
    return request.app.state.container.tool_registry


@router.get("/builtin", summary="列出系统预置内置工具目录")
async def list_builtin_tools(_: AuthContext = Depends(require("tool:read"))) -> dict[str, Any]:
    return {"tools": [dict(t) for t in DEFAULT_BUILTIN_TOOLS]}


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


@router.get("/{tool_id}/versions", summary="列出平台工具历史版本")
async def list_tool_versions(
    tool_id: str, request: Request, _: AuthContext = Depends(require("tool:read"))
) -> dict[str, Any]:
    return {"tool_id": tool_id, "versions": await _svc(request).list_tool_versions(tool_id)}


@router.get("/{tool_id}/versions/{version}", summary="查看平台工具指定版本快照")
async def get_tool_version(
    tool_id: str, version: int, request: Request, _: AuthContext = Depends(require("tool:read"))
) -> dict[str, Any]:
    snapshot = await _svc(request).resolve_tool(tool_id, version)
    if snapshot is None:
        from app.contexts.assets.domain.models import ToolNotFoundError

        raise ToolNotFoundError(f"工具版本不存在: {tool_id}@{version}")
    return snapshot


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
