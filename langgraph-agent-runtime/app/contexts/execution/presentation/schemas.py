"""Execution internal API 请求 schema（extra=forbid，防未知字段）。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class _Req(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LoadAgentRequest(_Req):
    spec: dict[str, Any]
    mode: str | None = None


class ThreadCreateRequest(_Req):
    agent_id: str
    version: str | None = None
    mode: str = "published"
    user_id: str = ""
    tenant_id: str = ""
    channel: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)


class RunRequest(_Req):
    input: Any = None
    stream: bool = True
    context: dict[str, Any] | None = None


class ResumeRequest(_Req):
    resume: Any = None
    stream: bool = True
    context: dict[str, Any] | None = None


class ForkRequest(_Req):
    checkpoint_id: str | None = None
    update: dict[str, Any] = Field(default_factory=dict)
    as_node: str | None = None
