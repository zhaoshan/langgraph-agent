"""Tools 领域：检索证据去重与融合（确定性阶段）。"""

from __future__ import annotations

import re
from typing import Any

from app.contexts.tools.domain.embedding import cosine, embed_text


def fuse_evidence(items: list[dict[str, Any]], query: str, config: dict[str, Any]) -> list[dict[str, Any]]:
    alpha = float(config.get("alpha", 1.0))
    beta = float(config.get("beta", 0.0))
    gamma = float(config.get("gamma", 0.0))
    min_final = float(config.get("min_final_score", 0.0))
    top_k = max(1, min(int(config.get("top_k", 6) or 6), 50))
    q_vec = embed_text(query)
    seen: set[str] = set()
    fused: list[dict[str, Any]] = []
    for item in items:
        content = str(item.get("content") or "").strip()
        if not content:
            continue
        key = re.sub(r"\s+", " ", content.lower())
        if key in seen:
            continue
        seen.add(key)
        base_score = float(item.get("score") or 0.0)
        sem_score = cosine(q_vec, embed_text(content))
        final = alpha * base_score + beta * max(0.0, sem_score)
        if gamma:
            final += gamma * (1.0 if item.get("source") else 0.0)
        if final < min_final:
            continue
        enriched = dict(item)
        enriched["base_score"] = round(base_score, 6)
        enriched["score"] = round(final, 6)
        enriched["fused_score"] = round(final, 6)
        fused.append(enriched)
    fused.sort(key=lambda x: float(x.get("fused_score") or 0.0), reverse=True)
    return fused[:top_k]
