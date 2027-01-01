"""Runtime 应用服务：异步编排 thread/run/interrupt/resume/state/history/fork 与观测摘要。"""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator
from contextlib import suppress
from typing import Any

from app.contexts.execution.application.ports import (
    GraphEnginePort,
    GraphRegistryPort,
    RuntimeRepositoryPort,
)
from app.contexts.execution.application.run_locker import ThreadRunLocker
from app.contexts.execution.domain.entities import GraphInstance, Run, RunStatus, Thread
from app.contexts.execution.domain.errors import (
    InterruptNotPendingError,
    RunNotFoundError,
    ThreadNotFoundError,
)
from app.contexts.execution.domain.events import RunEvent
from app.contexts.observability.application.contracts import TraceSummary
from app.shared.clock import utc_now_iso
from app.shared.ids import new_id
from app.shared.logging import log_error, log_info


class RuntimeService:
    def __init__(
        self,
        *,
        registry: GraphRegistryPort,
        engine: GraphEnginePort,
        repo: RuntimeRepositoryPort,
        tracer: Any,
        locker: ThreadRunLocker | None = None,
        default_recursion_limit: int = 25,
    ) -> None:
        self._registry = registry
        self._engine = engine
        self._repo = repo
        self._tracer = tracer
        self._locker = locker or ThreadRunLocker()
        self._default_recursion_limit = default_recursion_limit
        self._cancels: dict[str, asyncio.Event] = {}

    # ------------------------------------------------------------ agents / instances
    async def load_agent(self, *, agent_id: str, version: str, spec: dict[str, Any], mode: str = "published") -> dict[str, Any]:
        instance = await self._registry.load(agent_id=agent_id, version=version, spec=spec, mode=mode)
        return self._instance_dict(instance)

    def list_instances(self) -> list[dict[str, Any]]:
        return [self._instance_dict(i) for i in self._registry.list_instances()]

    async def unload_agent(self, agent_id: str, version: str) -> dict[str, Any]:
        removed = await self._registry.unload(agent_id, version)
        return {"unloaded": removed, "agent_id": agent_id, "version": version}

    # ------------------------------------------------------------ threads
    async def create_thread(
        self,
        *,
        agent_id: str,
        version: str | None = None,
        mode: str = "published",
        user_id: str = "",
        tenant_id: str = "",
        channel: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        instance = await self._registry.get_by_agent(agent_id, version=version, mode=mode)
        now = utc_now_iso()
        thread = Thread(
            thread_id=new_id("thr"),
            agent_id=agent_id,
            agent_version=instance.version,
            mode=instance.mode,
            instance_id=instance.instance_id,
            user_id=user_id,
            tenant_id=tenant_id,
            channel=channel,
            metadata=metadata or {},
            created_at=now,
            updated_at=now,
        )
        await self._repo.save_thread(thread)
        log_info("execution", "thread created", trace_id=thread.thread_id, agent=agent_id, instance=instance.instance_id)
        return thread.to_dict()

    async def get_thread(self, thread_id: str) -> dict[str, Any]:
        thread = await self._get_thread_entity(thread_id)
        return thread.to_dict()

    async def list_threads(self) -> list[dict[str, Any]]:
        threads = await self._repo.list_threads()
        return [t.to_dict() for t in threads]

    # ------------------------------------------------------------ runs
    async def create_run(self, thread_id: str, input_state: Any) -> dict[str, Any]:
        thread = await self._get_thread_entity(thread_id)
        now = utc_now_iso()
        run = Run(
            run_id=new_id("run"),
            thread_id=thread.thread_id,
            instance_id=thread.instance_id,
            status=RunStatus.PENDING.value,
            input=input_state,
            created_at=now,
        )
        await self._repo.save_run(run)
        return run.to_dict()

    async def resume_run(self, original_run_id: str, resume_value: Any) -> dict[str, Any]:
        original = await self._get_run_entity(original_run_id)
        if original.status != RunStatus.INTERRUPTED.value:
            raise InterruptNotPendingError("该 run 未处于 interrupted 状态，无法恢复")
        thread = await self._get_thread_entity(original.thread_id)
        now = utc_now_iso()
        run = Run(
            run_id=new_id("run"),
            thread_id=thread.thread_id,
            instance_id=thread.instance_id,
            status=RunStatus.PENDING.value,
            input={"resume": resume_value},
            created_at=now,
        )
        await self._repo.save_run(run)
        return run.to_dict()

    async def get_run(self, run_id: str) -> dict[str, Any]:
        run = await self._get_run_entity(run_id)
        return run.to_dict()

    async def list_runs(self, thread_id: str | None = None) -> list[dict[str, Any]]:
        runs = await self._repo.list_runs(thread_id)
        return [r.to_dict() for r in runs]

    async def cancel_run(self, run_id: str) -> dict[str, Any]:
        run = await self._get_run_entity(run_id)
        event = self._cancels.get(run_id)
        if event is not None:
            event.set()
        return run.to_dict()

    async def stream_events(
        self,
        run_id: str,
        stream_input: Any,
        *,
        context: dict[str, Any] | None = None,
    ) -> AsyncIterator[RunEvent]:
        run = await self._get_run_entity(run_id)
        thread = await self._get_thread_entity(run.thread_id)
        instance = await self._registry.get(thread.instance_id)

        seq = 0

        def mk_event(etype: str, data: dict[str, Any]) -> RunEvent:
            nonlocal seq
            seq += 1
            return RunEvent(seq=seq, ts=utc_now_iso(), run_id=run.run_id, thread_id=thread.thread_id, type=etype, data=data)

        cancel_event = asyncio.Event()
        self._cancels[run.run_id] = cancel_event

        yield mk_event(
            "run.created",
            {
                "run_id": run.run_id,
                "thread_id": thread.thread_id,
                "instance_id": instance.instance_id,
                "agent_id": instance.agent_id,
                "agent_version": instance.version,
                "mode": instance.mode,
                "status": RunStatus.PENDING.value,
            },
        )

        node_path: list[str] = []
        tool_calls: list[dict[str, Any]] = []
        token_usage = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
        interrupts: list[dict[str, Any]] = []
        model_calls = 0
        cancelled = False
        started = time.monotonic()

        try:
            async with self._locker.lock(thread.thread_id):
                if cancel_event.is_set():
                    cancelled = True
                else:
                    run.transition(RunStatus.RUNNING)
                    run.started_at = utc_now_iso()
                    await self._repo.save_run(run)
                    started = time.monotonic()
                    yield mk_event("run.status", {"status": RunStatus.RUNNING.value})

                    trace_config = self._tracer.run_config(
                        run_id=run.run_id,
                        thread_id=thread.thread_id,
                        agent_id=instance.agent_id,
                        agent_version=instance.version,
                        mode=instance.mode,
                        channel=thread.channel,
                        tenant_id=thread.tenant_id,
                        user_id=thread.user_id,
                    )
                    gen = self._engine.astream_run(
                        instance,
                        thread_id=thread.thread_id,
                        run_id=run.run_id,
                        stream_input=stream_input,
                        context=context,
                        trace_config=trace_config,
                        recursion_limit=instance.recursion_limit or self._default_recursion_limit,
                    )
                    try:
                        async for ev in gen:
                            if cancel_event.is_set():
                                cancelled = True
                                break
                            if ev.type == "node.start":
                                node = ev.data.get("node")
                                if node:
                                    node_path.append(str(node))
                            elif ev.type == "message.delta":
                                usage = ev.data.get("usage")
                                if isinstance(usage, dict):
                                    for key in ("input_tokens", "output_tokens", "total_tokens"):
                                        token_usage[key] += int(usage.get(key, 0) or 0)
                                    model_calls += 1
                            elif ev.type == "interrupt.requested":
                                interrupts.append(dict(ev.data))
                            yield mk_event(ev.type, ev.data)
                    finally:
                        aclose = getattr(gen, "aclose", None)
                        if aclose is not None:
                            await aclose()

                if cancelled:
                    if run.status == RunStatus.PENDING.value:
                        run.transition(RunStatus.CANCELLED)
                    else:
                        run.transition(RunStatus.CANCELLED)
                    run.finished_at = utc_now_iso()
                    await self._repo.save_run(run)
                    yield mk_event("run.cancelled", {"status": RunStatus.CANCELLED.value})
                elif interrupts:
                    run.interrupts = interrupts
                    run.usage = token_usage
                    run.transition(RunStatus.INTERRUPTED)
                    run.finished_at = utc_now_iso()
                    try:
                        snapshot = await self._engine.get_state(instance, thread.thread_id)
                        run.output = snapshot.get("values")
                    except Exception:  # noqa: BLE001 - 快照读取失败不影响中断响应
                        run.output = None
                    await self._repo.save_run(run)
                    latency_ms = (time.monotonic() - started) * 1000
                    self._tracer.record_summary(
                        TraceSummary(
                            run_id=run.run_id,
                            thread_id=thread.thread_id,
                            agent_id=instance.agent_id,
                            agent_version=instance.version,
                            mode=instance.mode,
                            channel=thread.channel,
                            tenant_id=thread.tenant_id,
                            user_id=thread.user_id,
                            node_path=node_path,
                            tool_calls=tool_calls,
                            interrupts=len(interrupts),
                            model_calls=model_calls,
                            token_usage=token_usage,
                            latency_ms=latency_ms,
                            empty_reply=False,
                            trace_id=run.run_id,
                        )
                    )
                    self._flush_tracer()
                    yield mk_event(
                        "run.status",
                        {
                            "status": RunStatus.INTERRUPTED.value,
                            "interrupt_ids": [str(i.get("interrupt_id", "")) for i in interrupts],
                        },
                    )
                else:
                    snapshot = await self._engine.get_state(instance, thread.thread_id)
                    run.output = snapshot.get("values")
                    run.usage = token_usage
                    run.transition(RunStatus.SUCCESS)
                    run.finished_at = utc_now_iso()
                    await self._repo.save_run(run)
                    latency_ms = (time.monotonic() - started) * 1000
                    summary = TraceSummary(
                        run_id=run.run_id,
                        thread_id=thread.thread_id,
                        agent_id=instance.agent_id,
                        agent_version=instance.version,
                        mode=instance.mode,
                        channel=thread.channel,
                        tenant_id=thread.tenant_id,
                        user_id=thread.user_id,
                        node_path=node_path,
                        tool_calls=tool_calls,
                        interrupts=0,
                        model_calls=model_calls,
                        token_usage=token_usage,
                        latency_ms=latency_ms,
                        empty_reply=self._is_empty_reply(run.output),
                        trace_id=run.run_id,
                    )
                    self._tracer.record_summary(summary)
                    self._flush_tracer()
                    yield mk_event(
                        "run.completed",
                        {
                            "status": RunStatus.SUCCESS.value,
                            "output": run.output,
                            "usage": token_usage,
                            "latency_ms": round(latency_ms, 1),
                            "node_path": node_path,
                            "trace": summary.to_dict(),
                        },
                    )
        except Exception as exc:  # noqa: BLE001 - 运行异常转为 run.error 事件
            try:
                run.transition(RunStatus.ERROR)
            except ValueError:
                run.status = RunStatus.ERROR.value
            run.error = {"code": getattr(exc, "code", "RUN_EXECUTION_FAILED"), "message": str(exc)[:500]}
            run.finished_at = utc_now_iso()
            await self._repo.save_run(run)
            log_error("run-worker", "run failed", trace_id=run.run_id, error=type(exc).__name__, detail=str(exc)[:300])
            yield mk_event("run.error", run.error)
        finally:
            self._cancels.pop(run.run_id, None)

    # ------------------------------------------------------------ state / history / fork
    async def get_state(self, thread_id: str) -> dict[str, Any]:
        thread = await self._get_thread_entity(thread_id)
        instance = await self._registry.get(thread.instance_id)
        return await self._engine.get_state(instance, thread.thread_id)

    async def get_history(self, thread_id: str, limit: int = 20) -> list[dict[str, Any]]:
        thread = await self._get_thread_entity(thread_id)
        instance = await self._registry.get(thread.instance_id)
        return await self._engine.get_state_history(instance, thread.thread_id, limit)

    async def fork_thread(
        self,
        thread_id: str,
        *,
        checkpoint_id: str | None,
        update: dict[str, Any],
        as_node: str | None = None,
    ) -> dict[str, Any]:
        thread = await self._get_thread_entity(thread_id)
        instance = await self._registry.get(thread.instance_id)
        snapshot = await self._engine.update_state(
            instance,
            thread.thread_id,
            checkpoint_id=checkpoint_id,
            values=update,
            as_node=as_node,
        )
        log_info("execution", "thread forked", trace_id=thread.thread_id, checkpoint=checkpoint_id or "")
        return snapshot

    # ------------------------------------------------------------ helpers
    async def _get_thread_entity(self, thread_id: str) -> Thread:
        thread = await self._repo.get_thread(thread_id)
        if thread is None:
            raise ThreadNotFoundError(f"thread 不存在: {thread_id}")
        return thread

    async def _get_run_entity(self, run_id: str) -> Run:
        run = await self._repo.get_run(run_id)
        if run is None:
            raise RunNotFoundError(f"run 不存在: {run_id}")
        return run

    @staticmethod
    def _instance_dict(instance: GraphInstance) -> dict[str, Any]:
        return {
            "instance_id": instance.instance_id,
            "agent_id": instance.agent_id,
            "version": instance.version,
            "mode": instance.mode,
            "spec_hash": instance.spec_hash,
            "compiler_version": instance.compiler_version,
            "mermaid": instance.mermaid,
            "findings": instance.findings,
            "loaded_at": instance.loaded_at,
            "recursion_limit": instance.recursion_limit,
        }

    def _flush_tracer(self) -> None:
        flush = getattr(self._tracer, "flush", None)
        if callable(flush):
            with suppress(Exception):
                flush()

    @staticmethod
    def _is_empty_reply(output: Any) -> bool:
        if not isinstance(output, dict):
            return True
        messages = output.get("messages")
        if not isinstance(messages, list):
            return True
        for msg in messages:
            if isinstance(msg, dict) and msg.get("role") == "assistant" and str(msg.get("content") or "").strip():
                return False
        return True
