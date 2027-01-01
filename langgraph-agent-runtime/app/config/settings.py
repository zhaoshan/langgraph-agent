"""集中配置：全部从环境变量 / .env 读取（配置示例见 `.env.example`）。

读取顺序（优先级从高到低）：
1. 已导出的环境变量（shell / 容器 env）
2. `langgraph-agent-runtime/.env`（项目级）
3. `langgraph-agent/.env`（工作区根，共享 Langfuse 等）

必需的敏感/基础设施配置（`DATABASE_URL`、`INTERNAL_TOKEN`）不提供代码内默认值：
缺失时 pydantic 在启动时直接报错，便于尽早发现配置缺失；开发值放在 `.env.example`。
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_APP_DIR = Path(__file__).resolve().parent
_PROJECT_DIR = _APP_DIR.parent  # langgraph-agent-runtime/
_WORKSPACE_DIR = _PROJECT_DIR.parent  # langgraph-agent/


def _load_env_files() -> None:
    """把 .env 装载进 os.environ（LangChain/Langfuse 等 SDK 直接读 os.environ）。

    优先级：shell 已导出 > 项目 .env > 根 .env（先载项目、再载根，override=False）。
    """
    try:
        from dotenv import load_dotenv
    except ImportError:  # pragma: no cover - python-dotenv 随 pydantic-settings 安装
        return
    for env_path in (_PROJECT_DIR / ".env", _WORKSPACE_DIR / ".env"):
        if env_path.exists():
            load_dotenv(env_path, override=False)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # 根 .env 在前、项目 .env 在后（后者覆盖前者）；缺失文件自动忽略。
        env_file=(_WORKSPACE_DIR / ".env", _PROJECT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "langgraph-agent-runtime"
    host: str = Field(default="127.0.0.1", validation_alias=AliasChoices("RUNTIME_HOST", "HOST"))
    port: int = Field(default=8010, validation_alias=AliasChoices("RUNTIME_PORT", "PORT"))
    log_level: str = "INFO"

    # PostgreSQL（定义/台账/checkpointer/store 同一实例；checkpointer/store 用独立 schema）
    # 必需：在 .env 提供 DATABASE_URL（含凭据，不入库/不写死代码）
    database_url: str
    checkpointer_schema: str = "lg_checkpoints"
    store_schema: str = "lg_store"

    # Redis（复用现有实例，如 redis://:password@127.0.0.1:6379/0；阶段 6 队列/租约使用）
    redis_url: str = ""
    # Redis key 前缀（带应用名，避免与其它应用 key 冲突）
    redis_key_prefix: str = "langgraph-agent:runtime"

    # 服务间鉴权（X-Internal-Token，必须与 server .env 同值）；必需：缺失启动即报错
    internal_token: str

    # 观测（Langfuse；为空时退回 RecordingTracer）
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_base_url: str = ""

    # 执行/编译
    fake_models: bool = False  # 本地/测试：使用确定性 FakeChatModel（不调用真实 LLM）
    max_instances: int = 50
    default_recursion_limit: int = 25
    compile_cache_size: int = 32

    # Embedding（知识库检索 query embedding；OpenAI 兼容 /embeddings 端点）
    fake_embeddings: bool = False
    embedding_model: str = ""
    embedding_base_url: str = ""
    embedding_secret_ref: str = ""
    embedding_api_key: str = ""
    embedding_dims: int = 2048
    embedding_timeout_seconds: float = 20.0

    # LLM provider 凭据由 LangChain 从环境变量读取（如 OPENAI_API_KEY / OPENAI_BASE_URL /
    # ANTHROPIC_API_KEY 等），通过 load_dotenv 装载进 os.environ；无需在 Settings 中重复声明。


@lru_cache
def get_settings() -> Settings:
    _load_env_files()  # 先把 .env 装载进 os.environ，再交给 pydantic 解析
    return Settings()  # type: ignore[call-arg]
