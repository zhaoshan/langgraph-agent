"""统一结构化日志：`时间戳 [level] [business] [trace_id] 内容`。

- business: 小写 kebab-case（如 compiler / registry / run-worker / api-runs）
- trace_id: 有则带（run_id/trace_id），否则省略
- 禁止打印密钥/PII/完整 prompt/工具原文
"""

from __future__ import annotations

import logging
import sys

_CONFIGURED = False


def setup_logging(level: str = "INFO") -> None:
    global _CONFIGURED
    if _CONFIGURED:
        return
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(message)s"))
    root = logging.getLogger("langgraph_agent")
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    root.addHandler(handler)
    root.propagate = False
    _CONFIGURED = True


def _log(level: int, business: str, message: str, trace_id: str | None = None, **fields: object) -> None:
    logger = logging.getLogger("langgraph_agent")
    from app.shared.clock import utc_now

    ts = utc_now().strftime("%Y-%m-%d %H:%M:%S")
    tid = f"[{trace_id}] " if trace_id else ""
    extra = ""
    if fields:
        safe = {k: (str(v)[:300] if not isinstance(v, (int, float, bool)) else v) for k, v in fields.items()}
        extra = " " + " ".join(f"{k}={v}" for k, v in safe.items())
    logger.log(level, f"{ts} [{(logging.getLevelName(level)).lower():8}] [{business}] {tid}{message}{extra}")


def log_info(business: str, message: str, *, trace_id: str | None = None, **fields: object) -> None:
    _log(logging.INFO, business, message, trace_id, **fields)


def log_warning(business: str, message: str, *, trace_id: str | None = None, **fields: object) -> None:
    _log(logging.WARNING, business, message, trace_id, **fields)


def log_error(business: str, message: str, *, trace_id: str | None = None, **fields: object) -> None:
    _log(logging.ERROR, business, message, trace_id, **fields)
