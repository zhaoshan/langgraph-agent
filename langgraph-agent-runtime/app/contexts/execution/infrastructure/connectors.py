"""阶段 1 最小检索连接器（阶段 3B 由真实检索实现替代）。"""

from __future__ import annotations

from typing import Any


class EmptyRetriever:
    async def search(self, retriever: Any, query: str, *, fusion: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        return []
