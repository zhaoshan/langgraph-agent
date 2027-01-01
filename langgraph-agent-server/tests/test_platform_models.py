"""Platform 受支持模型目录 API 测试（真实 Postgres + FastAPI lifespan）。"""

from __future__ import annotations

import httpx

from tests.conftest import requires_postgres

pytestmark = requires_postgres


def _env_ref(name: str) -> str:
    return "env:" + name


async def test_list_supported_models_default_seed__AC_MODEL_01(api_client: httpx.AsyncClient) -> None:
    res = await api_client.get("/api/v1/platform/models")
    assert res.status_code == 200
    body = res.json()
    models = body["models"]
    assert len(models) >= 3
    by_id = {m["id"]: m for m in models}
    # 内置目录仅包含三个 deepseek 配置（base_url + secret_ref 引用，不含明文密钥）
    for mid in ("openrouter:deepseek-v4.1-flash-1017", "aliyun-maas:deepseek-v4.1-flash", "deepseek:deepseek-flash"):
        assert mid in by_id
    assert by_id["openrouter:deepseek-v4.1-flash-1017"]["provider"] == "openrouter"
    assert by_id["openrouter:deepseek-v4.1-flash-1017"]["name"] == "deepseek/deepseek-v4.1-flash-1017"
    assert by_id["openrouter:deepseek-v4.1-flash-1017"]["base_url"] == "https://openrouter.ai/api/v1"
    assert by_id["openrouter:deepseek-v4.1-flash-1017"]["secret_ref"] == _env_ref("LLM_OPENROUTER_API_KEY")
    assert by_id["openrouter:deepseek-v4.1-flash-1017"]["default_max_tokens"] == 4096
    assert by_id["aliyun-maas:deepseek-v4.1-flash"]["base_url"].endswith("/compatible-mode/v1")
    assert by_id["deepseek:deepseek-flash"]["name"] == "deepseek-flash"
    assert by_id["deepseek:deepseek-flash"]["provider"] == "deepseek"
    # 默认仅返回 enabled 的模型
    assert all(m["enabled"] for m in models)


async def test_model_catalog_crud_and_errors__AC_MODEL_02(api_client: httpx.AsyncClient) -> None:
    model_id = "test:model-catalog-verify"
    await _cleanup(api_client, model_id)
    try:
        created = await api_client.post(
            "/api/v1/platform/models",
            json={
                "id": model_id,
                "provider": "test",
                "name": "model-catalog-verify",
                "label": "Test Model",
                "description": "unit test",
                "default_temperature": 0.3,
                "default_max_tokens": 1024,
                "base_url": "https://api.example.com/v1",
                "secret_ref": _env_ref("TEST_MODEL_CATALOG_KEY"),
            },
        )
        assert created.status_code == 201
        assert created.headers.get("location") == f"/api/v1/platform/models/{model_id}"
        item = created.json()
        assert item["id"] == model_id
        assert item["default_temperature"] == 0.3
        assert item["base_url"] == "https://api.example.com/v1"
        assert item["secret_ref"] == _env_ref("TEST_MODEL_CATALOG_KEY")

        # 重复创建 → 409
        dup = await api_client.post(
            "/api/v1/platform/models",
            json={"id": model_id, "provider": "test", "name": "model-catalog-verify"},
        )
        assert dup.status_code == 409
        assert dup.json()["code"] == "MODEL_ALREADY_EXISTS"

        # 更新并禁用
        updated = await api_client.put(
            f"/api/v1/platform/models/{model_id}",
            json={"label": "Test Model Updated", "enabled": False, "default_max_tokens": 512},
        )
        assert updated.status_code == 200
        assert updated.json()["label"] == "Test Model Updated"
        assert updated.json()["enabled"] is False

        # 默认列表不含禁用；include_disabled 包含（AC-MODEL-03）
        default_ids = {m["id"] for m in (await api_client.get("/api/v1/platform/models")).json()["models"]}
        assert model_id not in default_ids
        all_ids = {m["id"] for m in (await api_client.get("/api/v1/platform/models?include_disabled=true")).json()["models"]}
        assert model_id in all_ids

        # 不存在 → 404
        missing = await api_client.put("/api/v1/platform/models/no:such:model", json={"label": "x"})
        assert missing.status_code == 404
        assert missing.json()["code"] == "MODEL_NOT_FOUND"
        missing_del = await api_client.delete("/api/v1/platform/models/no:such:model")
        assert missing_del.status_code == 404

        # 字段非法 → 422（pydantic 校验 / domain 校验）
        bad = await api_client.post("/api/v1/platform/models", json={"id": "bad id", "provider": "x", "name": "y"})
        assert bad.status_code == 422
        invalid_ref = "plain" + "text-not-allowed"
        raw_secret = await api_client.post(
            "/api/v1/platform/models",
            json={"id": "test:raw-secret", "provider": "x", "name": "y", "secret_ref": invalid_ref},
        )
        assert raw_secret.status_code == 422
        bad_url = await api_client.post(
            "/api/v1/platform/models",
            json={"id": "test:bad-url", "provider": "x", "name": "y", "base_url": "ftp://bad"},
        )
        assert bad_url.status_code == 422
        extra = await api_client.post(
            "/api/v1/platform/models",
            json={"provider": "x", "name": "y", "unknown_field": 1},
        )
        assert extra.status_code == 422

        deleted = await api_client.delete(f"/api/v1/platform/models/{model_id}")
        assert deleted.status_code == 204
        assert model_id not in {m["id"] for m in (await api_client.get("/api/v1/platform/models?include_disabled=true")).json()["models"]}
    finally:
        await _cleanup(api_client, model_id)


async def _cleanup(api_client: httpx.AsyncClient, model_id: str) -> None:
    await api_client.delete(f"/api/v1/platform/models/{model_id}")


async def test_embedding_model_catalog__AC_MODEL_06(api_client: httpx.AsyncClient) -> None:
    chat = (await api_client.get("/api/v1/platform/models")).json()["models"]
    assert all(m.get("kind") == "chat" for m in chat)
    assert not any(m["id"] == "openrouter:nvidia/nemotron-3.5-embed-1b" for m in chat)

    emb = await api_client.get("/api/v1/platform/models?kind=embedding")
    assert emb.status_code == 200
    models = emb.json()["models"]
    assert len(models) >= 1
    sample = next(m for m in models if m["id"] == "openrouter:nvidia/nemotron-3.5-embed-1b")
    assert sample["kind"] == "embedding"
    assert sample["provider"] == "openrouter"
    assert sample["name"] == "nvidia/nemotron-3.5-embed-1b"
    assert sample["base_url"] == "https://openrouter.ai/api/v1"
    assert sample["dimensions"] == 2048
    assert sample["secret_ref"] == _env_ref("LLM_OPENROUTER_API_KEY")

    both = (await api_client.get("/api/v1/platform/models?kind=all")).json()["models"]
    ids = {m["id"] for m in both}
    assert "openai:gpt-4.1-mini" not in ids
    assert "deepseek:deepseek-flash" in ids
    assert "openrouter:nvidia/nemotron-3.5-embed-1b" in ids
    assert all("kind" in m and "dimensions" in m for m in both)

    bad = await api_client.get("/api/v1/platform/models?kind=image")
    assert bad.status_code == 422
    assert bad.json()["code"] == "INVALID_MODEL"

    # embedding 模型必须提供 dimensions；非法 kind 拒绝
    no_dims = await api_client.post(
        "/api/v1/platform/models",
        json={"id": "test:emb-no-dims", "provider": "openrouter", "name": "emb-test", "kind": "embedding"},
    )
    assert no_dims.status_code == 422
    bad_kind = await api_client.post(
        "/api/v1/platform/models",
        json={"id": "test:bad-kind", "provider": "openrouter", "name": "m", "kind": "audio"},
    )
    assert bad_kind.status_code == 422
    created = await api_client.post(
        "/api/v1/platform/models",
        json={"id": "test:emb-ok", "provider": "openrouter", "name": "emb-test", "kind": "embedding", "dimensions": 512, "base_url": "https://openrouter.ai/api/v1"},
    )
    assert created.status_code == 201, created.text
    assert created.json()["kind"] == "embedding" and created.json()["dimensions"] == 512
    try:
        assert any(m["id"] == "test:emb-ok" for m in (await api_client.get("/api/v1/platform/models?kind=embedding")).json()["models"])
        assert not any(m["id"] == "test:emb-ok" for m in (await api_client.get("/api/v1/platform/models?kind=chat")).json()["models"])
    finally:
        await api_client.delete("/api/v1/platform/models/test:emb-ok")
