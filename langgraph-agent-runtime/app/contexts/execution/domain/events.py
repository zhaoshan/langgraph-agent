"""执行事件：EngineEvent（引擎产出的原始事件）与 RunEvent（统一信封）。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class EngineEvent:
    type: str
    data: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class RunEvent:
    seq: int
    ts: str
    run_id: str
    thread_id: str
    type: str
    data: dict[str, Any] = field(default_factory=dict)

    def envelope(self) -> dict[str, Any]:
        return {
            "seq": self.seq,
            "ts": self.ts,
            "run_id": self.run_id,
            "thread_id": self.thread_id,
            "type": self.type,
            "data": self.data,
        }
