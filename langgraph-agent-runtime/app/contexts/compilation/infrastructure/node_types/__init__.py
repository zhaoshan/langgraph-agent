"""节点类型注册表：节点 type → 编译函数（返回 (node_fn, add_node options)）。"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from app.contexts.compilation.domain.spec import NodeDef
from app.contexts.compilation.infrastructure.node_types import basic, deep_agent, reasoning

NodeCompiler = Callable[[Any, NodeDef], tuple[Callable[..., Any], dict[str, Any]]]

NODE_COMPILERS: dict[str, NodeCompiler] = {
    "llm": basic.compile_llm,
    "template": basic.compile_template,
    "handoff": basic.compile_handoff,
    "end": basic.compile_end,
    "condition": basic.compile_condition,
    "retrieval": basic.compile_retrieval,
    "tool": basic.compile_tool,
    "agent": reasoning.compile_agent,
    "router": reasoning.compile_router,
    "human": reasoning.compile_human,
    "deep_agent": deep_agent.compile_deep_agent,
}

__all__ = ["NODE_COMPILERS", "NodeCompiler"]
