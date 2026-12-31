"""Tools infrastructure：runtime 内置工具实现。"""

from __future__ import annotations

import json
import re
from typing import Any

from app.contexts.tools.application.ports import SecretResolverPort
from app.contexts.tools.domain.embedding import tokenize
from app.contexts.tools.domain.models import RetryPolicy, ToolResult
from app.contexts.tools.infrastructure.http_tool import HttpToolBackend
from app.shared.clock import utc_now_iso


class BuiltinToolBackend:
    def __init__(
        self,
        *,
        http_backend: HttpToolBackend,
        secret_resolver: SecretResolverPort | None = None,
        store: Any = None,
    ) -> None:
        self._http = http_backend
        self._secrets = secret_resolver
        self._store = store

    @staticmethod
    def _namespace(raw: Any) -> tuple[str, ...]:
        if isinstance(raw, list):
            return tuple(str(p) for p in raw if str(p))
        if isinstance(raw, str):
            return tuple(p for p in re.split(r"[:/|]", raw) if p)
        return ()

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
        if builtin in {"store_memory", "memory_search"}:
            return await self._memory_tool(builtin, args)
        return ToolResult(
            ok=False,
            error=f"内置工具未实现（阶段 3B/3C 接入）: {builtin or getattr(tool, 'id', '')}",
            error_code="TOOL_NOT_IMPLEMENTED",
        )


    async def _memory_tool(self, builtin: str, args: dict[str, Any]) -> ToolResult:
        ns = self._namespace(args.get("namespace"))
        if not ns:
            return ToolResult(ok=False, error="namespace 不能为空", error_code="TOOL_ARGUMENT_INVALID")
        if self._store is None:
            return ToolResult(ok=False, error="memory store 未装配", error_code="TOOL_NOT_IMPLEMENTED")
        if builtin == "store_memory":
            key = str(args.get("key") or "").strip()
            if not key:
                return ToolResult(ok=False, error="store_memory 缺少 key", error_code="TOOL_ARGUMENT_INVALID")
            value = args.get("value")
            payload = value if isinstance(value, dict) else {"value": value}
            try:
                await self._store.aput(ns, key, payload)
            except Exception as exc:  # noqa: BLE001 - Store 错误结构化返回
                return ToolResult(ok=False, error=f"memory store 写入失败: {type(exc).__name__}", error_code="TOOL_EXECUTION_ERROR")
            return ToolResult(ok=True, data={"namespace": list(ns), "key": key, "stored": True})

        query = str(args.get("query") or "").strip()
        try:
            limit = max(1, min(int(args.get("limit") or 5), 50))
        except (TypeError, ValueError):
            limit = 5
        try:
            try:
                items = await self._store.asearch(ns, query=query, limit=limit)
            except Exception:  # noqa: BLE001 - 未建向量索引时退化为枚举 + 本地关键词排序
                items = await self._store.asearch(ns, limit=max(limit * 4, 20))
        except Exception as exc:  # noqa: BLE001 - Store 错误结构化返回
            return ToolResult(ok=False, error=f"memory store 检索失败: {type(exc).__name__}", error_code="TOOL_EXECUTION_ERROR")
        q_tokens = set(tokenize(query))
        results: list[dict[str, Any]] = []
        for item in items:
            value = getattr(item, "value", None)
            text = json.dumps(value, ensure_ascii=False, default=str) if not isinstance(value, str) else value
            c_tokens = set(tokenize(text))
            score = len(q_tokens & c_tokens) / max(1, len(q_tokens)) if q_tokens else float(getattr(item, "score", 0.0) or 0.0)
            results.append(
                {
                    "namespace": list(getattr(item, "namespace", ns)),
                    "key": getattr(item, "key", ""),
                    "value": value,
                    "score": round(float(score), 4),
                }
            )
        results.sort(key=lambda x: float(x["score"]), reverse=True)
        return ToolResult(ok=True, data={"items": results[:limit]})
