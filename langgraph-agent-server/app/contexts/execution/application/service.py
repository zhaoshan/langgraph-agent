"""Execution（BFF）应用服务：会话创建（含草稿/发布版本加载）、SSE 代理与台账、恢复/分支/状态代理。"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from app.contexts.execution.application.ports import (
    AgentCatalogPort,
    ExecutionRepositoryPort,
    RuntimeClientPort,
)
from app.contexts.execution.domain.entities import VALID_SOURCES, Session, SessionRun
from app.contexts.execution.domain.errors import (
    AgentNotAvailableError,
    AgentNotPublishedError,
    InvalidSourceError,
    RunNotFoundError,
    SessionNotFoundError,
    VersionNotFoundError,
)
from app.shared.authz import AuthContext
from app.shared.clock import utc_now_iso
from app.shared.ids import new_id
from app.shared.logging import log_info, log_warning


class ExecutionService:
    def __init__(
        self,
        *,
        runtime: RuntimeClientPort,
        repo: ExecutionRepositoryPort,
        catalog: AgentCatalogPort,
    ) -> None:
        self._runtime = runtime
        self._repo = repo
        self._catalog = catalog
        self._event_buffers: dict[str, list[dict[str, Any]]] = {}

    # ------------------------------------------------------------ sessions
    async def create_session(
        self,
        auth: AuthContext,
        *,
        agent_id: str,
        version: str | None = None,
        mode: str = "published",
        user_id: str = "",
        tenant_id: str = "",
        channel: str = "web",
        source: str = "manual",
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if mode not in {"draft", "published"}:
            raise InvalidSourceError("mode 必须为 draft 或 published")
        if source not in VALID_SOURCES:
            raise InvalidSourceError(f"不支持的 source: {source}")
        agent = await self._catalog.get_agent(agent_id)
        if agent is None:
            raise AgentNotAvailableError(f"Agent 不存在: {agent_id}")

        if mode == "draft":
            spec = await self._catalog.get_draft(agent_id)
            if spec is None:
                raise VersionNotFoundError(f"草稿不存在: {agent_id}")
            version_key = "draft"
            runtime_version = "draft"
        else:
            if version is None:
                pointer = await self._catalog.get_published_pointer(agent_id)
                if pointer is None:
                    raise AgentNotPublishedError(f"Agent 尚未发布: {agent_id}")
                version = str(pointer["version"])
            spec = await self._catalog.get_spec(agent_id, version)
            if spec is None:
                raise VersionNotFoundError(f"版本不存在: {agent_id}@{version}")
            version_key = version
            runtime_version = version

        # 确保 runtime 有对应实例（draft/@draft 或 published/version；重复 load 幂等）
        await self._runtime.load_agent(agent_id, runtime_version, spec, mode=mode)
        merged_metadata = {
            **(metadata or {}),
            "source": source,
            "tenant_id": tenant_id or auth.tenant_id,
            "user_id": user_id or auth.user_id,
        }
        thread = await self._runtime.create_thread(
            {
                "agent_id": agent_id,
                "version": runtime_version,
                "mode": mode,
                "user_id": user_id or auth.user_id,
                "tenant_id": tenant_id or auth.tenant_id,
                "channel": channel,
                "metadata": merged_metadata,
            }
        )
        now = utc_now_iso()
        session = Session(
            session_id=new_id("ses"),
            thread_id=str(thread["thread_id"]),
            agent_id=agent_id,
            agent_version=str(thread.get("agent_version") or version_key),
            mode=str(thread.get("mode") or mode),
            user_id=user_id or auth.user_id,
            tenant_id=tenant_id or auth.tenant_id,
            channel=channel,
            source=source,
            status="active",
            metadata=merged_metadata,
            created_at=now,
            updated_at=now,
        )
        await self._repo.save_session(session)
        log_info("execution", "session created", trace_id=session.thread_id, agent=agent_id, mode=mode, source=source)
        return session.to_dict()

    async def get_session(self, thread_id: str) -> dict[str, Any]:
        return (await self._session_entity(thread_id)).to_dict()

    async def list_sessions(self, agent_id: str | None = None) -> list[dict[str, Any]]:
        return [s.to_dict() for s in await self._repo.list_sessions(agent_id)]

    async def list_messages(self, thread_id: str) -> list[dict[str, Any]]:
        await self._session_entity(thread_id)
        return await self._repo.list_messages(thread_id)

    # ------------------------------------------------------------ runs (SSE proxy + ledger)
    async def stream_run(self, thread_id: str, payload: dict[str, Any]) -> AsyncIterator[dict[str, Any]]:
        session = await self._session_entity(thread_id)
        events: list[dict[str, Any]] = []
        async with self._runtime.stream_run(thread_id, payload) as stream:
            async for envelope in stream:
                events.append(envelope)
                self._buffer(envelope)
                yield envelope
        run_id = next((str(e.get("run_id")) for e in reversed(events) if e.get("run_id")), "")
        if run_id:
            await self._finalize_run(session, run_id, events)

    async def run_sync(self, thread_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        session = await self._session_entity(thread_id)
        result = await self._runtime.start_run(thread_id, payload)
        events = result.get("events") or []
        for envelope in events:
            self._buffer(envelope)
        run_dict = result.get("run") or {}
        if run_dict.get("run_id"):
            await self._save_run_dict(session, run_dict, events)
        return {"run": run_dict, "events": events}

    async def stream_resume(self, run_id: str, payload: dict[str, Any]) -> AsyncIterator[dict[str, Any]]:
        session = await self._session_for_run(run_id)
        events: list[dict[str, Any]] = []
        async with self._runtime.stream_resume(run_id, payload) as stream:
            async for envelope in stream:
                events.append(envelope)
                self._buffer(envelope)
                yield envelope
        new_run_id = next((str(e.get("run_id")) for e in reversed(events) if e.get("run_id")), "")
        if new_run_id:
            await self._finalize_run(session, new_run_id, events)

    async def resume_sync(self, run_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        session = await self._session_for_run(run_id)
        result = await self._runtime.resume_run(run_id, payload)
        events = result.get("events") or []
        for envelope in events:
            self._buffer(envelope)
        run_dict = result.get("run") or {}
        if run_dict.get("run_id"):
            await self._save_run_dict(session, run_dict, events)
        return {"run": run_dict, "events": events}

    async def replay_events(self, run_id: str, last_event_id: int = 0) -> list[dict[str, Any]]:
        buffered = self._event_buffers.get(run_id, [])
        if buffered:
            return [e for e in buffered if int(e.get("seq", 0)) > last_event_id]
        run = await self._repo.get_run(run_id)
        if run is None:
            try:
                rd = await self._runtime.get_run(run_id)
            except Exception as exc:  # noqa: BLE001 - 映射为 404
                raise RunNotFoundError(f"run 不存在: {run_id}") from exc
            return [
                {
                    "seq": 1,
                    "ts": utc_now_iso(),
                    "run_id": run_id,
                    "thread_id": rd.get("thread_id", ""),
                    "type": "run.status",
                    "data": {"status": rd.get("status", "unknown"), "replayed": True},
                }
            ]
        return [
            {
                "seq": 1,
                "ts": run.updated_at or utc_now_iso(),
                "run_id": run.run_id,
                "thread_id": run.thread_id,
                "type": "run.status",
                "data": {"status": run.status, "replayed": True},
            }
        ]

    async def get_run(self, run_id: str) -> dict[str, Any]:
        run = await self._repo.get_run(run_id)
        if run is not None:
            return run.to_dict()
        try:
            return await self._runtime.get_run(run_id)
        except Exception as exc:  # noqa: BLE001
            raise RunNotFoundError(f"run 不存在: {run_id}") from exc

    async def list_runs(self, thread_id: str) -> list[dict[str, Any]]:
        await self._session_entity(thread_id)
        return [r.to_dict() for r in await self._repo.list_runs(thread_id)]

    async def cancel_run(self, run_id: str) -> dict[str, Any]:
        return await self._runtime.cancel_run(run_id)

    # ------------------------------------------------------------ state / history / fork
    async def memory_items(self, namespace: str, query: str = "", limit: int = 20) -> dict[str, Any]:
        return await self._runtime.store_items(namespace=namespace, query=query, limit=limit)

    async def memory_delete(self, namespace: str, key: str) -> dict[str, Any]:
        return await self._runtime.store_delete(namespace=namespace, key=key)

    async def get_state(self, thread_id: str) -> dict[str, Any]:
        await self._session_entity(thread_id)
        return await self._runtime.get_state(thread_id)

    async def get_history(self, thread_id: str, limit: int = 20) -> dict[str, Any]:
        await self._session_entity(thread_id)
        return await self._runtime.get_history(thread_id, limit=limit)

    async def fork_thread(self, thread_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        await self._session_entity(thread_id)
        return await self._runtime.fork_thread(thread_id, payload)

    # ------------------------------------------------------------ internals
    async def _session_entity(self, thread_id: str) -> Session:
        session = await self._repo.get_session_by_thread(thread_id)
        if session is None:
            session = await self._repo.get_session(thread_id)
        if session is None:
            raise SessionNotFoundError(f"会话不存在: {thread_id}")
        return session

    async def _session_for_run(self, run_id: str) -> Session:
        run = await self._repo.get_run(run_id)
        if run is not None:
            session = await self._repo.get_session(run.session_id)
            if session is not None:
                return session
        # 回退：runtime 查询 thread_id 再映射 session
        try:
            rd = await self._runtime.get_run(run_id)
        except Exception as exc:  # noqa: BLE001
            raise RunNotFoundError(f"run 不存在: {run_id}") from exc
        thread_id = str(rd.get("thread_id", ""))
        if thread_id:
            return await self._session_entity(thread_id)
        raise RunNotFoundError(f"run 不存在: {run_id}")

    def _buffer(self, envelope: dict[str, Any]) -> None:
        run_id = str(envelope.get("run_id") or "")
        if run_id:
            self._event_buffers.setdefault(run_id, []).append(envelope)
            if len(self._event_buffers) > 500:  # 防止无限增长
                oldest = next(iter(self._event_buffers))
                if oldest != run_id:
                    self._event_buffers.pop(oldest, None)

    async def _finalize_run(self, session: Session, run_id: str, events: list[dict[str, Any]]) -> None:
        try:
            run_dict = await self._runtime.get_run(run_id)
        except Exception as exc:  # noqa: BLE001 - runtime run 查询失败时用事件兜底
            log_warning("execution", "fetch run failed; fallback to events", trace_id=run_id, error=type(exc).__name__)
            last = events[-1] if events else {}
            status = str((last.get("data") or {}).get("status") or "unknown")
            run_dict = {
                "run_id": run_id,
                "thread_id": session.thread_id,
                "instance_id": "",
                "status": status,
                "input": None,
                "output": None,
                "interrupts": [],
                "usage": {},
                "error": None,
                "trace_id": "",
                "created_at": utc_now_iso(),
            }
        await self._save_run_dict(session, run_dict, events)

    async def _save_run_dict(self, session: Session, run_dict: dict[str, Any], events: list[dict[str, Any]]) -> None:
        run_id = str(run_dict.get("run_id") or "")
        if not run_id:
            return
        trace: dict[str, Any] = {}
        for e in events:
            if e.get("type") == "run.completed":
                trace = (e.get("data") or {}).get("trace") or {}
        now = utc_now_iso()
        run = SessionRun(
            run_id=run_id,
            thread_id=session.thread_id,
            session_id=session.session_id,
            status=str(run_dict.get("status") or "unknown"),
            input=run_dict.get("input"),
            output=run_dict.get("output"),
            interrupts=list(run_dict.get("interrupts") or []),
            usage=dict(run_dict.get("usage") or {}),
            error=run_dict.get("error"),
            trace=trace,
            created_at=str(run_dict.get("created_at") or now),
            updated_at=now,
        )
        await self._repo.upsert_run(run)
        # 台账：把新产生的消息写入 session_messages（幂等：message_id + 唯一索引）
        output = run_dict.get("output")
        if isinstance(output, dict) and isinstance(output.get("messages"), list):
            await self._repo.append_messages(
                session_id=session.session_id,
                thread_id=session.thread_id,
                run_id=run_id,
                source=session.source,
                messages=output["messages"],
            )
        log_info(
            "execution",
            "run recorded",
            trace_id=run_id,
            thread=session.thread_id,
            status=run.status,
            source=session.source,
        )
