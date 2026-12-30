"""Server Settings：环境变量/.env 读取与必需配置校验（AC-P2-11）。"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.config.settings import Settings


def _clear_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in (
        "DATABASE_URL",
        "INTERNAL_TOKEN",
        "SERVER_PORT",
        "PORT",
        "SERVER_HOST",
        "RUNTIME_BASE_URL",
        "REDIS_KEY_PREFIX",
    ):
        monkeypatch.delenv(key, raising=False)


def test_server_port_alias__AC_P0_08(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SERVER_PORT", "8099")
    s = Settings(_env_file=None)  # type: ignore[call-arg]
    assert s.port == 8099
    monkeypatch.delenv("SERVER_PORT", raising=False)
    monkeypatch.setenv("PORT", "8100")
    s2 = Settings(_env_file=None)  # type: ignore[call-arg]
    assert s2.port == 8100


def test_settings_require_database_and_internal_token__AC_P2_11(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_env(monkeypatch)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)  # type: ignore[call-arg]


def test_settings_read_env_values__AC_P2_11(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@db.example:5432/db")
    monkeypatch.setenv("INTERNAL_TOKEN", "test-internal-token")
    monkeypatch.setenv("RUNTIME_BASE_URL", "http://runtime.internal:9000")
    monkeypatch.setenv("AUTH_MODE", "dev")
    s = Settings(_env_file=None)  # type: ignore[call-arg]
    assert s.database_url == "postgresql://u:p@db.example:5432/db"
    assert s.internal_token == "test-internal-token"
    assert s.runtime_base_url == "http://runtime.internal:9000"


def test_settings_read_dotenv_file__AC_P2_11(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_env(monkeypatch)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "DATABASE_URL=postgresql://envuser:envpass@envhost:5432/envdb\n"
        "INTERNAL_TOKEN=from-dotenv-token\n"
        "SERVER_PORT=8199\n"
        "RUNTIME_BASE_URL=http://127.0.0.1:9010\n",
        encoding="utf-8",
    )
    s = Settings(_env_file=str(env_file))  # type: ignore[call-arg]
    assert s.database_url.endswith("/envdb")
    assert s.internal_token == "from-dotenv-token"
    assert s.port == 8199
    assert s.runtime_base_url == "http://127.0.0.1:9010"


def test_redis_key_prefix_default_and_env__AC_P2_11(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@db:5432/db")
    monkeypatch.setenv("INTERNAL_TOKEN", "test-internal-token")
    s = Settings(_env_file=None)  # type: ignore[call-arg]
    assert s.redis_key_prefix == "langgraph-agent:server"
    monkeypatch.setenv("REDIS_KEY_PREFIX", "langgraph-agent:server:test")
    s2 = Settings(_env_file=None)  # type: ignore[call-arg]
    assert s2.redis_key_prefix == "langgraph-agent:server:test"


def test_publish_lock_key_has_app_prefix__AC_P2_11() -> None:
    from app.boundary.publish_lock import PublishLock

    lock = PublishLock("", key_prefix="langgraph-agent:server")
    assert lock.key_for("agt_123") == "langgraph-agent:server:publish-lock:agt_123"
