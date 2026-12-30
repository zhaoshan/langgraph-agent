"""节点编译公共工具。"""

from __future__ import annotations

from typing import Any

from app.contexts.compilation.domain.spec import NodeDef

_RETRY_KEYS = {"max_attempts", "initial_interval", "backoff_factor", "max_interval", "jitter"}


def node_options(node: NodeDef) -> dict[str, Any]:
    opts: dict[str, Any] = {}
    if node.retry_policy:
        try:
            from langgraph.types import RetryPolicy

            kwargs = {k: v for k, v in node.retry_policy.items() if k in _RETRY_KEYS}
            opts["retry_policy"] = RetryPolicy(**kwargs)
        except Exception:  # noqa: BLE001 - 非法重试配置忽略（lint 可扩展）
            pass
    if node.timeout is not None:
        opts["timeout"] = node.timeout
    if node.cache_policy:
        try:
            from langgraph.types import CachePolicy

            ttl = node.cache_policy.get("ttl")
            opts["cache_policy"] = CachePolicy(ttl=ttl)
        except Exception:  # noqa: BLE001 - 缓存策略不可用时忽略
            pass
    return opts


def dynamic_pydantic_model(name: str, schema: dict[str, Any] | None) -> Any:
    """JSON Schema（object/properties）→ Pydantic 模型（用于 interrupt response_schema）。"""
    from pydantic import Field, create_model

    if not schema:
        return None
    types: dict[str, Any] = {
        "string": str,
        "boolean": bool,
        "number": float,
        "integer": int,
        "object": dict,
        "array": list,
    }
    required = set(schema.get("required") or [])
    fields: dict[str, Any] = {}
    for prop, pdef in (schema.get("properties") or {}).items():
        typ = types.get(str((pdef or {}).get("type", "string")), Any)
        desc = str((pdef or {}).get("description", ""))
        if prop in required:
            fields[prop] = (typ, Field(..., description=desc))
        else:
            fields[prop] = (typ | None, Field(None, description=desc))
    return create_model(f"{name}_Response", **fields)
