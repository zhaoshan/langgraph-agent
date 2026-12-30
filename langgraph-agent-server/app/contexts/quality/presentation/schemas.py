"""Quality（评测预留）API 请求 schema。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class _Req(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateDatasetRequest(_Req):
    agent_id: str = ""
    name: str
    description: str = ""
    schema_: dict[str, Any] = Field(default_factory=dict, alias="schema")


class AddItemRequest(_Req):
    input: Any = {}
    expected_output: Any = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    source_trace_id: str = ""


class CreateExperimentRequest(_Req):
    dataset_id: str
    agent_id: str
    agent_version: str | None = None
    config: dict[str, Any] = Field(default_factory=dict)
