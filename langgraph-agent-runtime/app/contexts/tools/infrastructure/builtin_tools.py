"""Tools infrastructure：runtime 内置工具实现。"""

from __future__ import annotations

from typing import Any

from app.contexts.tools.application.ports import SecretResolverPort
from app.contexts.tools.domain.models import RetryPolicy, ToolResult
from app.contexts.tools.infrastructure.http_tool import HttpToolBackend
from app.shared.clock import utc_now_iso


class BuiltinToolBackend:
    def __init__(
        self,
        *,
        http_backend: HttpToolBackend,
        secret_resolver: SecretResolverPort | None = None,
    ) -> None:
        self._http = http_backend
        self._secrets = secret_resolver

    async def execute(self, tool: Any, args: dict[str, Any]) -> ToolResult:
        config = getattr(tool, "config", None) or {}
        if not isinstance(config, dict):
            config = {}
        builtin = str(config.get("builtin") or "").strip()
        if builtin == "echo":
            return ToolResult(ok=True, data={"echo": args})
        if builtin == "current_time":
            return ToolResult(ok=True, data={"iso": utc_now_iso(), "timezone": str(args.get("timezone") or "UTC")})
        if builtin == "handoff":
            return ToolResult(
                ok=True,
                data={"handoff": {"queue": str(args.get("queue") or "default"), "reason": str(args.get("reason") or "")}},
            )
        if builtin == "http_request":
            url = args.get("url")
            if not isinstance(url, str) or not url:
                return ToolResult(ok=False, error="http_request 缺少 url 参数", error_code="TOOL_ARGUMENT_INVALID")
            method = str(args.get("method") or "GET").upper()
            headers = args.get("headers") if isinstance(args.get("headers"), dict) else {}
            secret_ref = str(args.get("secret_ref") or "")
            extra = {k: v for k, v in args.items() if k not in {"url", "method", "headers", "secret_ref"}}
            request_config = {"url": url, "method": method, "headers": headers, "secret_ref": secret_ref}
            return await self._http.request(
                config=request_config,
                args=extra,
                timeout=float(getattr(tool, "timeout_seconds", None) or 10.0),
                policy=RetryPolicy.from_tool(tool),
                tool_id=str(getattr(tool, "id", "") or ""),
            )
        if builtin == "webfetch":
            url = args.get("url")
            if not isinstance(url, str) or not url:
                return ToolResult(ok=False, error="webfetch 缺少 url 参数", error_code="TOOL_ARGUMENT_INVALID")
            return await self._http.request(
                config={"url": url, "method": "GET", "max_response_chars": 8000},
                args={},
                timeout=float(getattr(tool, "timeout_seconds", None) or 15.0),
                policy=RetryPolicy.from_tool(tool),
                tool_id=str(getattr(tool, "id", "") or ""),
            )
        return ToolResult(
            ok=False,
            error=f"内置工具未实现（阶段 3B/3C 接入）: {builtin or getattr(tool, 'id', '')}",
            error_code="TOOL_NOT_IMPLEMENTED",
        )
