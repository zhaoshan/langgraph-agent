"""Compilation internal API 请求 schema。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict


class _Req(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SpecRequest(_Req):
    spec: dict[str, Any]
