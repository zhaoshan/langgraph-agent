"""Execution（BFF）API：会话/run 代理、SSE 透传（旁路台账）、state/history/fork、消息台账。"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse

from app.contexts.execution.presentation.schemas import (
    CreateSessionRequest,
    ForkRequest,
    ResumeRequest,
    RunRequest,
)
from app.shared.authz import AuthContext, require
from app.shared.clock import utc_now_iso
from app.shared.errors import DomainError
from app.shared.sse import format_sse

router = APIRouter(prefix="/api/v1", tags=["execution"])

_SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}


def _svc(request: Request) -> Any:
    return request.app.state.container.execution


def _error_envelope(thread_id: str, exc: DomainError) -> dict[str, Any]:
    return {
        "seq": 0,
        "ts": utc_now_iso(),
        "run_id": "",
        "thread_id": thread_id,
        "type": "run.error",
        "data": {"code": exc.code, "message": exc.message},
    }


async def _sse_generator(service: Any, iterator: AsyncIterator[dict[str, Any]], thread_id: str) -> AsyncIterator[str]:
    try:
        async for envelope in iterator:
            yield format_sse(envelope)
    except DomainError as exc:
        yield format_sse(_error_envelope(thread_id, exc))


@router.post("/threads", status_code=201)
async def create_thread(
    body: CreateSessionRequest, request: Request, auth: AuthContext = Depends(require("thread:write"))
) -> dict[str, Any]:
    return await _svc(request).create_session(
        auth,
        agent_id=body.agent_id,
        version=body.version,
        mode=body.mode,
        user_id=body.user_id,
        tenant_id=body.tenant_id,
        channel=body.channel,
        source=body.source,
        metadata=body.metadata,
    )


@router.get("/threads")
async def list_threads(
    request: Request, agent_id: str | None = Query(default=None), _: AuthContext = Depends(require("thread:read"))
) -> dict[str, Any]:
    return {"threads": await _svc(request).list_sessions(agent_id)}


@router.get("/threads/{thread_id}")
async def get_thread(thread_id: str, request: Request, _: AuthContext = Depends(require("thread:read"))) -> dict[str, Any]:
    return await _svc(request).get_session(thread_id)


@router.get("/threads/{thread_id}/messages")
async def list_messages(thread_id: str, request: Request, _: AuthContext = Depends(require("thread:read"))) -> dict[str, Any]:
    return {"thread_id": thread_id, "messages": await _svc(request).list_messages(thread_id)}


@router.post("/threads/{thread_id}/runs", status_code=201)
async def start_run(thread_id: str, body: RunRequest, request: Request, _: AuthContext = Depends(require("thread:write"))) -> Any:
    service = _svc(request)
    payload = {"input": body.input, "context": body.context}
    if body.stream:
        return StreamingResponse(
            _sse_generator(service, service.stream_run(thread_id, payload), thread_id),
            media_type="text/event-stream",
            headers=_SSE_HEADERS,
        )
    return await service.run_sync(thread_id, {**payload, "stream": False})


@router.get("/runs/{run_id}")
async def get_run(run_id: str, request: Request, _: AuthContext = Depends(require("run:read"))) -> dict[str, Any]:
    return await _svc(request).get_run(run_id)


@router.get("/runs/{run_id}/stream")
async def replay_run_stream(
    run_id: str,
    request: Request,
    last_event_id: int = Query(default=0, ge=0),
    _: AuthContext = Depends(require("run:stream")),
) -> StreamingResponse:
    events = await _svc(request).replay_events(run_id, last_event_id=last_event_id)

    async def gen() -> AsyncIterator[str]:
        for envelope in events:
            yield format_sse(envelope)

    return StreamingResponse(gen(), media_type="text/event-stream", headers=_SSE_HEADERS)


@router.post("/runs/{run_id}/resume", status_code=201)
async def resume_run(run_id: str, body: ResumeRequest, request: Request, _: AuthContext = Depends(require("interrupt:resolve"))) -> Any:
    service = _svc(request)
    payload = {"resume": body.resume, "context": body.context}
    if body.stream:
        return StreamingResponse(
            _sse_generator(service, service.stream_resume(run_id, payload), ""),
            media_type="text/event-stream",
            headers=_SSE_HEADERS,
        )
    return await service.resume_sync(run_id, {**payload, "stream": False})


@router.post("/runs/{run_id}/cancel")
async def cancel_run(run_id: str, request: Request, _: AuthContext = Depends(require("run:cancel"))) -> dict[str, Any]:
    return await _svc(request).cancel_run(run_id)


@router.get("/threads/{thread_id}/runs")
async def list_runs(thread_id: str, request: Request, _: AuthContext = Depends(require("run:read"))) -> dict[str, Any]:
    return {"thread_id": thread_id, "runs": await _svc(request).list_runs(thread_id)}


@router.get("/threads/{thread_id}/state")
async def get_state(thread_id: str, request: Request, _: AuthContext = Depends(require("thread:read"))) -> dict[str, Any]:
    return await _svc(request).get_state(thread_id)


@router.get("/threads/{thread_id}/history")
async def get_history(
    thread_id: str,
    request: Request,
    limit: int = Query(default=20, ge=1, le=200),
    _: AuthContext = Depends(require("thread:read")),
) -> dict[str, Any]:
    return await _svc(request).get_history(thread_id, limit=limit)


@router.post("/threads/{thread_id}/fork")
async def fork_thread(thread_id: str, body: ForkRequest, request: Request, _: AuthContext = Depends(require("thread:write"))) -> dict[str, Any]:
    return await _svc(request).fork_thread(
        thread_id, {"checkpoint_id": body.checkpoint_id, "update": body.update, "as_node": body.as_node}
    )


@router.get("/memory/items")
async def memory_items(
    request: Request,
    namespace: str = Query(..., min_length=1),
    query: str = Query(default=""),
    limit: int = Query(default=20, ge=1, le=100),
    _: AuthContext = Depends(require("tool:read")),
) -> dict[str, Any]:
    return await _svc(request).memory_items(namespace=namespace, query=query, limit=limit)


@router.delete("/memory/items")
async def memory_delete(
    request: Request,
    namespace: str = Query(..., min_length=1),
    key: str = Query(..., min_length=1),
    _: AuthContext = Depends(require("tool:manage")),
) -> dict[str, Any]:
    return await _svc(request).memory_delete(namespace=namespace, key=key)
