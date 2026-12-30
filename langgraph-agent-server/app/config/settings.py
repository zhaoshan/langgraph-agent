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
    internal_token: str = "dev-internal-token-change-me"

    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_base_url: str = "https://jp.cloud.langfuse.com"


@lru_cache
def get_settings() -> Settings:
    return Settings()
