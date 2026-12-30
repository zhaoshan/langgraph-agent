"""Authoring API 请求 schema（extra=forbid）。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class _Req(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateAgentRequest(_Req):
    name: str = ""
    description: str = ""
    tags: list[str] = Field(default_factory=list)
    spec: dict[str, Any] | None = None


class SaveSpecRequest(_Req):
    spec: dict[str, Any]
    base_spec_hash: str | None = None


class PublishRequest(_Req):
    version: str | None = None
    note: str | None = None


class RollbackRequest(_Req):
    version: str


class LayoutRequest(_Req):
    layout: dict[str, Any] = Field(default_factory=dict)
