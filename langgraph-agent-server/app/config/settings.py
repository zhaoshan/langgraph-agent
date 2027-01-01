"""Server 集中配置：全部从环境变量 / .env 读取（配置示例见 `.env.example`）。

读取顺序（优先级从高到低）：
1. 已导出的环境变量（shell / 容器 env）
2. `langgraph-agent-server/.env`（项目级）
3. `langgraph-agent/.env`（工作区根，共享 Langfuse / DB 等）

必需的敏感/基础设施配置（`DATABASE_URL`、`INTERNAL_TOKEN`）不提供代码内默认值：
缺失时 pydantic 在启动时直接报错；开发值放在 `.env.example`。
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_APP_DIR = Path(__file__).resolve().parent
_PROJECT_DIR = _APP_DIR.parent  # langgraph-agent-server/
_WORKSPACE_DIR = _PROJECT_DIR.parent  # langgraph-agent/


def _load_env_files() -> None:
    """把 .env 装载进 os.environ（下游客户端/技能子进程等可能直接读 os.environ）。"""
    try:
        from dotenv import load_dotenv
    except ImportError:  # pragma: no cover - python-dotenv 随 pydantic-settings 安装
        return
    for env_path in (_PROJECT_DIR / ".env", _WORKSPACE_DIR / ".env"):
        if env_path.exists():
            load_dotenv(env_path, override=False)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(_WORKSPACE_DIR / ".env", _PROJECT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "langgraph-agent-server"
    host: str = Field(default="127.0.0.1", validation_alias=AliasChoices("SERVER_HOST", "HOST"))
    port: int = Field(default=8082, validation_alias=AliasChoices("SERVER_PORT", "PORT"))
    log_level: str = "INFO"

    # PostgreSQL（定义层/台账/评测预留；与 runtime 同一实例）
    # 必需：在 .env 提供 DATABASE_URL（含凭据，不写死代码）
    database_url: str
    # Redis（复用现有实例，如 redis://:password@127.0.0.1:6379/0；空则降级进程内锁）
    redis_url: str = ""
    # Redis key 前缀（带应用名，避免与其它应用 key 冲突）
    redis_key_prefix: str = "langgraph-agent:server"

    # 下游 runtime（internal HTTP）
    runtime_base_url: str = "http://127.0.0.1:8010"
    runtime_timeout_seconds: float = 60.0
    runtime_load_timeout_seconds: float = 120.0

    # 服务间鉴权（X-Internal-Token，必须与 runtime .env 同值）；必需：缺失启动即报错
    internal_token: str

    # authz（阶段 2：dev；阶段 6：gateway/oidc）
    auth_mode: str = "dev"
    dev_user_id: str = "dev-user"
    dev_tenant_id: str = "tenant-dev"

    # 观测（Langfuse；为空时不启用）
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_base_url: str = ""

    # 发布锁 TTL（秒）
    publish_lock_ttl_seconds: int = 30

    # 系统支持模型目录种子（JSON 数组；首次启动目录为空时写入；空则使用内置默认目录）
    supported_models_seed: str = Field(
        default="",
        validation_alias=AliasChoices("SUPPORTED_MODELS_SEED", "SUPPORTED_MODELS_SEED_JSON"),
    )

    # Embedding（知识库导入/查询；OpenAI 兼容 /embeddings 端点）
    fake_embeddings: bool = False
    embedding_model: str = ""
    embedding_base_url: str = ""
    embedding_secret_ref: str = ""
    embedding_api_key: str = ""
    embedding_dims: int = 2048
    embedding_timeout_seconds: float = 20.0


@lru_cache
def get_settings() -> Settings:
    _load_env_files()  # 先把 .env 装载进 os.environ，再交给 pydantic 解析
    return Settings()  # type: ignore[call-arg]
