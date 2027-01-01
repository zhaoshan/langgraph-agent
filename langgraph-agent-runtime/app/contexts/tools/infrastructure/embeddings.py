"""Tools infrastructure：Embedding 提供方（OpenAI 兼容 /embeddings 或哈希降级）。"""

from __future__ import annotations

import os
from typing import Any

import httpx

from app.contexts.tools.domain.embedding import embed_text
from app.shared.logging import log_warning


def _resolve_secret_ref(ref: str, api_key: str = "") -> str:
    if api_key.strip():
        return api_key.strip()
    raw = (ref or "").strip()
    if not raw:
        return ""
    if raw.startswith("env:"):
        name = raw[4:]
    elif raw.startswith("secret://env/"):
        name = raw[len("secret://env/") :]
    elif raw.startswith("secret://"):
        name = raw[len("secret://") :]
    else:
        return ""
    return os.environ.get(name, "")


class HashEmbeddingProvider:
    def __init__(self, *, dims: int = 64) -> None:
        self.dims = dims

    async def embed(self, texts: list[str], *, input_type: str = "passage") -> list[list[float]]:
        _ = input_type
        return [embed_text(t, self.dims) for t in texts]


class OpenAICompatibleEmbeddingProvider:
    def __init__(
        self,
        *,
        model: str,
        base_url: str,
        api_key: str,
        dims: int = 2048,
        timeout_seconds: float = 20.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.model = model
        self.base_url = base_url.rstrip("/")
        self._api_key = api_key
        self.dims = dims
        self._timeout = timeout_seconds
        self._transport = transport

    async def embed(self, texts: list[str], *, input_type: str = "passage") -> list[list[float]]:
        if not texts:
            return []
        out: list[list[float]] = []
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout, trust_env=False, transport=self._transport
            ) as client:
                for start in range(0, len(texts), 20):
                    batch = texts[start : start + 20]
                    resp = await client.post(
                        f"{self.base_url}/embeddings",
                        headers={"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"},
                        json={"model": self.model, "input": batch, "input_type": input_type},
                    )
                    resp.raise_for_status()
                    payload: dict[str, Any] = resp.json()
                    data = sorted(payload.get("data") or [], key=lambda x: int(x.get("index", 0)))
                    if len(data) != len(batch):
                        raise ValueError(f"embedding 返回条数不匹配: {len(data)} != {len(batch)}")
                    for item in data:
                        vec = [float(v) for v in (item.get("embedding") or [])]
                        if len(vec) != self.dims:
                            raise ValueError(f"embedding 维度不匹配: {len(vec)} != {self.dims}")
                        out.append(vec)
            return out
        except Exception as exc:  # noqa: BLE001 - 降级哈希向量，不泄露密钥
            log_warning("embedding", "remote embedding failed; fallback to hash", model=self.model, error=type(exc).__name__)
            return [embed_text(t, self.dims) for t in texts]


async def load_embedding_model_config(database_url: str) -> dict[str, Any] | None:
    """从 public.platform_models 读取默认启用 embedding 模型配置（失败降级 None → env 配置）。"""
    try:
        import psycopg
        from psycopg.rows import dict_row

        async with await psycopg.AsyncConnection.connect(database_url, autocommit=True) as conn:
            async with conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    """
                    SELECT provider, model_name AS name, base_url, secret_ref, dimensions
                      FROM public.platform_models
                     WHERE kind = 'embedding' AND enabled = TRUE
                     ORDER BY updated_at DESC, model_id
                     LIMIT 1
                    """
                )
                row = await cur.fetchone()
                return dict(row) if row else None
    except Exception as exc:  # noqa: BLE001 - 目录不可用时回退 env 配置
        log_warning("embedding", "load platform embedding model failed; fallback env", error=type(exc).__name__)
        return None


def build_embedding_provider(settings: Any, embedding_model: dict[str, Any] | None = None) -> Any:
    if getattr(settings, "fake_embeddings", False):
        return HashEmbeddingProvider(dims=int(getattr(settings, "embedding_dims", 64) or 64))
    if embedding_model:
        model = str(embedding_model.get("name") or "").strip()
        base_url = str(embedding_model.get("base_url") or "").strip()
        secret_ref = str(embedding_model.get("secret_ref") or "")
        dims = int(embedding_model.get("dimensions") or getattr(settings, "embedding_dims", 2048) or 2048)
        api_key = _resolve_secret_ref(secret_ref, "")
    else:
        model = str(getattr(settings, "embedding_model", "") or "").strip()
        base_url = str(getattr(settings, "embedding_base_url", "") or "").strip()
        dims = int(getattr(settings, "embedding_dims", 2048) or 2048)
        api_key = _resolve_secret_ref(
            str(getattr(settings, "embedding_secret_ref", "") or ""),
            str(getattr(settings, "embedding_api_key", "") or ""),
        )
    if not model or not base_url or not api_key:
        return HashEmbeddingProvider(dims=dims)
    return OpenAICompatibleEmbeddingProvider(
        model=model,
        base_url=base_url,
        api_key=api_key,
        dims=dims,
        timeout_seconds=float(getattr(settings, "embedding_timeout_seconds", 20.0) or 20.0),
    )
