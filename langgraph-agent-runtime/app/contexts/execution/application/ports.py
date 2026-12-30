"""Execution 应用层端口（Protocol）。"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any, Protocol

from app.contexts.execution.domain.entities import GraphInstance, Run, Thread
from app.contexts.execution.domain.events import EngineEvent


class GraphRegistryPort(Protocol):
    async def load(self, *, agent_id: str, version: str, spec: dict[str, Any], mode: str = "published") -> GraphInstance: ...
    async def get(self, instance_id: str) -> GraphInstance: ...
    async def get_by_agent(self, agent_id: str, version: str | None = None, mode: str = "published") -> GraphInstance: ...
    def list_instances(self) -> list[GraphInstance]: ...
    async def unload(self, agent_id: str, version: str) -> bool: ...


class GraphEnginePort(Protocol):
    def astream_run(
        self,
        instance: GraphInstance,
        *,
        thread_id: str,
        run_id: str,
        stream_input: Any,
        context: dict[str, Any] | None = None,
        trace_config: dict[str, Any] | None = None,
        recursion_limit: int | None = None,
    ) -> AsyncIterator[EngineEvent]: ...

    async def get_state(self, instance: GraphInstance, thread_id: str) -> dict[str, Any]: ...
    async def get_state_history(self, instance: GraphInstance, thread_id: str, limit: int = 20) -> list[dict[str, Any]]: ...
    async def update_state(
        self,
        instance: GraphInstance,
        thread_id: str,
        *,
        checkpoint_id: str | None = None,
        values: dict[str, Any],
        as_node: str | None = None,
    ) -> dict[str, Any]: ...


class RuntimeRepositoryPort(Protocol):
    async def save_thread(self, thread: Thread) -> None: ...
    async def get_thread(self, thread_id: str) -> Thread | None: ...
    async def list_threads(self) -> list[Thread]: ...
    async def save_run(self, run: Run) -> None: ...
    async def get_run(self, run_id: str) -> Run | None: ...
    async def list_runs(self, thread_id: str | None = None) -> list[Run]: ...
