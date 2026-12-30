"""Server Settings：所有 env 集中读取（禁止硬编码）。"""

from __future__ import annotations

from functools import lru_cache

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "langgraph-agent-server"
    host: str = Field(default="127.0.0.1", validation_alias=AliasChoices("SERVER_HOST", "HOST"))
    port: int = Field(default=8082, validation_alias=AliasChoices("SERVER_PORT", "PORT"))

    database_url: str = "postgresql://langgraph:langgraph_dev_password@127.0.0.1:5433/langgraph_agent"
    redis_url: str = "redis://127.0.0.1:6380/0"
    runtime_base_url: str = "http://127.0.0.1:8010"
    runtime_timeout_seconds: float = 60.0
    runtime_load_timeout_seconds: float = 120.0
    internal_token: str = "dev-internal-token-change-me"

    # authz（阶段 2：dev；阶段 6：gateway/oidc）
    auth_mode: str = "dev"
    dev_user_id: str = "dev-user"
    dev_tenant_id: str = "tenant-dev"

    # 观测（Langfuse；为空时不启用）
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_base_url: str = "https://jp.cloud.langfuse.com"

    # 发布锁
    publish_lock_ttl_seconds: int = 30


@lru_cache
def get_settings() -> Settings:
    return Settings()
