"""Tools infrastructure：pgvector 检索器（检索 + 可选证据融合/超时降级）。"""

from __future__ import annotations

import asyncio
from typing import Any

import psycopg
from psycopg.rows import dict_row

from app.contexts.tools.domain.embedding import embed_text, vector_literal
from app.contexts.tools.domain.fusion import fuse_evidence, keyword_score
from app.shared.logging import log_warning


class PgVectorRetriever:
    def __init__(self, database_url: str, *, timeout_seconds: float = 10.0, embedding: Any = None) -> None:
        self._dsn = database_url
        self._timeout = timeout_seconds
        self._embedding = embedding

    def _dims(self) -> int:
        return int(getattr(self._embedding, "dims", 64) or 64) if self._embedding is not None else 64

    async def _embed_query(self, query: str) -> list[float]:
        if self._embedding is not None:
            try:
                vecs = await self._embedding.embed([query], input_type="query")
            except TypeError:
                vecs = await self._embedding.embed([query])
            return vecs[0] if vecs else []
        return embed_text(query)

    async def search(self, retriever: Any, query: str, *, fusion: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        config = getattr(retriever, "config", None) or {}
        if not isinstance(config, dict):
            config = {}
        collection = str(config.get("collection") or getattr(retriever, "id", "") or "").strip()
        q = (query or "").strip()
        if not collection or not q:
            return []
        try:
            top_k = max(1, min(int(config.get("top_k") or getattr(retriever, "top_k", 5) or 5), 50))
            min_score = float(config.get("min_score", getattr(retriever, "min_score", 0.0) or 0.0))
            raw = await asyncio.wait_for(
                self._query(collection, q, top_k, min_score),
                timeout=self._timeout,
            )
        except Exception as exc:  # noqa: BLE001 - 检索失败降级不中断主链路
            log_warning("retrieval", "pgvector search degraded", retriever=getattr(retriever, "id", ""), error=type(exc).__name__)
            return []
        if isinstance(fusion, dict) and fusion.get("enabled", True):
            return fuse_evidence(raw, q, fusion)
        return raw[:top_k]

    async def _query(self, collection: str, query: str, top_k: int, min_score: float) -> list[dict[str, Any]]:
        raw_vec = await self._embed_query(query)
        q_vec = vector_literal(raw_vec)
        dims = len(raw_vec) or self._dims()
        candidate_limit = max(top_k * 4, 20)
        sql = """
            SELECT c.chunk_id, c.document_id, c.collection_id, c.content, c.metadata,
                   d.title AS document_title,
                   1 - (c.embedding <=> %s::vector) AS vector_score
              FROM knowledge_chunks c
              JOIN knowledge_documents d ON d.document_id = c.document_id
             WHERE c.collection_id = %s AND c.embedding_dims = %s
             ORDER BY c.embedding <=> %s::vector
             LIMIT %s
        """
        async with await psycopg.AsyncConnection.connect(self._dsn, autocommit=True) as conn:
            async with conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(sql, (q_vec, collection, dims, q_vec, candidate_limit))
                rows = await cur.fetchall()
        results: list[dict[str, Any]] = []
        for r in rows:
            content = r.get("content") or ""
            source = r.get("document_title") or r["document_id"]
            vector_score = round(float(r.get("vector_score") or 0.0), 6)
            kw_score = keyword_score(query, f"{source} {content}")
            hybrid = round(0.7 * vector_score + 0.3 * kw_score, 6)
            if hybrid < min_score:
                continue
            meta = r.get("metadata") or {}
            results.append(
                {
                    "chunk_id": r["chunk_id"],
                    "document_id": r["document_id"],
                    "collection_id": r["collection_id"],
                    "content": content,
                    "metadata": meta,
                    "section": str(meta.get("section") or "") if isinstance(meta, dict) else "",
                    "source": source,
                    "vector_score": vector_score,
                    "keyword_score": kw_score,
                    "hybrid_score": hybrid,
                    "score": hybrid,
                }
            )
        results.sort(key=lambda x: (float(x.get("hybrid_score") or 0.0), float(x.get("vector_score") or 0.0)), reverse=True)
        return results[: max(top_k * 2, 10)]
