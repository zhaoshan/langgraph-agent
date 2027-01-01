"""Tools infrastructure：MCP 工具执行器（streamable HTTP 客户端 + 可注入 session）。"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any

from app.contexts.tools.application.ports import SecretResolverPort
from app.contexts.tools.domain.models import ToolResult, timeout_for_tool

SessionFactory = Callable[[str, dict[str, str], float], Any]


@asynccontextmanager
async def _default_session(url: str, headers: dict[str, str], timeout: float) -> AsyncIterator[Any]:
    import httpx2
    from mcp.client.session import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    async with httpx2.AsyncClient(headers=headers, timeout=timeout) as http_client:
        async with streamable_http_client(url, http_client=http_client) as streams:
            read_stream, write_stream = streams[0], streams[1]
            async with ClientSession(read_stream, write_stream, read_timeout_seconds=timeout) as session:
                await session.initialize()
                yield session


class McpToolBackend:
    def __init__(
        self,
        secret_resolver: SecretResolverPort,
        *,
        session_factory: SessionFactory | None = None,
        default_timeout_seconds: float = 30.0,
    ) -> None:
        self._secrets = secret_resolver
        self._session_factory = session_factory
        self._default_timeout = default_timeout_seconds

    async def execute(self, tool: Any, args: dict[str, Any]) -> ToolResult:
        config = getattr(tool, "config", None) or {}
        if not isinstance(config, dict):
            return ToolResult(ok=False, error="mcp 工具 config 必须为对象", error_code="TOOL_CONFIG_INVALID")
        url = str(config.get("url") or "").strip()
        if not url:
            return ToolResult(ok=False, error="mcp 工具缺少 config.url", error_code="TOOL_CONFIG_INVALID")
        tool_name = str(config.get("tool_name") or getattr(tool, "id", "") or "").strip()
        if not tool_name:
            return ToolResult(ok=False, error="mcp 工具缺少 config.tool_name", error_code="TOOL_CONFIG_INVALID")
        headers: dict[str, str] = {}
        auth_ref = str(config.get("auth_ref") or "").strip()
        if auth_ref:
            token = self._secrets.resolve(auth_ref)
            if not token:
                return ToolResult(ok=False, error=f"密钥引用未解析: {auth_ref}", error_code="TOOL_SECRET_MISSING")
            headers["Authorization"] = f"Bearer {token}"
        timeout = timeout_for_tool(tool, self._default_timeout)
        factory = self._session_factory or _default_session
        try:
            async def _call() -> Any:
                async with factory(url, headers, timeout) as session:
                    return await session.call_tool(tool_name, arguments=args or {})

            result = await asyncio.wait_for(_call(), timeout=timeout)
        except TimeoutError:
            return ToolResult(ok=False, error=f"MCP 工具调用超时（{timeout}s）", error_code="TOOL_TIMEOUT")
        except Exception as exc:  # noqa: BLE001 - MCP 错误结构化返回（不泄露内部堆栈）
            return ToolResult(ok=False, error=f"MCP 工具调用失败: {type(exc).__name__}", error_code="TOOL_MCP_ERROR")

        blocks: list[Any] = []
        texts: list[str] = []
        for block in getattr(result, "content", None) or []:
            if hasattr(block, "model_dump"):
                dumped = block.model_dump()
            elif isinstance(block, dict):
                dumped = block
            else:
                dumped = {"text": str(block)}
            blocks.append(dumped)
            if isinstance(dumped, dict) and dumped.get("text") is not None:
                texts.append(str(dumped["text"]))
        is_error = bool(getattr(result, "isError", False) or getattr(result, "is_error", False))
        data = {"content": blocks, "text": "\n".join(texts)}
        if is_error:
            return ToolResult(ok=False, data=data, error=str(data["text"])[:300] or "MCP tool error", error_code="TOOL_MCP_ERROR")
        return ToolResult(ok=True, data=data)
