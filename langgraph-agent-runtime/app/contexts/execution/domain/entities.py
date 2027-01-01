"""Execution 领域实体：GraphInstance / Thread / Run / 状态机。"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class RunStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    ERROR = "error"
    INTERRUPTED = "interrupted"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"


class ThreadStatus(StrEnum):
    ACTIVE = "active"
    CLOSED = "closed"


@dataclass
class GraphInstance:
    """已编译的 Agent 实例（graph 为不透明对象，domain 不感知 LangGraph 类型）。"""

    instance_id: str
    agent_id: str
    version: str
    mode: str  # draft | published
    spec_hash: str
    compiler_version: str
    graph: Any
    mermaid: str = ""
    findings: list[dict[str, Any]] = field(default_factory=list)
    loaded_at: str = ""
    recursion_limit: int | None = None


@dataclass
class Thread:
    thread_id: str
    agent_id: str
    agent_version: str
    mode: str
    instance_id: str
    status: str = ThreadStatus.ACTIVE.value
    user_id: str = ""
    tenant_id: str = ""
    channel: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: str = ""
    updated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "thread_id": self.thread_id,
            "agent_id": self.agent_id,
            "agent_version": self.agent_version,
            "mode": self.mode,
            "instance_id": self.instance_id,
            "status": self.status,
            "user_id": self.user_id,
            "tenant_id": self.tenant_id,
            "channel": self.channel,
            "metadata": self.metadata,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


@dataclass
class Run:
    run_id: str
    thread_id: str
    instance_id: str
    status: str = RunStatus.PENDING.value
    input: Any = None
    output: Any = None
    error: dict[str, Any] | None = None
    interrupts: list[dict[str, Any]] = field(default_factory=list)
    trace_id: str = ""
    usage: dict[str, Any] = field(default_factory=dict)
    created_at: str = ""
    started_at: str | None = None
    finished_at: str | None = None

    def transition(self, new_status: RunStatus) -> None:
        current = RunStatus(self.status)
        allowed = {
            RunStatus.PENDING: {RunStatus.RUNNING, RunStatus.CANCELLED, RunStatus.ERROR},
            RunStatus.RUNNING: {
                RunStatus.SUCCESS,
                RunStatus.ERROR,
                RunStatus.INTERRUPTED,
                RunStatus.TIMEOUT,
                RunStatus.CANCELLED,
            },
        }
        if new_status not in allowed.get(current, set()):
            raise ValueError(f"illegal run transition: {current.value} -> {new_status.value}")
        self.status = new_status.value

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "thread_id": self.thread_id,
            "instance_id": self.instance_id,
            "status": self.status,
            "input": self.input,
            "output": self.output,
            "error": self.error,
            "interrupts": self.interrupts,
            "trace_id": self.trace_id,
            "usage": self.usage,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
        }
