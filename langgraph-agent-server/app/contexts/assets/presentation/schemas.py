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
    type: str = "http"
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


class CreateCollectionRequest(_Req):
    collection_id: str = Field(default="", max_length=64)
    name: str = Field(min_length=1, max_length=128)
    description: str = Field(default="", max_length=1000)
    metadata: dict[str, Any] = Field(default_factory=dict)


class AddDocumentRequest(_Req):
    title: str = Field(default="", max_length=200)
    content: str = Field(min_length=1, max_length=2_000_000)
    metadata: dict[str, Any] = Field(default_factory=dict)


class SearchKnowledgeRequest(_Req):
    query: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=50)
    min_score: float = Field(default=0.0, ge=-1.0, le=1.0)


class CreateMcpServerRequest(_Req):
    id: str = Field(default="", max_length=64)
    name: str = Field(default="", max_length=128)
    description: str = Field(default="", max_length=1000)
    transport: str = "http"
    url: str = Field(default="", max_length=500)
    command: str = Field(default="", max_length=200)
    args: list[str] = Field(default_factory=list)
    auth_ref: str = Field(default="", max_length=200)
    tools_allowlist: list[str] = Field(default_factory=list)
    enabled: bool = True


class UpdateMcpServerRequest(_Req):
    name: str | None = Field(default=None, max_length=128)
    description: str | None = Field(default=None, max_length=1000)
    transport: str | None = None
    url: str | None = Field(default=None, max_length=500)
    command: str | None = Field(default=None, max_length=200)
    args: list[str] | None = None
    auth_ref: str | None = Field(default=None, max_length=200)
    tools_allowlist: list[str] | None = None
    enabled: bool | None = None


class CreateSkillRequest(_Req):
    id: str = Field(default="", max_length=64)
    name: str = Field(default="", max_length=128)
    description: str = Field(default="", max_length=1000)
    mode: str = "llm"
    prompt: str = Field(default="", max_length=20000)
    script: str = Field(default="", max_length=50000)
    input_schema: dict[str, Any] = Field(default_factory=dict)
    output_contract: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = True


class UpdateSkillRequest(_Req):
    name: str | None = Field(default=None, max_length=128)
    description: str | None = Field(default=None, max_length=1000)
    mode: str | None = None
    prompt: str | None = Field(default=None, max_length=20000)
    script: str | None = Field(default=None, max_length=50000)
    input_schema: dict[str, Any] | None = None
    output_contract: dict[str, Any] | None = None
    enabled: bool | None = None
