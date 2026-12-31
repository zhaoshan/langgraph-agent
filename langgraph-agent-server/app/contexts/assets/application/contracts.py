"""Assets 对外契约：供其它 context / runtime 解析平台工具版本快照。"""

from __future__ import annotations

from typing import Any


class ToolCatalogFacade:
    def __init__(self, service: Any) -> None:
        self._service = service

    async def resolve_tool(self, tool_id: str, version: int | None = None) -> dict[str, Any] | None:
        return await self._service.resolve_tool(tool_id, version)

    async def get_tool(self, tool_id: str) -> dict[str, Any] | None:
        try:
            return await self._service.get_tool(tool_id)
        except Exception:  # noqa: BLE001 - 不存在返回 None
            return None
