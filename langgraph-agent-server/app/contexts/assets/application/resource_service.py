"""Assets 应用服务：MCP 服务器与技能注册表。"""

from __future__ import annotations

from typing import Any

from app.contexts.assets.domain.resources import (
    McpServerDefinition,
    ResourceAlreadyExistsError,
    ResourceNotFoundError,
    SkillDefinition,
)
from app.shared.ids import new_id


class ResourceRegistryService:
    def __init__(self, *, repo: Any) -> None:
        self._repo = repo

    # ---- MCP servers
    async def list_mcp_servers(self, *, include_disabled: bool = False) -> list[dict[str, Any]]:
        return await self._repo.list_mcp_servers(include_disabled=include_disabled)

    async def get_mcp_server(self, server_id: str) -> dict[str, Any]:
        item = await self._repo.get_mcp_server(server_id)
        if item is None:
            raise ResourceNotFoundError(f"MCP 服务器不存在: {server_id}")
        return item

    async def create_mcp_server(
        self, *, server_id: str = "", name: str = "", description: str = "", transport: str = "http",
        url: str = "", command: str = "", args: list[str] | None = None, auth_ref: str = "",
        tools_allowlist: list[str] | None = None, enabled: bool = True, created_by: str = "",
    ) -> dict[str, Any]:
        cand = McpServerDefinition(
            server_id=server_id.strip() or new_id("mcp"),
            name=name, description=description, transport=transport, url=url, command=command,
            args=args or [], auth_ref=auth_ref, tools_allowlist=tools_allowlist or [], enabled=enabled,
        ).normalized()
        if await self._repo.get_mcp_server(cand.server_id) is not None:
            raise ResourceAlreadyExistsError(f"MCP 服务器已存在: {cand.server_id}")
        created = await self._repo.create_mcp_server(
            server_id=cand.server_id, name=cand.name, description=cand.description, transport=cand.transport,
            url=cand.url, command=cand.command, args=cand.args, auth_ref=cand.auth_ref,
            tools_allowlist=cand.tools_allowlist, enabled=cand.enabled, created_by=created_by,
        )
        if created is None:
            raise ResourceAlreadyExistsError(f"MCP 服务器已存在: {cand.server_id}")
        return created

    async def update_mcp_server(
        self, server_id: str, *, name: str | None = None, description: str | None = None,
        transport: str | None = None, url: str | None = None, command: str | None = None,
        args: list[str] | None = None, auth_ref: str | None = None, tools_allowlist: list[str] | None = None,
        enabled: bool | None = None,
    ) -> dict[str, Any]:
        existing = await self.get_mcp_server(server_id)
        cand = McpServerDefinition(
            server_id=server_id,
            name=name if name is not None else str(existing.get("name") or ""),
            description=description if description is not None else str(existing.get("description") or ""),
            transport=transport if transport is not None else str(existing.get("transport") or "http"),
            url=url if url is not None else str(existing.get("url") or ""),
            command=command if command is not None else str(existing.get("command") or ""),
            args=args if args is not None else list(existing.get("args") or []),
            auth_ref=auth_ref if auth_ref is not None else str(existing.get("auth_ref") or ""),
            tools_allowlist=tools_allowlist if tools_allowlist is not None else list(existing.get("tools_allowlist") or []),
            enabled=enabled if enabled is not None else bool(existing.get("enabled", True)),
        ).normalized()
        return await self._repo.update_mcp_server(
            server_id, name=cand.name, description=cand.description, transport=cand.transport, url=cand.url,
            command=cand.command, args=cand.args, auth_ref=cand.auth_ref, tools_allowlist=cand.tools_allowlist,
            enabled=cand.enabled,
        )

    async def delete_mcp_server(self, server_id: str) -> bool:
        await self.get_mcp_server(server_id)
        return await self._repo.delete_mcp_server(server_id)

    # ---- skills
    async def list_skills(self, *, include_disabled: bool = False) -> list[dict[str, Any]]:
        return await self._repo.list_skills(include_disabled=include_disabled)

    async def get_skill(self, skill_id: str) -> dict[str, Any]:
        item = await self._repo.get_skill(skill_id)
        if item is None:
            raise ResourceNotFoundError(f"技能不存在: {skill_id}")
        return item

    async def create_skill(
        self, *, skill_id: str = "", name: str = "", description: str = "", mode: str = "llm",
        prompt: str = "", script: str = "", input_schema: dict[str, Any] | None = None,
        output_contract: dict[str, Any] | None = None, enabled: bool = True, created_by: str = "",
    ) -> dict[str, Any]:
        cand = SkillDefinition(
            skill_id=skill_id.strip() or new_id("skl"), name=name, description=description, mode=mode,
            prompt=prompt, script=script, input_schema=input_schema or {}, output_contract=output_contract or {},
            enabled=enabled,
        ).normalized()
        if await self._repo.get_skill(cand.skill_id) is not None:
            raise ResourceAlreadyExistsError(f"技能已存在: {cand.skill_id}")
        created = await self._repo.create_skill(
            skill_id=cand.skill_id, name=cand.name, description=cand.description, mode=cand.mode,
            prompt=cand.prompt, script=cand.script, input_schema=cand.input_schema,
            output_contract=cand.output_contract, enabled=cand.enabled, created_by=created_by,
        )
        if created is None:
            raise ResourceAlreadyExistsError(f"技能已存在: {cand.skill_id}")
        return created

    async def update_skill(
        self, skill_id: str, *, name: str | None = None, description: str | None = None,
        mode: str | None = None, prompt: str | None = None, script: str | None = None,
        input_schema: dict[str, Any] | None = None, output_contract: dict[str, Any] | None = None,
        enabled: bool | None = None,
    ) -> dict[str, Any]:
        existing = await self.get_skill(skill_id)
        cand = SkillDefinition(
            skill_id=skill_id,
            name=name if name is not None else str(existing.get("name") or ""),
            description=description if description is not None else str(existing.get("description") or ""),
            mode=mode if mode is not None else str(existing.get("mode") or "llm"),
            prompt=prompt if prompt is not None else str(existing.get("prompt") or ""),
            script=script if script is not None else str(existing.get("script") or ""),
            input_schema=input_schema if input_schema is not None else dict(existing.get("input_schema") or {}),
            output_contract=output_contract if output_contract is not None else dict(existing.get("output_contract") or {}),
            enabled=enabled if enabled is not None else bool(existing.get("enabled", True)),
        ).normalized()
        return await self._repo.update_skill(
            skill_id, name=cand.name, description=cand.description, mode=cand.mode, prompt=cand.prompt,
            script=cand.script, input_schema=cand.input_schema, output_contract=cand.output_contract,
            enabled=cand.enabled,
        )

    async def delete_skill(self, skill_id: str) -> bool:
        await self.get_skill(skill_id)
        return await self._repo.delete_skill(skill_id)
