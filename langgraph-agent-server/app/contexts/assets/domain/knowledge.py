"""Assets 领域：知识库集合/文档/切片与确定性哈希向量（与 runtime 检索算法保持一致）。"""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass
from typing import Any

from app.shared.errors import DomainError

EMBED_DIMS = 64
_COLLECTION_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$")


class KnowledgeNotFoundError(DomainError):
    code = "KNOWLEDGE_NOT_FOUND"
    http_status = 404


class InvalidKnowledgeError(DomainError):
    code = "INVALID_KNOWLEDGE"
    http_status = 422


class KnowledgeAlreadyExistsError(DomainError):
    code = "KNOWLEDGE_ALREADY_EXISTS"
    http_status = 409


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


def keyword_score(query: str, text: str) -> float:
    """中文/英文混合的轻量关键词匹配分（0~1）：token 覆盖率 + 精确短语命中。"""
    q = (query or "").strip()
    if not q:
        return 0.0
    q_tokens = set(tokenize(q))
    if not q_tokens:
        return 0.0
    t_tokens = set(tokenize(text or ""))
    coverage = len(q_tokens & t_tokens) / len(q_tokens)
    q_compact = re.sub(r"\s+", "", q.lower())
    t_compact = re.sub(r"\s+", "", (text or "").lower())
    if len(q_compact) >= 2 and q_compact in t_compact:
        coverage = max(coverage, 0.95)
    return min(1.0, round(coverage, 4))


_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")


def _split_long_paragraph(paragraph: str, max_chars: int, overlap: int) -> list[str]:
    sentences = [s.strip() for s in re.split(r"(?<=[。！？!?；;])", paragraph) if s.strip()]
    if not sentences:
        return [paragraph[i : i + max_chars] for i in range(0, len(paragraph), max_chars)]
    chunks: list[str] = []
    buf = ""
    for sent in sentences:
        if len(sent) > max_chars:
            if buf:
                chunks.append(buf)
                buf = ""
            start = 0
            while start < len(sent):
                end = min(start + max_chars, len(sent))
                chunks.append(sent[start:end])
                if end >= len(sent):
                    break
                start = max(end - overlap, start + 1)
            continue
        candidate = f"{buf}{sent}" if buf else sent
        if len(candidate) <= max_chars:
            buf = candidate
        else:
            chunks.append(buf)
            tail = buf[-overlap:].strip() if overlap > 0 else ""
            buf = f"{tail}{sent}" if tail else sent
    if buf:
        chunks.append(buf)
    return chunks


def _pack_paragraphs(paragraphs: list[str], max_chars: int, overlap: int) -> list[str]:
    chunks: list[str] = []
    buf = ""
    for para in paragraphs:
        para = para.strip()
        if not para:
            continue
        if len(para) > max_chars:
            if buf:
                chunks.append(buf)
                buf = ""
            chunks.extend(_split_long_paragraph(para, max_chars, overlap))
            continue
        candidate = f"{buf}\n\n{para}" if buf else para
        if len(candidate) <= max_chars:
            buf = candidate
        else:
            chunks.append(buf)
            tail = buf[-overlap:].strip() if overlap > 0 else ""
            buf = f"{tail}\n\n{para}" if tail else para
    if buf:
        chunks.append(buf)
    return chunks


def chunk_document(content: str, *, title: str = "", max_chars: int = 400, overlap: int = 60) -> list[dict[str, Any]]:
    """Markdown 标题感知切分：标题不单独成 chunk；每个 chunk 带文档/章节上下文，合并短段落。"""
    text = (content or "").strip()
    if not text:
        return []
    lines = text.splitlines()
    stack: list[str] = []
    sections: list[tuple[list[str], str]] = []
    paragraphs: list[str] = []
    para_buf: list[str] = []

    def flush_para() -> None:
        if para_buf:
            paragraphs.append("\n".join(para_buf).strip())
            para_buf.clear()

    def flush_section() -> None:
        flush_para()
        body = "\n\n".join(p for p in paragraphs if p).strip()
        if body:
            sections.append((list(stack), body))
        paragraphs.clear()

    for raw in lines:
        line = raw.rstrip()
        m = _HEADING_RE.match(line.strip())
        if m:
            flush_section()
            level = len(m.group(1))
            heading = m.group(2).strip()
            stack = stack[: level - 1] + [heading]
            continue
        if not line.strip():
            flush_para()
        else:
            para_buf.append(line)
    flush_section()

    if not sections:
        sections = [([], text)]

    out: list[dict[str, Any]] = []
    doc_title = (title or "").strip()
    for path, body in sections:
        clean_path = list(path)
        if doc_title and clean_path and clean_path[0] == doc_title:
            clean_path = clean_path[1:]
        if doc_title and clean_path:
            context = f"{doc_title} > {' > '.join(clean_path)}"
        elif doc_title:
            context = doc_title
        else:
            context = " > ".join(path)
        for piece in _pack_paragraphs([p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()], max_chars, overlap):
            out.append(
                {
                    "content": piece,
                    "metadata": {"section": context, "heading_path": path},
                }
            )
    return out


def chunk_text(content: str, *, max_chars: int = 400, overlap: int = 60) -> list[str]:
    return [c["content"] for c in chunk_document(content, max_chars=max_chars, overlap=overlap)]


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
        collection_id = self.collection_id.strip()
        if not _COLLECTION_ID_RE.match(collection_id):
            raise InvalidKnowledgeError("collection_id 非法：仅允许字母、数字及 . _ : -，长度 1~64")
        return KnowledgeCollection(
            collection_id=collection_id,
            name=name,
            description=(self.description or "").strip(),
            metadata=self.metadata if isinstance(self.metadata, dict) else {},
        )
