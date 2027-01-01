"""Platform 领域：系统维护的可支持模型目录（SupportedModel）。"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlparse

from app.shared.errors import DomainError

_MODEL_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/:-]{0,127}$")
_SECRET_REF_RE = re.compile(r"^(?:env:[A-Za-z_][A-Za-z0-9_]*|secret://[A-Za-z0-9_./-]+)?$")


def env_secret_ref(name: str) -> str:
    """构造环境变量密钥引用（避免在调用点直接出现疑似密钥字面量）。"""
    return "env:" + name


class InvalidModelError(DomainError):
    code = "INVALID_MODEL"
    http_status = 422


class ModelNotFoundError(DomainError):
    code = "MODEL_NOT_FOUND"
    http_status = 404


class ModelAlreadyExistsError(DomainError):
    code = "MODEL_ALREADY_EXISTS"
    http_status = 409


@dataclass(frozen=True)
class SupportedModel:
    """系统维护的受支持模型条目（供工作台选择，不直接存放密钥）。"""

    model_id: str
    provider: str
    name: str
    label: str = ""
    description: str = ""
    default_temperature: float = 0.2
    default_max_tokens: int = 2048
    enabled: bool = True
    base_url: str = ""
    secret_ref: str = ""
    kind: str = "chat"
    dimensions: int | None = None

    def normalized(self) -> SupportedModel:
        model_id = self.model_id.strip()
        provider = self.provider.strip()
        name = self.name.strip()
        label = self.label.strip() or name
        description = self.description.strip()
        if not _MODEL_ID_RE.match(model_id):
            raise InvalidModelError("模型 id 非法：仅允许字母、数字及 . _ : -，长度 1~128")
        if not provider:
            raise InvalidModelError("provider 不能为空")
        if not name:
            raise InvalidModelError("模型名称不能为空")
        if not (0 <= self.default_temperature <= 2):
            raise InvalidModelError("default_temperature 必须在 0~2 之间")
        if not (1 <= self.default_max_tokens <= 128000):
            raise InvalidModelError("default_max_tokens 必须在 1~128000 之间")
        if len(description) > 500:
            raise InvalidModelError("description 长度不能超过 500")
        base_url = self.base_url.strip()
        if base_url:
            parsed = urlparse(base_url)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                raise InvalidModelError("base_url 必须为 http(s) URL")
            if len(base_url) > 500:
                raise InvalidModelError("base_url 长度不能超过 500")
        secret_ref = self.secret_ref.strip()
        if not _SECRET_REF_RE.match(secret_ref):
            raise InvalidModelError("secret_ref 必须为 env:VAR_NAME 或 secret://... 引用（不得存放明文密钥）")
        kind = (self.kind or "chat").strip().lower()
        if kind not in {"chat", "embedding"}:
            raise InvalidModelError("kind 必须为 chat 或 embedding")
        dimensions = self.dimensions
        if kind == "embedding":
            if dimensions is None:
                raise InvalidModelError("embedding 模型必须配置 dimensions")
            try:
                dimensions = int(dimensions)
            except (TypeError, ValueError) as exc:
                raise InvalidModelError("dimensions 必须为整数") from exc
            if not (1 <= dimensions <= 16384):
                raise InvalidModelError("dimensions 必须在 1~16384 之间")
        return SupportedModel(
            model_id=model_id,
            provider=provider,
            name=name,
            label=label,
            description=description,
            default_temperature=float(self.default_temperature),
            default_max_tokens=int(self.default_max_tokens),
            enabled=bool(self.enabled),
            base_url=base_url,
            secret_ref=secret_ref,
            kind=kind,
            dimensions=dimensions,
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.model_id,
            "provider": self.provider,
            "name": self.name,
            "label": self.label,
            "description": self.description,
            "default_temperature": self.default_temperature,
            "default_max_tokens": self.default_max_tokens,
            "enabled": self.enabled,
            "base_url": self.base_url,
            "secret_ref": self.secret_ref,
            "kind": self.kind,
            "dimensions": self.dimensions,
        }


DEFAULT_SUPPORTED_MODELS: tuple[SupportedModel, ...] = (
    SupportedModel(
        model_id="openrouter:deepseek-v4.1-flash-1017",
        provider="openrouter",
        name="deepseek/deepseek-v4.1-flash-1017",
        label="DeepSeek V4.1 Flash (OpenRouter)",
        description="OpenRouter 托管的 DeepSeek V4.1 Flash 1017",
        default_temperature=0.2,
        default_max_tokens=4096,
        base_url="https://openrouter.ai/api/v1",
        secret_ref=env_secret_ref("LLM_OPENROUTER_API_KEY"),
    ),
    SupportedModel(
        model_id="aliyun-maas:deepseek-v4.1-flash",
        provider="aliyun-maas",
        name="deepseek-v4.1-flash",
        label="DeepSeek V4.1 Flash (Aliyun MaaS)",
        description="阿里云百炼 MaaS 兼容模式 DeepSeek V4.1 Flash",
        default_temperature=0.2,
        default_max_tokens=4096,
        base_url="https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
        secret_ref=env_secret_ref("LLM_ALIYUN_MAAS_API_KEY"),
    ),
    SupportedModel(
        model_id="deepseek:deepseek-flash",
        provider="deepseek",
        name="deepseek-flash",
        label="DeepSeek Flash (DeepSeek)",
        description="DeepSeek 官方 API deepseek-flash",
        default_temperature=0.2,
        default_max_tokens=4096,
        base_url="https://api.deepseek.com",
        secret_ref=env_secret_ref("LLM_DEEPSEEK_API_KEY"),
    ),
    SupportedModel(
        model_id="openrouter:nvidia/nemotron-3.5-embed-1b",
        provider="openrouter",
        name="nvidia/nemotron-3.5-embed-1b",
        label="NVIDIA Nemotron 3.5 Embed 1B",
        description="OpenRouter 托管的 Embedding 模型（2048 维，知识库检索）",
        default_temperature=0.2,
        default_max_tokens=2048,
        base_url="https://openrouter.ai/api/v1",
        secret_ref=env_secret_ref("LLM_OPENROUTER_API_KEY"),
        kind="embedding",
        dimensions=2048,
    ),
)
