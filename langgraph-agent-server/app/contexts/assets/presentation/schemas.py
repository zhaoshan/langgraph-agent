"""Assets 工具注册表 API 请求 schema。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class _Req(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateToolRequest(_Req):
    id: str = Field(default="", max_length=64)
    name: str = Field(default="", max_length=128)
    description: str = Field(default="", max_length=1000)
    type: str = "builtin"
    config: dict[str, Any] = Field(default_factory=dict)
    input_schema: dict[str, Any] = Field(default_factory=dict)
    timeout_seconds: float | None = Field(default=None, gt=0, le=300)
    retry: dict[str, Any] | None = None
    consequential: bool = False
    approval_required: bool = False
    enabled: bool = True


class UpdateToolRequest(_Req):
    name: str | None = Field(default=None, max_length=128)
    description: str | None = Field(default=None, max_length=1000)
    type: str | None = None
    config: dict[str, Any] | None = None
    input_schema: dict[str, Any] | None = None
    timeout_seconds: float | None = Field(default=None, gt=0, le=300)
    retry: dict[str, Any] | None = None
    consequential: bool | None = None
    approval_required: bool | None = None
    enabled: bool | None = None
