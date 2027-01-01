"""Server embedding provider 测试（离线，MockTransport）。"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import httpx

from app.contexts.assets.infrastructure.embeddings import (
    HashEmbeddingProvider,
    OpenAICompatibleEmbeddingProvider,
    build_embedding_provider,
)


async def test_openai_compatible_embedding_request_and_fallback__AC_P3E_04() -> None:
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = request.content.decode()
        return httpx.Response(
            200,
            json={
                "data": [
                    {"index": 1, "embedding": [0.0, 1.0, 0.0]},
                    {"index": 0, "embedding": [1.0, 0.0, 0.0]},
                ]
            },
        )

    provider = OpenAICompatibleEmbeddingProvider(
        model="nvidia/nemotron-3.5-embed-1b",
        base_url="https://openrouter.ai/api/v1",
        api_key="test-key",
        dims=3,
        transport=httpx.MockTransport(handler),
    )
    vectors = await provider.embed(["hello", "world"])
    assert seen["url"].endswith("/api/v1/embeddings")
    assert seen["auth"] == "Bearer test-key"
    assert '"model":"nvidia/nemotron-3.5-embed-1b"' in seen["body"]
    assert '"input_type":"passage"' in seen["body"]
    assert vectors == [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]]
    await provider.embed(["query text"], input_type="query")
    assert '"input_type":"query"' in seen["body"]

    def failing(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="down")

    fallback_provider = OpenAICompatibleEmbeddingProvider(
        model="m", base_url="https://x/v1", api_key="k", dims=4, transport=httpx.MockTransport(failing)
    )
    out = await fallback_provider.embed(["text"])
    assert len(out) == 1 and len(out[0]) == 4

    s = SimpleNamespace(
        fake_embeddings=True, embedding_model="", embedding_base_url="", embedding_secret_ref="", embedding_api_key="", embedding_dims=8  # nosec B106 - 测试占位空值
    )
    assert isinstance(build_embedding_provider(s), HashEmbeddingProvider)
    s2 = SimpleNamespace(
        fake_embeddings=False, embedding_model="m", embedding_base_url="https://x/v1", embedding_secret_ref="", embedding_api_key="k", embedding_dims=8  # nosec B106 - 测试占位密钥
    )
    assert isinstance(build_embedding_provider(s2), OpenAICompatibleEmbeddingProvider)
