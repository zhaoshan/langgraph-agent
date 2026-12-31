"""Assets 领域：知识库集合/文档/切片与确定性哈希向量（与 runtime 检索算法保持一致）。"""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass
from typing import Any

from app.shared.errors import DomainError

EMBED_DIMS = 64


class KnowledgeNotFoundError(DomainError):
    code = "KNOWLEDGE_NOT_FOUND"
    http_status = 404


class InvalidKnowledgeError(DomainError):
    code = "INVALID_KNOWLEDGE"
    http_status = 422


def tokenize(text: str) -> list[str]:
    lowered = (text or "").lower()
    tokens = re.findall(r"[a-z0-9]+", lowered)
    for seg in re.findall(r"[一-鿿]+", lowered):
        tokens.extend(list(seg))
        tokens.extend(seg[i : i + 2] for i in range(len(seg) - 1))
    return tokens


def embed_text(text: str, dims: int = EMBED_DIMS) -> list[float]:
    vec = [0.0] * dims
    for token in tokenize(text):
        digest = hashlib.sha256(token.encode("utf-8")).digest()
        idx = int.from_bytes(digest[:4], "big") % dims
        sign = 1.0 if digest[4] % 2 == 0 else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec))
    if norm == 0:
        return vec
    return [round(v / norm, 6) for v in vec]


def vector_literal(vec: list[float]) -> str:
    return "[" + ",".join(f"{v:.6f}" for v in vec) + "]"


def chunk_text(content: str, *, max_chars: int = 400, overlap: int = 40) -> list[str]:
    text = (content or "").strip()
    if not text:
        return []
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: list[str] = []
    for para in paragraphs:
        if len(para) <= max_chars:
            chunks.append(para)
            continue
        start = 0
        while start < len(para):
            end = min(start + max_chars, len(para))
            chunks.append(para[start:end])
            if end >= len(para):
                break
            start = max(end - overlap, start + 1)
    return chunks


@dataclass(frozen=True)
class KnowledgeCollection:
    collection_id: str
    name: str
    description: str = ""
    metadata: dict[str, Any] | None = None

    def normalized(self) -> KnowledgeCollection:
        name = (self.name or "").strip()
        if not name:
            raise InvalidKnowledgeError("集合名称不能为空")
        if len(name) > 128:
            raise InvalidKnowledgeError("集合名称长度不能超过 128")
        if len(self.description or "") > 1000:
            raise InvalidKnowledgeError("集合描述长度不能超过 1000")
        return KnowledgeCollection(
            collection_id=self.collection_id.strip(),
            name=name,
            description=(self.description or "").strip(),
            metadata=self.metadata if isinstance(self.metadata, dict) else {},
        )
