"""Authoring API：agents / spec 草稿 / 校验 / 审计 / 发布 / 版本 / 回滚 / 差异 / 布局。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Header, Query, Request

from app.contexts.authoring.presentation.schemas import (
    CreateAgentRequest,
    LayoutRequest,
    PublishRequest,
    RollbackRequest,
    SaveSpecRequest,
)
from app.shared.authz import AuthContext, require

router = APIRouter(prefix="/api/v1", tags=["authoring"])


def _svc(request: Request) -> Any:
    return request.app.state.container.authoring


@router.get("/agents")
async def list_agents(request: Request, _: AuthContext = Depends(require("agent:read"))) -> dict[str, Any]:
    return {"agents": await _svc(request).list_agents()}


@router.get("/agent-templates", summary="预置 Agent 模板库")
async def list_agent_templates(request: Request, _: AuthContext = Depends(require("agent:read"))) -> dict[str, Any]:
    return {"templates": await _svc(request).list_agent_templates()}


@router.post("/agents", status_code=201)
async def create_agent(
    body: CreateAgentRequest, request: Request, auth: AuthContext = Depends(require("agent:write"))
) -> dict[str, Any]:
    return await _svc(request).create_agent(
        name=body.name,
        description=body.description,
        spec=body.spec,
        tags=body.tags,
        created_by=auth.user_id,
    )


@router.get("/agents/{agent_id}")
async def get_agent(agent_id: str, request: Request, _: AuthContext = Depends(require("agent:read"))) -> dict[str, Any]:
    return await _svc(request).get_agent(agent_id)


@router.delete("/agents/{agent_id}")
async def delete_agent(agent_id: str, request: Request, _: AuthContext = Depends(require("agent:delete"))) -> dict[str, Any]:
    return await _svc(request).delete_agent(agent_id)


@router.get("/agents/{agent_id}/spec")
async def get_spec(
    agent_id: str,
    request: Request,
    version: str = Query(default="draft"),
    _: AuthContext = Depends(require("agent:read")),
) -> dict[str, Any]:
    return await _svc(request).get_spec(agent_id, version)


@router.put("/agents/{agent_id}/spec")
async def save_spec(
    agent_id: str,
    body: SaveSpecRequest,
    request: Request,
    auth: AuthContext = Depends(require("agent:write")),
    if_match: str | None = Header(default=None, alias="If-Match"),
) -> dict[str, Any]:
    return await _svc(request).save_draft(
        agent_id,
        body.spec,
        base_spec_hash=body.base_spec_hash,
        if_match=if_match,
        updated_by=auth.user_id,
    )


@router.post("/agents/{agent_id}/spec/validate")
async def validate_spec(agent_id: str, request: Request, _: AuthContext = Depends(require("agent:read"))) -> dict[str, Any]:
    return await _svc(request).validate_agent(agent_id)


@router.post("/agents/{agent_id}/audit")
async def audit_agent(agent_id: str, request: Request, _: AuthContext = Depends(require("agent:read"))) -> dict[str, Any]:
    return await _svc(request).audit_agent(agent_id)


@router.post("/agents/{agent_id}/publish")
async def publish_agent(
    agent_id: str, body: PublishRequest, request: Request, auth: AuthContext = Depends(require("agent:publish"))
) -> dict[str, Any]:
    return await _svc(request).publish_agent(agent_id, version=body.version, published_by=auth.user_id)


@router.get("/agents/{agent_id}/versions")
async def list_versions(agent_id: str, request: Request, _: AuthContext = Depends(require("agent:read"))) -> dict[str, Any]:
    return await _svc(request).list_versions(agent_id)


@router.post("/agents/{agent_id}/rollback")
async def rollback_agent(
    agent_id: str, body: RollbackRequest, request: Request, auth: AuthContext = Depends(require("agent:publish"))
) -> dict[str, Any]:
    return await _svc(request).rollback(agent_id, body.version, published_by=auth.user_id)


@router.delete("/agents/{agent_id}/versions/{version}")
async def delete_version(
    agent_id: str, version: str, request: Request, _: AuthContext = Depends(require("agent:delete"))
) -> dict[str, Any]:
    return await _svc(request).delete_version(agent_id, version)


@router.get("/agents/{agent_id}/diff")
async def diff_agent(
    agent_id: str,
    request: Request,
    from_version: str = Query(default="published", alias="from"),
    to_version: str = Query(default="draft", alias="to"),
    _: AuthContext = Depends(require("agent:read")),
) -> dict[str, Any]:
    return await _svc(request).diff(agent_id, from_version=from_version, to_version=to_version)


@router.post("/agents/{agent_id}/spec/resolve-tools", summary="解析草稿中的平台工具引用")
async def resolve_tool_refs(
    agent_id: str, request: Request, _: AuthContext = Depends(require("agent:read"))
) -> dict[str, Any]:
    return await _svc(request).resolve_agent_tools(agent_id)


@router.get("/agents/{agent_id}/layout/{graph_id}")
async def get_layout(
    agent_id: str, graph_id: str, request: Request, _: AuthContext = Depends(require("agent:read"))
) -> dict[str, Any]:
    return await _svc(request).get_layout(agent_id, graph_id)


@router.put("/agents/{agent_id}/layout/{graph_id}")
async def save_layout(
    agent_id: str, graph_id: str, body: LayoutRequest, request: Request, _: AuthContext = Depends(require("agent:write"))
) -> dict[str, Any]:
    return await _svc(request).save_layout(agent_id, graph_id, body.layout)
