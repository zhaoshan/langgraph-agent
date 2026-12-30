"""SSE 帧格式化/解析（统一信封 {seq, ts, run_id, thread_id, type, data}）。"""

from __future__ import annotations

import json
from typing import Any


def format_sse(envelope: dict[str, Any]) -> str:
    seq = envelope.get("seq", 0)
    etype = envelope.get("type", "message")
    payload = json.dumps(envelope, ensure_ascii=False, separators=(",", ":"), default=str)
    return f"id: {seq}\nevent: {etype}\ndata: {payload}\n\n"


def parse_sse_data(line: str) -> dict[str, Any] | None:
    """从一行 `data: {...}` 解析 JSON；非 data 行返回 None。"""
    if not line.startswith("data: "):
        return None
    try:
        obj = json.loads(line[6:])
        return obj if isinstance(obj, dict) else None
    except Exception:  # noqa: BLE001 - 非法帧忽略
        return None
