"""Assets 应用服务：知识库集合/文档导入/切片/检索。"""

from __future__ import annotations

from typing import Any

from app.contexts.assets.domain.knowledge import (
    InvalidKnowledgeError,
    KnowledgeCollection,
    KnowledgeNotFoundError,
    chunk_text,
    tokenize,
    vector_literal,
)
from app.shared.ids import new_id


class KnowledgeService:
    def __init__(self, *, repo: Any, embedding: Any = None) -> None:
        self._repo = repo
        self._embedding = embedding

    def _embedding_dims(self) -> int:
        return int(getattr(self._embedding, "dims", 64) or 64) if self._embedding is not None else 64

    async def _embed(self, texts: list[str]) -> list[list[float]]:
        if self._embedding is not None:
            return await self._embedding.embed(texts)
        from app.contexts.assets.domain.knowledge import embed_text

        dims = self._embedding_dims()
        return [embed_text(t, dims) for t in texts]

    async def list_collections(self) -> list[dict[str, Any]]:
        return await self._repo.list_knowledge_collections()

    async def get_collection(self, collection_id: str) -> dict[str, Any]:
        col = await self._repo.get_knowledge_collection(collection_id)
        if col is None:
            raise KnowledgeNotFoundError(f"知识库集合不存在: {collection_id}")
        return col

    async def create_collection(self, *, name: str, description: str = "", metadata: dict[str, Any] | None = None) -> dict[str, Any]:
        col = KnowledgeCollection(
            collection_id=new_id("kcol"), name=name, description=description, metadata=metadata or {}
        ).normalized()
        return await self._repo.create_knowledge_collection(
            collection_id=col.collection_id, name=col.name, description=col.description, metadata=col.metadata or {}
        )

    async def delete_collection(self, collection_id: str) -> bool:
        await self.get_collection(collection_id)
        return await self._repo.delete_knowledge_collection(collection_id)

    async def add_document(
        self,
        collection_id: str,
        *,
        title: str,
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        await self.get_collection(collection_id)
        text = (content or "").strip()
        if not text:
            raise InvalidKnowledgeError("document content 不能为空")
        chunks = chunk_text(text)
        if not chunks:
            raise InvalidKnowledgeError("document content 不能为空")
        document_id = new_id("kdoc")
        dims = self._embedding_dims()
        vectors = await self._embed(chunks)
        chunk_rows: list[dict[str, Any]] = []
        for idx, chunk in enumerate(chunks):
            vec = vectors[idx] if idx < len(vectors) else []
            chunk_rows.append(
                {
                    "chunk_id": new_id("kchk"),
                    "document_id": document_id,
                    "collection_id": collection_id,
                    "chunk_index": idx,
                    "content": chunk,
                    "embedding": vector_literal(vec),
                    "embedding_dims": len(vec) or dims,
                    "metadata": metadata or {},
                }
            )
        return await self._repo.add_knowledge_document(
            document_id=document_id,
            collection_id=collection_id,
            title=(title or "").strip() or "未命名文档",
            content=text,
            metadata=metadata or {},
            chunks=chunk_rows,
        )

    async def list_documents(self, collection_id: str) -> list[dict[str, Any]]:
        await self.get_collection(collection_id)
        return await self._repo.list_knowledge_documents(collection_id)

    async def delete_document(self, document_id: str) -> bool:
        deleted = await self._repo.delete_knowledge_document(document_id)
        if not deleted:
            raise KnowledgeNotFoundError(f"知识文档不存在: {document_id}")
        return deleted

    async def search(self, collection_id: str, *, query: str, top_k: int = 5, min_score: float = 0.0) -> list[dict[str, Any]]:
        await self.get_collection(collection_id)
        q = (query or "").strip()
        if not q:
            return []
        dims = self._embedding_dims()
        q_vecs = await self._embed([q])
        q_vec = q_vecs[0] if q_vecs else []
        rows = await self._repo.search_knowledge_chunks(
            collection_id=collection_id,
            query_vector=vector_literal(q_vec),
            embedding_dims=len(q_vec) or dims,
            top_k=max(1, min(int(top_k), 50)),
            min_score=float(min_score),
        )
        q_tokens = set(tokenize(q))
        for row in rows:
            content = str(row.get("content") or "")
            c_tokens = set(tokenize(content))
            overlap = len(q_tokens & c_tokens) / max(1, len(q_tokens))
            row["keyword_score"] = round(overlap, 4)
        return rows
