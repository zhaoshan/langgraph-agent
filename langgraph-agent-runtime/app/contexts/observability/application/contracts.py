"""Observability 对外契约：TraceSummary + TracerPort（其它 context 只依赖本模块）。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class TraceSummary:
    run_id: str
    thread_id: str
    agent_id: str
    agent_version: str
    mode: str
    channel: str = ""
    tenant_id: str = ""
    user_id: str = ""
    node_path: list[str] = field(default_factory=list)
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    interrupts: int = 0
    model_calls: int = 0
    token_usage: dict[str, int] = field(default_factory=dict)
    latency_ms: float = 0.0
    degraded: bool = False
    empty_reply: bool = False
    trace_id: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "thread_id": self.thread_id,
            "agent_id": self.agent_id,
            "agent_version": self.agent_version,
            "mode": self.mode,
            "channel": self.channel,
            "tenant_id": self.tenant_id,
            "user_id": self.user_id,
            "node_path": self.node_path,
            "tool_calls": self.tool_calls,
            "interrupts": self.interrupts,
            "model_calls": self.model_calls,
            "token_usage": self.token_usage,
            "latency_ms": self.latency_ms,
            "degraded": self.degraded,
            "empty_reply": self.empty_reply,
            "trace_id": self.trace_id,
        }


class TracerPort(Protocol):
    def run_config(
        self,
        *,
        run_id: str,
        thread_id: str,
        agent_id: str,
        agent_version: str,
        mode: str,
        channel: str = "",
        tenant_id: str = "",
        user_id: str = "",
    ) -> dict[str, Any]: ...

    def record_summary(self, summary: TraceSummary) -> None: ...
