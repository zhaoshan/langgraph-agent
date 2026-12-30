"""消息工具（纯函数，shared kernel）：消息角色/文本提取/最后用户消息。"""

from __future__ import annotations

from typing import Any


def text_of(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and item.get("type") == "text":
                parts.append(str(item.get("text", "")))
        return "".join(parts)
    return "" if content is None else str(content)


def message_role(msg: Any) -> str:
    role = getattr(msg, "type", None) or (msg.get("role") if isinstance(msg, dict) else None) or ""
    mapping = {"human": "user", "ai": "assistant", "system": "system", "tool": "tool"}
    return mapping.get(str(role), str(role))


def last_user_text(state: dict[str, Any]) -> str:
    for msg in reversed(state.get("messages", []) or []):
        if message_role(msg) == "user":
            content = msg.get("content") if isinstance(msg, dict) else getattr(msg, "content", None)
            return text_of(content)
    return ""
