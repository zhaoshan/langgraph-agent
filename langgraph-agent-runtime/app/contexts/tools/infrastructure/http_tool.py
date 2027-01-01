"""Tools infrastructure：HTTP 工具执行器（httpx trust_env=False + timeout + 有界重试 + 截断）。"""

from __future__ import annotations

import asyncio
import json
import re
import time
from typing import Any
from urllib.parse import quote

import httpx

from app.contexts.tools.application.ports import SecretResolverPort
from app.contexts.tools.domain.models import (
    DEFAULT_MAX_RESULT_CHARS,
    DEFAULT_TIMEOUT_SECONDS,
    RetryPolicy,
    ToolResult,
    timeout_for_tool,
)
from app.shared.logging import log_warning

_PATH_PARAM_RE = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")
_SECRET_PLACEHOLDER_RE = re.compile(r"\{\{secret:([A-Za-z0-9_./:-]+)\}\}")
_ALLOWED_METHODS = frozenset({"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"})


class SecretResolutionError(Exception):
    pass


class HttpToolBackend:
    def __init__(
        self,
        secret_resolver: SecretResolverPort,
        *,
        default_timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        max_response_chars: int = DEFAULT_MAX_RESULT_CHARS,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._secrets = secret_resolver
        self._default_timeout = default_timeout_seconds
        self._max_response_chars = max_response_chars
        self._transport = transport

    async def execute(self, tool: Any, args: dict[str, Any]) -> ToolResult:
        config = getattr(tool, "config", None) or {}
        timeout = timeout_for_tool(tool, self._default_timeout)
        policy = RetryPolicy.from_tool(tool)
        return await self.request(
            config=config if isinstance(config, dict) else {},
            args=args,
            timeout=timeout,
            policy=policy,
            tool_id=str(getattr(tool, "id", "") or ""),
        )

    def _resolve_secret(self, ref: str) -> str:
        value = self._secrets.resolve(ref)
        if not value:
            raise SecretResolutionError(f"密钥引用未解析: {ref}")
        return value

    def _render_headers(self, raw_headers: Any, config: dict[str, Any]) -> dict[str, str]:
        headers: dict[str, str] = {}
        if isinstance(raw_headers, dict):
            for key, value in raw_headers.items():
                text = str(value)

                def _replace(match: re.Match[str]) -> str:
                    ref = match.group(1)
                    resolved = self._secrets.resolve(ref if ref.startswith(("env:", "secret://")) else f"secret://{ref}")
                    if not resolved:
                        raise SecretResolutionError(f"密钥引用未解析: {match.group(0)}")
                    return resolved

                headers[str(key)] = _SECRET_PLACEHOLDER_RE.sub(_replace, text)
        secret_ref = config.get("secret_ref")
        if isinstance(secret_ref, str) and secret_ref.strip() and "authorization" not in {k.lower() for k in headers}:
            headers["Authorization"] = f"Bearer {self._resolve_secret(secret_ref.strip())}"
        return headers

    @staticmethod
    def _build_url(template: str, args: dict[str, Any]) -> tuple[str, set[str]]:
        consumed: set[str] = set()

        def _replace(match: re.Match[str]) -> str:
            name = match.group(1)
            if name not in args:
                raise ValueError(f"URL 占位符缺少参数: {name}")
            consumed.add(name)
            return quote(str(args[name]), safe="")

        return _PATH_PARAM_RE.sub(_replace, template), consumed

    @staticmethod
    def _parse_body(raw_text: str, content_type: str) -> Any:
        if "json" in content_type.lower():
            try:
                return json.loads(raw_text) if raw_text.strip() else None
            except json.JSONDecodeError:
                return raw_text
        return raw_text

    async def request(
        self,
        *,
        config: dict[str, Any],
        args: dict[str, Any],
        timeout: float,
        policy: RetryPolicy,
        tool_id: str,
    ) -> ToolResult:
        started = time.monotonic()
        method = str(config.get("method") or "GET").upper()
        if method not in _ALLOWED_METHODS:
            return ToolResult(ok=False, error=f"HTTP method 非法: {method}", error_code="TOOL_CONFIG_INVALID", attempts=1)
        url_template = str(config.get("url") or "").strip()
        if not url_template:
            return ToolResult(ok=False, error="http 工具缺少 url", error_code="TOOL_CONFIG_INVALID", attempts=1)
        try:
            url, consumed = self._build_url(url_template, args)
            headers = self._render_headers(config.get("headers"), config)
        except SecretResolutionError as exc:
            return ToolResult(ok=False, error=str(exc), error_code="TOOL_SECRET_MISSING", attempts=1)
        except ValueError as exc:
            return ToolResult(ok=False, error=str(exc), error_code="TOOL_ARGUMENT_INVALID", attempts=1)

        idem = args.get("idempotency_key") or config.get("idempotency_key")
        if idem and method not in {"GET", "HEAD"}:
            header_name = str(config.get("idempotency_header") or "Idempotency-Key")
            headers[header_name] = str(idem)
        remaining = {k: v for k, v in args.items() if k not in consumed and k != "idempotency_key"}
        params: dict[str, Any] | None = None
        json_body: Any = None
        if method in {"GET", "HEAD", "DELETE"}:
            raw_fixed_params = config.get("params")
            fixed_params: dict[str, Any] = raw_fixed_params if isinstance(raw_fixed_params, dict) else {}
            params = {**fixed_params, **remaining} or None
        else:
            json_body = remaining if remaining else None

        try:
            max_chars = int(config.get("max_response_chars") or self._max_response_chars)
        except (TypeError, ValueError):
            max_chars = self._max_response_chars
        max_chars = max(64, min(max_chars, 200000))

        max_attempts = policy.max_retries + 1
        last_error = "工具执行失败"
        last_code = "TOOL_EXECUTION_ERROR"
        last_data: Any = None
        for attempt in range(1, max_attempts + 1):
            try:
                async with httpx.AsyncClient(
                    timeout=timeout,
                    trust_env=False,
                    follow_redirects=False,
                    transport=self._transport,
                ) as client:
                    resp = await client.request(method, url, headers=headers, params=params, json=json_body)
                raw_text = resp.text or ""
                truncated = len(raw_text) > max_chars
                if truncated:
                    body: Any = raw_text[:max_chars]
                else:
                    body = self._parse_body(raw_text, resp.headers.get("content-type", ""))
                data = {"status_code": resp.status_code, "body": body}
                if 200 <= resp.status_code < 300:
                    return ToolResult(
                        ok=True,
                        data=data,
                        truncated=truncated,
                        attempts=attempt,
                        duration_ms=round((time.monotonic() - started) * 1000, 2),
                    )
                last_data = data
                last_code = "TOOL_HTTP_ERROR"
                last_error = f"HTTP {resp.status_code}: {str(body)[:200]}"
                if resp.status_code < 500:
                    return ToolResult(
                        ok=False,
                        data=last_data,
                        error=last_error,
                        error_code=last_code,
                        truncated=truncated,
                        attempts=attempt,
                        duration_ms=round((time.monotonic() - started) * 1000, 2),
                    )
            except httpx.TimeoutException:
                last_code = "TOOL_TIMEOUT"
                last_error = f"工具调用超时（{timeout}s）"
            except httpx.RequestError as exc:
                last_code = "TOOL_NETWORK_ERROR"
                last_error = f"网络错误: {type(exc).__name__}"
            if attempt < max_attempts:
                delay = policy.delay_seconds(attempt)
                if delay > 0:
                    await asyncio.sleep(delay)
        log_warning("tool:http", "http tool failed", tool=tool_id, error_code=last_code, attempts=max_attempts)
        return ToolResult(
            ok=False,
            data=last_data,
            error=last_error,
            error_code=last_code,
            attempts=max_attempts,
            duration_ms=round((time.monotonic() - started) * 1000, 2),
        )
