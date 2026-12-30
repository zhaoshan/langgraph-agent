"""Runtime Settings：所有 env 集中读取（禁止在业务代码里硬编码）。"""

from __future__ import annotations

from functools import lru_cache

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "langgraph-agent-runtime"
    host: str = Field(default="127.0.0.1", validation_alias=AliasChoices("RUNTIME_HOST", "HOST"))
    port: int = Field(default=8010, validation_alias=AliasChoices("RUNTIME_PORT", "PORT"))

    # Postgres（定义/台账/checkpointer/store 同一实例；checkpointer/store 可用独立 schema）
    database_url: str = "postgresql://langgraph:langgraph_dev_password@127.0.0.1:5433/langgraph_agent"
    checkpointer_schema: str = "lg_checkpoints"
    store_schema: str = "lg_store"

    # Redis（阶段 6 队列/租约；阶段 0 只做连通性）
    redis_url: str = "redis://127.0.0.1:6380/0"

    internal_token: str = "dev-internal-token-change-me"

    # 观测（Langfuse；为空时退回 RecordingTracer）
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_base_url: str = "https://jp.cloud.langfuse.com"

    # 执行/编译
    fake_models: bool = False  # 本地/测试：使用确定性 FakeChatModel（不调用真实 LLM）
    max_instances: int = 50
    default_recursion_limit: int = 25
    compile_cache_size: int = 32


@lru_cache
def get_settings() -> Settings:
    return Settings()
