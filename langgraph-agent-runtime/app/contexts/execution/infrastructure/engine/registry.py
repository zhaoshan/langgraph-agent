"""GraphRegistry：{agent_id}@{version} / @draft 实例注册、按需编译、single-flight、容量上限。"""

from __future__ import annotations

import asyncio
from typing import Any

from app.contexts.compilation.application.contracts import CompileFailedError
from app.contexts.execution.domain.entities import GraphInstance
from app.contexts.execution.domain.errors import InstanceCapacityError, InstanceNotFoundError
from app.shared.clock import utc_now_iso
from app.shared.logging import log_info, log_warning


class GraphRegistry:
    def __init__(
        self,
        compiler_facade: Any,
        *,
        model_factory: Any,
        tool_runner: Any,
        retriever_port: Any,
        checkpointer: Any = None,
        store: Any = None,
        max_instances: int = 50,
    ) -> None:
        self._compiler = compiler_facade
        self._model_factory = model_factory
        self._tool_runner = tool_runner
        self._retriever_port = retriever_port
        self._checkpointer = checkpointer
        self._store = store
        self._max_instances = max_instances
        self._instances: dict[str, GraphInstance] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    @staticmethod
    def instance_id_for(agent_id: str, version: str, mode: str) -> str:
        return f"{agent_id}@{'draft' if mode == 'draft' else version}"

    def _lock_for(self, key: str) -> asyncio.Lock:
        lock = self._locks.get(key)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[key] = lock
        return lock

    async def load(self, *, agent_id: str, version: str, spec: dict[str, Any], mode: str = "published") -> GraphInstance:
        instance_id = self.instance_id_for(agent_id, version, mode)
        async with self._lock_for(instance_id):
            if instance_id not in self._instances and len(self._instances) >= self._max_instances:
                raise InstanceCapacityError(
                    f"已加载实例数达到容量上限（{self._max_instances}）", details={"instance_id": instance_id}
                )
            outcome = self._compiler.compile_spec(
                spec,
                model_factory=self._model_factory,
                tool_runner=self._tool_runner,
                retriever_port=self._retriever_port,
                checkpointer=self._checkpointer,
                store=self._store,
            )
            if not outcome.ok:
                log_warning("registry", "compile failed", instance=instance_id, errors=len(outcome.errors))
                raise CompileFailedError(
                    f"AgentSpec 编译失败（{len(outcome.errors)} 个 error）", findings=outcome.findings
                )
            graph_cfg = spec.get("graph") if isinstance(spec, dict) else {}
            runtime_cfg = spec.get("runtime") if isinstance(spec, dict) else {}
            raw_limit = graph_cfg.get("recursion_limit") if isinstance(graph_cfg, dict) else None
            if raw_limit is None and isinstance(runtime_cfg, dict):
                raw_limit = runtime_cfg.get("recursion_limit")
            try:
                recursion_limit = int(raw_limit) if raw_limit is not None and int(raw_limit) > 0 else None
            except (TypeError, ValueError):
                recursion_limit = None
            instance = GraphInstance(
                instance_id=instance_id,
                agent_id=agent_id,
                version="draft" if mode == "draft" else version,
                mode=mode,
                spec_hash=outcome.spec_hash,
                compiler_version=outcome.compiler_version,
                graph=outcome.graph,
                mermaid=outcome.mermaid,
                findings=outcome.findings,
                loaded_at=utc_now_iso(),
                recursion_limit=recursion_limit,
            )
            self._instances[instance_id] = instance
            log_info(
                "registry",
                "instance loaded",
                instance=instance_id,
                spec_hash=outcome.spec_hash[:12],
                cached=bool(outcome.graph is not None),
            )
            return instance

    async def get(self, instance_id: str) -> GraphInstance:
        instance = self._instances.get(instance_id)
        if instance is None:
            raise InstanceNotFoundError(f"Agent 实例不存在: {instance_id}")
        return instance

    async def get_by_agent(self, agent_id: str, version: str | None = None, mode: str = "published") -> GraphInstance:
        if mode == "draft":
            return await self.get(self.instance_id_for(agent_id, "draft", "draft"))
        if version:
            return await self.get(self.instance_id_for(agent_id, version, mode))
        candidates = [
            inst for inst in self._instances.values() if inst.agent_id == agent_id and inst.mode == mode
        ]
        if not candidates:
            raise InstanceNotFoundError(f"未加载该 Agent 的实例: {agent_id}（mode={mode}）")
        candidates.sort(key=lambda i: i.loaded_at)
        return candidates[-1]

    def list_instances(self) -> list[GraphInstance]:
        return list(self._instances.values())

    async def unload(self, agent_id: str, version: str) -> bool:
        key = f"{agent_id}@{'draft' if version == 'draft' else version}"
        async with self._lock_for(key):
            return self._instances.pop(key, None) is not None
