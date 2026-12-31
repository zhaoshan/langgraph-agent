"""Authoring 对外契约（其它 context 只 import 本模块，不依赖 authoring domain/infra/presentation）。"""

from __future__ import annotations

from typing import Any

from app.contexts.authoring.application.service import AuthoringService


class AuthoringCatalogFacade:
    """供 execution/quality context 读取 Agent 元数据/已发布指针/草稿 spec 的只读门面。"""

    def __init__(self, service: AuthoringService) -> None:
        self._service = service

    async def get_agent(self, agent_id: str) -> dict[str, Any] | None:
        try:
            return await self._service.get_agent(agent_id)
        except Exception:  # noqa: BLE001 - 不存在返回 None
            return None

    async def get_published_pointer(self, agent_id: str) -> dict[str, Any] | None:
        return (await self._service.get_agent_specs_for_catalog(agent_id)).get("pointer")

    async def get_spec(self, agent_id: str, version: str) -> dict[str, Any] | None:
        spec = await self._service.get_spec_raw(agent_id, version)
        return await self._service.resolve_spec_for_execution(spec) if spec is not None else None

    async def get_draft(self, agent_id: str) -> dict[str, Any] | None:
        rec = (await self._service.get_agent_specs_for_catalog(agent_id)).get("draft")
        if rec is None:
            return None
        return await self._service.resolve_spec_for_execution(rec.spec)
