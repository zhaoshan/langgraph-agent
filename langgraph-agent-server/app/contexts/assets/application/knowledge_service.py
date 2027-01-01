"""Assets 应用服务：知识库集合/文档导入/切片/检索。"""

from __future__ import annotations

from typing import Any

from app.contexts.assets.domain.knowledge import (
    InvalidKnowledgeError,
    KnowledgeAlreadyExistsError,
    KnowledgeCollection,
    KnowledgeNotFoundError,
    chunk_document,
    keyword_score,
    vector_literal,
)
from app.shared.ids import new_id


class KnowledgeService:
    def __init__(self, *, repo: Any, embedding: Any = None) -> None:
        self._repo = repo
        self._embedding = embedding

    def _embedding_dims(self) -> int:
        return int(getattr(self._embedding, "dims", 64) or 64) if self._embedding is not None else 64

    async def _embed(self, texts: list[str], *, input_type: str = "passage") -> list[list[float]]:
        if self._embedding is not None:
            try:
                return await self._embedding.embed(texts, input_type=input_type)
            except TypeError:  # 兼容未声明 input_type 的旧 Provider/Fake
                return await self._embedding.embed(texts)
        from app.contexts.assets.domain.knowledge import embed_text

        dims = self._embedding_dims()
        _ = input_type
        return [embed_text(t, dims) for t in texts]

    async def list_collections(self) -> list[dict[str, Any]]:
        return await self._repo.list_knowledge_collections()

    async def get_collection(self, collection_id: str) -> dict[str, Any]:
        col = await self._repo.get_knowledge_collection(collection_id)
        if col is None:
            raise KnowledgeNotFoundError(f"知识库集合不存在: {collection_id}")
        return col

    async def create_collection(
        self,
        *,
        name: str,
        description: str = "",
        metadata: dict[str, Any] | None = None,
        collection_id: str = "",
    ) -> dict[str, Any]:
        col = KnowledgeCollection(
            collection_id=(collection_id or "").strip() or new_id("kcol"),
            name=name,
            description=description,
            metadata=metadata or {},
        ).normalized()
        if await self._repo.get_knowledge_collection(col.collection_id):
            raise KnowledgeAlreadyExistsError(f"知识库集合已存在: {col.collection_id}")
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
        doc_title = (title or "").strip() or "未命名文档"
        chunks = chunk_document(text, title=doc_title)
        if not chunks:
            raise InvalidKnowledgeError("document content 不能为空")
        document_id = new_id("kdoc")
        dims = self._embedding_dims()
        embed_inputs = [
            f"{c['metadata'].get('section', '')}\n{c['content']}".strip() if c.get("metadata") else c["content"]
            for c in chunks
        ]
        vectors = await self._embed(embed_inputs, input_type="passage")
        chunk_rows: list[dict[str, Any]] = []
        for idx, chunk in enumerate(chunks):
            vec = vectors[idx] if idx < len(vectors) else []
            chunk_meta = dict(metadata or {})
            chunk_meta.update(chunk.get("metadata") or {})
            chunk_rows.append(
                {
                    "chunk_id": new_id("kchk"),
                    "document_id": document_id,
                    "collection_id": collection_id,
                    "chunk_index": idx,
                    "content": chunk["content"],
                    "embedding": vector_literal(vec),
                    "embedding_dims": len(vec) or dims,
                    "metadata": chunk_meta,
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

    async def get_document(self, document_id: str) -> dict[str, Any]:
        doc = await self._repo.get_knowledge_document(document_id)
        if doc is None:
            raise KnowledgeNotFoundError(f"知识文档不存在: {document_id}")
        return doc

    async def list_document_chunks(self, document_id: str) -> list[dict[str, Any]]:
        await self.get_document(document_id)
        return await self._repo.list_knowledge_chunks(document_id)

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
        q_vecs = await self._embed([q], input_type="query")
        q_vec = q_vecs[0] if q_vecs else []
        limit = max(1, min(int(top_k), 50))
        # 向量召回扩大候选池，再按 hybrid = 0.7 * vector + 0.3 * keyword 重排
        rows = await self._repo.search_knowledge_chunks(
            collection_id=collection_id,
            query_vector=vector_literal(q_vec),
            embedding_dims=len(q_vec) or dims,
            top_k=max(limit * 4, 20),
            min_score=0.0,
        )
        ranked: list[dict[str, Any]] = []
        for row in rows:
            content = str(row.get("content") or "")
            source = str(row.get("source") or "")
            vector_score = float(row.get("score") or 0.0)
            kw_score = keyword_score(q, f"{source} {content}")
            hybrid = round(0.7 * vector_score + 0.3 * kw_score, 6)
            if hybrid < float(min_score):
                continue
            item = dict(row)
            item["vector_score"] = round(vector_score, 6)
            item["keyword_score"] = kw_score
            item["hybrid_score"] = hybrid
            item["score"] = hybrid
            item["source"] = source
            item["section"] = str((row.get("metadata") or {}).get("section") or "")
            ranked.append(item)
        ranked.sort(key=lambda x: (float(x.get("hybrid_score") or 0.0), float(x.get("vector_score") or 0.0)), reverse=True)
        return ranked[:limit]
