"""Tools 领域：检索证据去重与融合（确定性阶段）。"""

from __future__ import annotations

import re
from typing import Any

from app.contexts.tools.domain.embedding import tokenize


def _num(value: Any, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def keyword_score(query: str, text: str) -> float:
    """中文/英文混合轻量关键词匹配分（0~1）：token 覆盖率 + 精确短语命中。"""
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


def fuse_evidence(items: list[dict[str, Any]], query: str, config: dict[str, Any]) -> list[dict[str, Any]]:
    raw_weights = config.get("weights")
    weights: dict[str, Any] = raw_weights if isinstance(raw_weights, dict) else {}
    alpha = _num(config.get("alpha") if config.get("alpha") is not None else weights.get("alpha"), 1.0)
    beta = _num(config.get("beta") if config.get("beta") is not None else weights.get("beta"), 0.0)
    gamma = _num(config.get("gamma") if config.get("gamma") is not None else weights.get("gamma"), 0.0)
    min_final = _num(config.get("min_final_score"), 0.0)
    top_k = max(1, min(int(config.get("top_k", 6) or 6), 50))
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
        kw_score = keyword_score(query, f"{item.get('source') or ''} {content}")
        final = alpha * base_score + beta * kw_score
        if gamma:
            final += gamma * (1.0 if item.get("source") else 0.0)
        if final < min_final:
            continue
        enriched = dict(item)
        enriched["base_score"] = round(base_score, 6)
        enriched["keyword_score"] = kw_score
        enriched["score"] = round(final, 6)
        enriched["fused_score"] = round(final, 6)
        fused.append(enriched)
    fused.sort(key=lambda x: float(x.get("fused_score") or 0.0), reverse=True)
    return fused[:top_k]
