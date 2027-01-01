"""Platform API 请求 schema。"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class _Req(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateSupportedModelRequest(_Req):
    id: str = ""
    provider: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=128)
    label: str = Field(default="", max_length=128)
    description: str = Field(default="", max_length=500)
    default_temperature: float = Field(default=0.2, ge=0, le=2)
    default_max_tokens: int = Field(default=2048, ge=1, le=128000)
    enabled: bool = True
    base_url: str = Field(default="", max_length=500)
    secret_ref: str = Field(default="", max_length=200)
    kind: str = "chat"
    dimensions: int | None = Field(default=None, ge=1, le=16384)


class UpdateSupportedModelRequest(_Req):
    provider: str | None = Field(default=None, min_length=1, max_length=64)
    name: str | None = Field(default=None, min_length=1, max_length=128)
    label: str | None = Field(default=None, max_length=128)
    description: str | None = Field(default=None, max_length=500)
    default_temperature: float | None = Field(default=None, ge=0, le=2)
    default_max_tokens: int | None = Field(default=None, ge=1, le=128000)
    enabled: bool | None = None
    base_url: str | None = Field(default=None, max_length=500)
    secret_ref: str | None = Field(default=None, max_length=200)
    kind: str | None = None
    dimensions: int | None = Field(default=None, ge=1, le=16384)
