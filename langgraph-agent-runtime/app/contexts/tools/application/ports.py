"""Tools 应用层端口。"""

from __future__ import annotations

from typing import Any, Protocol

from app.contexts.tools.domain.models import ToolResult


class ToolBackendPort(Protocol):
    async def execute(self, tool: Any, args: dict[str, Any]) -> ToolResult: ...


class SecretResolverPort(Protocol):
    def resolve(self, secret_ref: str) -> str | None: ...
