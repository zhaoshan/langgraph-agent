"""状态快照 / 消息 / interrupt 的 JSON 安全序列化。"""

from __future__ import annotations

from dataclasses import asdict, is_dataclass
from typing import Any

from app.shared.messages import message_role, text_of

_MAX_STR = 8000


def _truncate(text: str) -> str:
    return text if len(text) <= _MAX_STR else text[:_MAX_STR] + "…"


def _is_message(value: Any) -> bool:
    return hasattr(value, "content") and hasattr(value, "type") and not isinstance(value, (str, bytes, dict))


def serialize_value(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return _truncate(value)
    if _is_message(value):
        out: dict[str, Any] = {
            "role": message_role(value),
            "type": str(getattr(value, "type", "")),
            "content": _truncate(text_of(getattr(value, "content", ""))),
        }
        tool_calls = getattr(value, "tool_calls", None)
        if tool_calls:
            out["tool_calls"] = serialize_value(tool_calls)
        msg_id = getattr(value, "id", None)
        if msg_id:
            out["id"] = str(msg_id)
        return out
    if isinstance(value, dict):
        return {str(k): serialize_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [serialize_value(v) for v in value]
    if hasattr(value, "model_dump"):
        try:
            return serialize_value(value.model_dump())
        except Exception:  # noqa: BLE001
            pass
    if is_dataclass(value) and not isinstance(value, type):
        try:
            return serialize_value(asdict(value))
        except Exception:  # noqa: BLE001
            pass
    return _truncate(str(value))


def serialize_interrupt(interrupt_obj: Any) -> dict[str, Any]:
    return {
        "interrupt_id": getattr(interrupt_obj, "id", None),
        "value": serialize_value(getattr(interrupt_obj, "value", None)),
        "response_schema": serialize_value(getattr(interrupt_obj, "response_schema", None)),
    }


def snapshot_to_dict(snapshot: Any, *, thread_id: str) -> dict[str, Any]:
    config = getattr(snapshot, "config", {}) or {}
    configurable = config.get("configurable", {}) if isinstance(config, dict) else {}
    interrupts = getattr(snapshot, "interrupts", ()) or ()
    values = getattr(snapshot, "values", None) or {}
    if hasattr(values, "model_dump"):
        values = values.model_dump()
    return {
        "thread_id": thread_id,
        "checkpoint_id": str(configurable.get("checkpoint_id", "") or ""),
        "values": serialize_value(values),
        "next": list(getattr(snapshot, "next", ()) or ()),
        "interrupts": [serialize_interrupt(i) for i in interrupts],
        "metadata": serialize_value(getattr(snapshot, "metadata", {}) or {}),
    }
