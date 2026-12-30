"""Execution（BFF）领域实体：会话台账（user_sessions）与 run 台账（session_runs）。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

VALID_SOURCES = {"manual", "simulate", "auto_sim", "eval", "online"}


@dataclass
class Session:
    session_id: str
    thread_id: str
    agent_id: str
    agent_version: str
    mode: str
    user_id: str = ""
    tenant_id: str = ""
    channel: str = "web"
    source: str = "manual"
    status: str = "active"
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: str = ""
    updated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "thread_id": self.thread_id,
            "agent_id": self.agent_id,
            "agent_version": self.agent_version,
            "mode": self.mode,
            "user_id": self.user_id,
            "tenant_id": self.tenant_id,
            "channel": self.channel,
            "source": self.source,
            "status": self.status,
            "metadata": self.metadata,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


@dataclass
class SessionRun:
    run_id: str
    thread_id: str
    session_id: str
    status: str = "pending"
    input: Any = None
    output: Any = None
    interrupts: list[dict[str, Any]] = field(default_factory=list)
    usage: dict[str, Any] = field(default_factory=dict)
    error: dict[str, Any] | None = None
    trace: dict[str, Any] = field(default_factory=dict)
    created_at: str = ""
    updated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "thread_id": self.thread_id,
            "session_id": self.session_id,
            "status": self.status,
            "input": self.input,
            "output": self.output,
            "interrupts": self.interrupts,
            "usage": self.usage,
            "error": self.error,
            "trace": self.trace,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }
