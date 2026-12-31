"""Tools 应用服务：按工具类型分发、参数校验、超时与结构化错误收敛。"""

from __future__ import annotations

import asyncio
import time
from typing import Any

from app.contexts.tools.application.ports import ToolBackendPort
from app.contexts.tools.domain.models import (
    DEFAULT_MAX_RESULT_CHARS,
    DEFAULT_TIMEOUT_SECONDS,
    RetryPolicy,
    ToolResult,
    timeout_for_tool,
    truncate_preview,
    validate_arguments,
)
from app.shared.logging import log_warning


class ToolExecutionService:
    """实现 compilation 的 ToolRunnerPort：`invoke(tool, args, state=...) -> dict`。"""

    def __init__(
        self,
        *,
        backends: dict[str, ToolBackendPort],
        default_timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        max_result_chars: int = DEFAULT_MAX_RESULT_CHARS,
    ) -> None:
        self._backends = dict(backends)
        self._default_timeout = default_timeout_seconds
        self._max_result_chars = max_result_chars

    async def invoke(self, tool: Any, args: dict[str, Any], *, state: dict[str, Any] | None = None) -> dict[str, Any]:
        started = time.monotonic()
        tool_id = str(getattr(tool, "id", "") or "")
        tool_type = str(getattr(tool, "type", "") or "").lower()
        arg_error = validate_arguments(getattr(tool, "input_schema", None), args)
        if arg_error:
            return ToolResult(ok=False, error=arg_error, error_code="TOOL_ARGUMENT_INVALID", attempts=1).to_dict()

        backend = self._backends.get(tool_type)
        if backend is None:
            return ToolResult(
                ok=False,
                error=f"工具类型未支持: {tool_type or '(empty)'}",
                error_code="TOOL_TYPE_UNSUPPORTED",
                attempts=1,
            ).to_dict()

        timeout = timeout_for_tool(tool, self._default_timeout)
        policy = RetryPolicy.from_tool(tool)
        outer_timeout = timeout * (policy.max_retries + 1) + 2.0
        try:
            result = await asyncio.wait_for(backend.execute(tool, args), timeout=outer_timeout)
        except TimeoutError:
            result = ToolResult(
                ok=False,
                error=f"工具执行超时（{timeout}s）",
                error_code="TOOL_TIMEOUT",
                attempts=1,
            )
        except Exception as exc:  # noqa: BLE001 - 工具异常统一收敛为结构化错误（不泄露堆栈）
            log_warning("tool:executor", "tool execution failed", tool=tool_id, error=type(exc).__name__)
            result = ToolResult(
                ok=False,
                error=f"工具执行失败: {type(exc).__name__}",
                error_code="TOOL_EXECUTION_ERROR",
                attempts=1,
            )
        if not isinstance(result, ToolResult):
            result = ToolResult(ok=True, data=result)
        if result.attempts < 1:
            result.attempts = 1
        if result.duration_ms <= 0:
            result.duration_ms = round((time.monotonic() - started) * 1000, 2)
        if not result.truncated:
            truncated_data, was_truncated = truncate_preview(result.data, self._max_result_chars)
            if was_truncated:
                result.data = truncated_data
                result.truncated = True
        return result.to_dict()
