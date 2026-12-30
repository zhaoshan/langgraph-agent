"""Authoring 领域实体。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class AgentRecord:
    agent_id: str
    name: str = ""
    description: str = ""
    tags: list[str] = field(default_factory=list)
    created_at: str = ""
    updated_at: str = ""
    published_version: str | None = None
    published_spec_id: str | None = None
    published_at: str | None = None
    draft_spec_hash: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "agent_id": self.agent_id,
            "name": self.name,
            "description": self.description,
            "tags": self.tags,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "published_version": self.published_version,
            "published_spec_id": self.published_spec_id,
            "published_at": self.published_at,
            "draft_spec_hash": self.draft_spec_hash,
        }


@dataclass
class SpecRecord:
    spec_id: str
    agent_id: str
    version: str
    status: str  # draft | published | archived
    spec: dict[str, Any]
    spec_hash: str
    compiler_version: str = ""
    validation: dict[str, Any] = field(default_factory=dict)
    created_by: str = ""
    created_at: str = ""
    updated_at: str = ""

    def to_summary(self) -> dict[str, Any]:
        return {
            "spec_id": self.spec_id,
            "agent_id": self.agent_id,
            "version": self.version,
            "status": self.status,
            "spec_hash": self.spec_hash,
            "compiler_version": self.compiler_version,
            "created_by": self.created_by,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }
