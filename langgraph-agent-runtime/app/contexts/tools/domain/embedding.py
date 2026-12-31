"""确定性哈希嵌入（与 server 知识导入算法一致；后续可替换为真实 embedding provider）。"""

from __future__ import annotations

import hashlib
import math
import re

EMBED_DIMS = 64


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


def cosine(a: list[float], b: list[float]) -> float:
    return max(-1.0, min(1.0, sum(x * y for x, y in zip(a, b, strict=False))))
