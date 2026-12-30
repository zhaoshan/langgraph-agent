"""阶段 1 最小连接器：工具执行与检索（阶段 3 由 tools context 完整实现替代）。"""

from __future__ import annotations

from typing import Any


class BasicToolRunner:
    async def invoke(self, tool: Any, args: dict[str, Any], *, state: dict[str, Any]) -> Any:
        if tool.type == "builtin":
            builtin = str(tool.config.get("builtin", ""))
            if builtin == "echo":
                return {"ok": True, "echo": args}
            return {"ok": False, "error": f"builtin tool not available in phase 1: {builtin or tool.id}"}
        if tool.type == "http":
            return {"ok": False, "error": "http tools land in phase 3"}
        return {"ok": False, "error": f"unsupported tool type: {tool.type}"}


class EmptyRetriever:
    async def search(self, retriever: Any, query: str) -> list[dict[str, Any]]:
        return []
