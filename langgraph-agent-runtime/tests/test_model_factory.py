"""模型工厂测试（离线）：OpenAI 兼容 base_url + secret_ref 解析。"""

from __future__ import annotations

from app.contexts.compilation.domain.spec import ModelConfig
from app.contexts.compilation.infrastructure.model_factory import LangChainModelFactory, resolve_secret_ref


def _env_ref(name: str) -> str:
    return "env:" + name


def test_openai_compatible_base_url_and_secret_ref__AC_MODEL_05(monkeypatch) -> None:
    monkeypatch.setenv("TEST_MODEL_API_KEY", "sk-test-only")
    ref = resolve_secret_ref(_env_ref("TEST_MODEL_API_KEY"))
    assert ref == "sk-test-only"
    assert resolve_secret_ref("secret://env/TEST_MODEL_API_KEY") == "sk-test-only"
    assert resolve_secret_ref("") is None
    assert resolve_secret_ref(_env_ref("NOT_SET_MODEL_API_KEY")) is None
    assert resolve_secret_ref("raw-plaintext-key") is None

    cfg = ModelConfig(
        provider="deepseek",
        name="deepseek-flash",
        temperature=0.1,
        max_tokens=512,
        base_url="https://api.deepseek.com",
        secret_ref=_env_ref("TEST_MODEL_API_KEY"),
    )
    model = LangChainModelFactory().create("default", cfg)
    assert type(model).__name__ == "ChatOpenAI"
    assert model.model_name == "deepseek-flash"
    assert model.openai_api_base == "https://api.deepseek.com"
    assert model.max_tokens == 512
    assert model.temperature == 0.1
    assert model.openai_api_key is not None


def test_openrouter_model_name_with_slash__AC_MODEL_05(monkeypatch) -> None:
    monkeypatch.setenv("TEST_OR_KEY", "sk-or-test")
    cfg = ModelConfig(
        provider="openrouter",
        name="deepseek/deepseek-v4.1-flash-1017",
        base_url="https://openrouter.ai/api/v1",
        secret_ref=_env_ref("TEST_OR_KEY"),
    )
    model = LangChainModelFactory().create("default", cfg)
    assert model.model_name == "deepseek/deepseek-v4.1-flash-1017"
    assert model.openai_api_base == "https://openrouter.ai/api/v1"
