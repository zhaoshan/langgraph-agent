"""SSE 帧格式化（application 层纯函数）。"""

from __future__ import annotations

import json

from app.contexts.execution.domain.events import RunEvent


def format_sse(event: RunEvent) -> str:
    payload = json.dumps(event.envelope(), ensure_ascii=False, separators=(",", ":"), default=str)
    return f"id: {event.seq}\nevent: {event.type}\ndata: {payload}\n\n"
