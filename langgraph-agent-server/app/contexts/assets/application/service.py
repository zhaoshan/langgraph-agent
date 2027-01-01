"""Assets 应用服务：工具注册表（CRUD / 校验）。"""

from __future__ import annotations

from typing import Any

from app.contexts.assets.domain.models import (
    ToolAlreadyExistsError,
    ToolDefinition,
    ToolNotFoundError,
)
from app.shared.ids import new_id


class ToolRegistryService:
    def __init__(self, *, repo: Any) -> None:
        self._repo = repo

    async def list_tools(self, *, type: str | None = None, include_disabled: bool = False) -> list[dict[str, Any]]:
        return await self._repo.list_tools(type=type, include_disabled=include_disabled)

    async def get_tool(self, tool_id: str) -> dict[str, Any]:
        tool = await self._repo.get_tool(tool_id)
        if tool is None:
            raise ToolNotFoundError(f"工具不存在: {tool_id}")
        return tool

    async def create_tool(
        self,
        *,
        tool_id: str = "",
        name: str = "",
        description: str = "",
        type: str = "builtin",
        config: dict[str, Any] | None = None,
        input_schema: dict[str, Any] | None = None,
        timeout_seconds: float | None = None,
        retry: dict[str, Any] | None = None,
        consequential: bool = False,
        approval_required: bool = False,
        enabled: bool = True,
        created_by: str = "",
    ) -> dict[str, Any]:
        candidate = ToolDefinition(
            tool_id=tool_id.strip() or new_id("tool"),
            name=name,
            description=description,
            type=type,
            config=config or {},
            input_schema=input_schema or {},
            timeout_seconds=timeout_seconds,
            retry=retry,
            consequential=consequential,
            approval_required=approval_required,
            enabled=enabled,
        ).normalized()
        if await self._repo.get_tool(candidate.tool_id) is not None:
            raise ToolAlreadyExistsError(f"工具已存在: {candidate.tool_id}")
        created = await self._repo.create_tool(
            tool_id=candidate.tool_id,
            name=candidate.name,
            description=candidate.description,
            type=candidate.type,
            config=candidate.config,
            input_schema=candidate.input_schema,
            timeout_seconds=candidate.timeout_seconds,
            retry=candidate.retry,
            consequential=candidate.consequential,
            approval_required=candidate.approval_required,
            enabled=candidate.enabled,
            created_by=created_by,
        )
        if created is None:
            raise ToolAlreadyExistsError(f"工具已存在: {candidate.tool_id}")
        return created

    async def update_tool(
        self,
        tool_id: str,
        *,
        name: str | None = None,
        description: str | None = None,
        type: str | None = None,
        config: dict[str, Any] | None = None,
        input_schema: dict[str, Any] | None = None,
        timeout_seconds: float | None = None,
        retry: dict[str, Any] | None = None,
        consequential: bool | None = None,
        approval_required: bool | None = None,
        enabled: bool | None = None,
    ) -> dict[str, Any]:
        existing = await self._repo.get_tool(tool_id)
        if existing is None:
            raise ToolNotFoundError(f"工具不存在: {tool_id}")
        merged = ToolDefinition(
            tool_id=tool_id,
            name=name if name is not None else str(existing.get("name") or ""),
            description=description if description is not None else str(existing.get("description") or ""),
            type=type if type is not None else str(existing.get("type") or "builtin"),
            config=config if config is not None else dict(existing.get("config") or {}),
            input_schema=input_schema if input_schema is not None else dict(existing.get("input_schema") or {}),
            timeout_seconds=(
                timeout_seconds if timeout_seconds is not None else existing.get("timeout_seconds")
            ),
            retry=retry if retry is not None else existing.get("retry"),
            consequential=consequential if consequential is not None else bool(existing.get("consequential")),
            approval_required=approval_required if approval_required is not None else bool(existing.get("approval_required")),
            enabled=enabled if enabled is not None else bool(existing.get("enabled", True)),
        ).normalized()
        return await self._repo.update_tool(
            tool_id,
            name=merged.name,
            description=merged.description,
            type=merged.type,
            config=merged.config,
            input_schema=merged.input_schema,
            timeout_seconds=merged.timeout_seconds,
            retry=merged.retry,
            consequential=merged.consequential,
            approval_required=merged.approval_required,
            enabled=merged.enabled,
        )

    async def delete_tool(self, tool_id: str) -> bool:
        existing = await self._repo.get_tool(tool_id)
        if existing is None:
            raise ToolNotFoundError(f"工具不存在: {tool_id}")
        return await self._repo.delete_tool(tool_id)

    async def resolve_tool(self, tool_id: str, version: int | None = None) -> dict[str, Any] | None:
        return await self._repo.get_tool_version(tool_id, version)

    async def list_tool_versions(self, tool_id: str) -> list[dict[str, Any]]:
        await self.get_tool(tool_id)
        return await self._repo.list_tool_versions(tool_id)
