"""Runtime Settings：环境变量/.env 读取与必需配置校验（AC-P2-11）。"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.config.settings import Settings


def _clear_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in (
        "DATABASE_URL",
        "INTERNAL_TOKEN",
        "RUNTIME_PORT",
        "RUNTIME_HOST",
        "FAKE_MODELS",
        "MAX_INSTANCES",
        "DEFAULT_RECURSION_LIMIT",
        "COMPILE_CACHE_SIZE",
        "LANGFUSE_BASE_URL",
        "REDIS_KEY_PREFIX",
    ):
        monkeypatch.delenv(key, raising=False)


def test_settings_require_database_and_internal_token__AC_P2_11(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_env(monkeypatch)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)  # type: ignore[call-arg]


def test_settings_read_env_and_aliases__AC_P2_11(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@db.example:5432/db")
    monkeypatch.setenv("INTERNAL_TOKEN", "test-internal-token")
    monkeypatch.setenv("RUNTIME_PORT", "8123")
    monkeypatch.setenv("FAKE_MODELS", "true")
    monkeypatch.setenv("MAX_INSTANCES", "7")
    monkeypatch.setenv("DEFAULT_RECURSION_LIMIT", "33")
    monkeypatch.setenv("REDIS_KEY_PREFIX", "langgraph-agent:runtime:test")
    s = Settings(_env_file=None)  # type: ignore[call-arg]
    assert s.database_url == "postgresql://u:p@db.example:5432/db"
    assert s.internal_token == "test-internal-token"
    assert s.port == 8123
    assert s.fake_models is True
    assert s.max_instances == 7
    assert s.default_recursion_limit == 33
    assert s.redis_key_prefix == "langgraph-agent:runtime:test"


def test_settings_read_dotenv_file__AC_P2_11(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_env(monkeypatch)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "DATABASE_URL=postgresql://envuser:envpass@envhost:5432/envdb\n"
        "INTERNAL_TOKEN=from-dotenv-token\n"
        "RUNTIME_PORT=8124\n"
        "FAKE_MODELS=true\n",
        encoding="utf-8",
    )
    s = Settings(_env_file=str(env_file))  # type: ignore[call-arg]
    assert s.database_url.endswith("/envdb")
    assert s.internal_token == "from-dotenv-token"
    assert s.port == 8124
    assert s.fake_models is True
    assert s.redis_key_prefix == "langgraph-agent:runtime"
