"""Assets 资源 API：MCP 服务器与技能注册表。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request, Response

from app.contexts.assets.presentation.schemas import (
    CreateMcpServerRequest,
    CreateSkillRequest,
    UpdateMcpServerRequest,
    UpdateSkillRequest,
)
from app.shared.authz import AuthContext, require

router = APIRouter(prefix="/api/v1", tags=["assets"])


def _svc(request: Request) -> Any:
    return request.app.state.container.resource_registry


@router.get("/mcp-servers", summary="列出 MCP 服务器")
async def list_mcp_servers(
    request: Request, include_disabled: bool = Query(default=False), _: AuthContext = Depends(require("tool:read"))
) -> dict[str, Any]:
    return {"mcp_servers": await _svc(request).list_mcp_servers(include_disabled=include_disabled)}


@router.post("/mcp-servers", status_code=201, summary="注册 MCP 服务器")
async def create_mcp_server(
    body: CreateMcpServerRequest, request: Request, response: Response, auth: AuthContext = Depends(require("tool:manage"))
) -> dict[str, Any]:
    payload = body.model_dump()
    payload["server_id"] = payload.pop("id")
    created = await _svc(request).create_mcp_server(**payload, created_by=auth.user_id)
    response.headers["Location"] = f"/api/v1/mcp-servers/{created['id']}"
    return created


@router.get("/mcp-servers/{server_id}", summary="查看 MCP 服务器")
async def get_mcp_server(server_id: str, request: Request, _: AuthContext = Depends(require("tool:read"))) -> dict[str, Any]:
    return await _svc(request).get_mcp_server(server_id)


@router.put("/mcp-servers/{server_id}", summary="更新 MCP 服务器")
async def update_mcp_server(
    server_id: str, body: UpdateMcpServerRequest, request: Request, _: AuthContext = Depends(require("tool:manage"))
) -> dict[str, Any]:
    return await _svc(request).update_mcp_server(server_id, **body.model_dump())


@router.delete("/mcp-servers/{server_id}", status_code=204, summary="删除 MCP 服务器")
async def delete_mcp_server(server_id: str, request: Request, _: AuthContext = Depends(require("tool:manage"))) -> Response:
    await _svc(request).delete_mcp_server(server_id)
    return Response(status_code=204)


@router.get("/skills", summary="列出技能")
async def list_skills(
    request: Request, include_disabled: bool = Query(default=False), _: AuthContext = Depends(require("tool:read"))
) -> dict[str, Any]:
    return {"skills": await _svc(request).list_skills(include_disabled=include_disabled)}


@router.post("/skills", status_code=201, summary="注册技能")
async def create_skill(
    body: CreateSkillRequest, request: Request, response: Response, auth: AuthContext = Depends(require("tool:manage"))
) -> dict[str, Any]:
    payload = body.model_dump()
    payload["skill_id"] = payload.pop("id")
    created = await _svc(request).create_skill(**payload, created_by=auth.user_id)
    response.headers["Location"] = f"/api/v1/skills/{created['id']}"
    return created


@router.get("/skills/{skill_id}", summary="查看技能")
async def get_skill(skill_id: str, request: Request, _: AuthContext = Depends(require("tool:read"))) -> dict[str, Any]:
    return await _svc(request).get_skill(skill_id)


@router.put("/skills/{skill_id}", summary="更新技能")
async def update_skill(
    skill_id: str, body: UpdateSkillRequest, request: Request, _: AuthContext = Depends(require("tool:manage"))
) -> dict[str, Any]:
    return await _svc(request).update_skill(skill_id, **body.model_dump())


@router.delete("/skills/{skill_id}", status_code=204, summary="删除技能")
async def delete_skill(skill_id: str, request: Request, _: AuthContext = Depends(require("tool:manage"))) -> Response:
    await _svc(request).delete_skill(skill_id)
    return Response(status_code=204)
