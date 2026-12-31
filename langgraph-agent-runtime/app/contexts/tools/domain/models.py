"""Tools 领域：统一 ToolResult / 重试策略 / 参数校验 / 截断。"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

DEFAULT_TIMEOUT_SECONDS = 10.0
DEFAULT_MAX_RETRIES = 1
DEFAULT_BACKOFF_MS = 200
DEFAULT_MAX_RESULT_CHARS = 8000


@dataclass
class ToolResult:
    ok: bool
    data: Any = None
    error: str | None = None
    error_code: str | None = None
    truncated: bool = False
    attempts: int = 1
    duration_ms: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "data": self.data,
            "error": self.error,
            "error_code": self.error_code,
            "truncated": self.truncated,
            "attempts": self.attempts,
            "duration_ms": self.duration_ms,
        }


@dataclass(frozen=True)
class RetryPolicy:
    max_retries: int = DEFAULT_MAX_RETRIES
    backoff_ms: int = DEFAULT_BACKOFF_MS

    @classmethod
    def from_tool(cls, tool: Any) -> RetryPolicy:
        raw = getattr(tool, "retry", None)
        if not isinstance(raw, dict):
            return cls()
        max_retries = raw.get("max_retries", DEFAULT_MAX_RETRIES)
        backoff_ms = raw.get("backoff_ms", DEFAULT_BACKOFF_MS)
        try:
            max_retries_i = max(0, min(int(max_retries), 5))
        except (TypeError, ValueError):
            max_retries_i = DEFAULT_MAX_RETRIES
        try:
            backoff_i = max(0, min(int(backoff_ms), 10000))
        except (TypeError, ValueError):
            backoff_i = DEFAULT_BACKOFF_MS
        return cls(max_retries=max_retries_i, backoff_ms=backoff_i)

    def delay_seconds(self, attempt: int) -> float:
        if self.backoff_ms <= 0:
            return 0.0
        return min(self.backoff_ms * (2 ** max(0, attempt - 1)), 2000) / 1000.0


def timeout_for_tool(tool: Any, default: float = DEFAULT_TIMEOUT_SECONDS) -> float:
    raw = getattr(tool, "timeout_seconds", None)
    if raw is None:
        config = getattr(tool, "config", {}) or {}
        raw = config.get("timeout_seconds") if isinstance(config, dict) else None
    try:
        value = float(raw) if raw is not None else default
    except (TypeError, ValueError):
        value = default
    if not (0 < value <= 300):
        return default
    return value


_PY_TYPES: dict[str, tuple[type, ...]] = {
    "string": (str,),
    "integer": (int,),
    "number": (int, float),
    "boolean": (bool,),
    "array": (list,),
    "object": (dict,),
}


def validate_arguments(input_schema: dict[str, Any] | None, args: dict[str, Any]) -> str | None:
    """返回错误文本；None 表示通过。"""
    if not isinstance(args, dict):
        return "工具参数必须为对象"
    schema = input_schema if isinstance(input_schema, dict) else {}
    if not schema:
        return None
    required = schema.get("required") or []
    if isinstance(required, list):
        for name in required:
            if isinstance(name, str) and name not in args:
                return f"缺少必填参数: {name}"
    props = schema.get("properties") or {}
    if isinstance(props, dict):
        for name, arg_value in args.items():
            prop = props.get(name)
            if not isinstance(prop, dict):
                continue
            expected = prop.get("type")
            if not isinstance(expected, str):
                continue
            types = _PY_TYPES.get(expected)
            if types is None:
                continue
            if expected in ("integer", "number") and isinstance(arg_value, bool):
                return f"参数 {name} 类型应为 {expected}"
            if not isinstance(arg_value, types):
                return f"参数 {name} 类型应为 {expected}"
    return None


def truncate_preview(value: Any, max_chars: int = DEFAULT_MAX_RESULT_CHARS) -> tuple[Any, bool]:
    """把超大结果截断为预览字符串，返回 (value, truncated)。"""
    if max_chars <= 0:
        return value, False
    try:
        serialized = json.dumps(value, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        serialized = str(value)
    if len(serialized) <= max_chars:
        return value, False
    return serialized[:max_chars], True
