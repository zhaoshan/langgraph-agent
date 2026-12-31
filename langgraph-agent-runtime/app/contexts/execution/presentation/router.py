"""Execution internal API：agents 实例 / threads / runs / SSE / interrupt resume / state / history / fork。"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse

from app.contexts.execution.application.dto import ResumeInput
from app.contexts.execution.application.sse import format_sse
from app.contexts.execution.domain.events import RunEvent
from app.contexts.execution.presentation.schemas import (
    ForkRequest,
    LoadAgentRequest,
    ResumeRequest,
    RunRequest,
    ThreadCreateRequest,
)
from app.shared.internal_auth import require_internal_token

router = APIRouter(prefix="/internal/v1", tags=["execution"], dependencies=[Depends(require_internal_token)])


def _svc(request: Request) -> Any:
    return request.app.state.container.service


def _jsonable(value: Any) -> Any:
    return json.loads(json.dumps(value, ensure_ascii=False, default=str))


async def _run_response(
    service: Any, run_id: str, stream_input: Any, *, stream: bool, context: dict[str, Any] | None
) -> Any:
    if stream:
        async def event_stream() -> AsyncIterator[str]:
            async for event in service.stream_events(run_id, stream_input, context=context):
                yield format_sse(event)

        return StreamingResponse(
            event_stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )
    events: list[RunEvent] = [e async for e in service.stream_events(run_id, stream_input, context=context)]
    run = await service.get_run(run_id)
    return _jsonable({"run": run, "events": [e.envelope() for e in events]})


# ------------------------------------------------------------ agents (instances)
@router.post("/agents/{agent_id}/{version}/load")
async def load_agent(agent_id: str, version: str, body: LoadAgentRequest, request: Request) -> dict[str, Any]:
    service = _svc(request)
    mode = body.mode or ("draft" if version == "draft" else "published")
    return await service.load_agent(agent_id=agent_id, version=version, spec=body.spec, mode=mode)


@router.delete("/agents/{agent_id}/{version}")
async def unload_agent(agent_id: str, version: str, request: Request) -> dict[str, Any]:
    return await _svc(request).unload_agent(agent_id, version)


@router.get("/agents")
async def list_instances(request: Request) -> dict[str, Any]:
    return {"instances": _svc(request).list_instances()}


# ------------------------------------------------------------ threads
@router.post("/threads", status_code=201)
async def create_thread(body: ThreadCreateRequest, request: Request) -> dict[str, Any]:
    return await _svc(request).create_thread(
        agent_id=body.agent_id,
        version=body.version,
        mode=body.mode,
        user_id=body.user_id,
        tenant_id=body.tenant_id,
        channel=body.channel,
        metadata=body.metadata,
    )


@router.get("/threads")
async def list_threads(request: Request) -> dict[str, Any]:
    return {"threads": await _svc(request).list_threads()}


@router.get("/threads/{thread_id}")
async def get_thread(thread_id: str, request: Request) -> dict[str, Any]:
    return await _svc(request).get_thread(thread_id)


# ------------------------------------------------------------ runs
@router.post("/threads/{thread_id}/runs", status_code=201)
async def start_run(thread_id: str, body: RunRequest, request: Request) -> Any:
    svc = _svc(request)
    run = await svc.create_run(thread_id, body.input)
    return await _run_response(svc, run["run_id"], body.input, stream=body.stream, context=body.context)


@router.get("/threads/{thread_id}/runs")
async def list_runs(thread_id: str, request: Request) -> dict[str, Any]:
    svc = _svc(request)
    await svc.get_thread(thread_id)  # 404 if missing
    return {"runs": await svc.list_runs(thread_id)}


@router.get("/runs/{run_id}")
async def get_run(run_id: str, request: Request) -> dict[str, Any]:
    return await _svc(request).get_run(run_id)


@router.post("/runs/{run_id}/resume", status_code=201)
async def resume_run(run_id: str, body: ResumeRequest, request: Request) -> Any:
    svc = _svc(request)
    new_run = await svc.resume_run(run_id, body.resume)
    return await _run_response(
        svc, new_run["run_id"], ResumeInput(body.resume), stream=body.stream, context=body.context
    )


@router.post("/runs/{run_id}/cancel")
async def cancel_run(run_id: str, request: Request) -> dict[str, Any]:
    return await _svc(request).cancel_run(run_id)


# ------------------------------------------------------------ state / history / fork
@router.get("/threads/{thread_id}/state")
async def get_state(thread_id: str, request: Request) -> dict[str, Any]:
    return await _svc(request).get_state(thread_id)


@router.get("/threads/{thread_id}/history")
async def get_history(thread_id: str, request: Request, limit: int = Query(default=20, ge=1, le=200)) -> dict[str, Any]:
    return {"history": await _svc(request).get_history(thread_id, limit=limit)}


@router.post("/threads/{thread_id}/fork")
async def fork_thread(thread_id: str, body: ForkRequest, request: Request) -> dict[str, Any]:
    return await _svc(request).fork_thread(
        thread_id, checkpoint_id=body.checkpoint_id, update=body.update, as_node=body.as_node
    )


# ------------------------------------------------------------ store (memory browser)
@router.get("/store/items")
async def store_items(
    request: Request,
    namespace: str = Query(..., min_length=1),
    query: str = Query(default=""),
    limit: int = Query(default=20, ge=1, le=100),
) -> dict[str, Any]:
    store = request.app.state.container.store
    ns = tuple(p for p in namespace.replace("/", ":").split(":") if p)
    if not ns:
        return {"namespace": [], "items": []}
    try:
        if query.strip():
            try:
                items = await store.asearch(ns, query=query.strip(), limit=limit)
            except Exception:  # noqa: BLE001 - 未建向量索引时退化为枚举
                items = await store.asearch(ns, limit=limit)
        else:
            items = await store.asearch(ns, limit=limit)
    except Exception as exc:  # noqa: BLE001 - store 错误降级为空
        return {"namespace": list(ns), "items": [], "error": type(exc).__name__}
    out = [
        {
            "namespace": list(getattr(item, "namespace", ns)),
            "key": getattr(item, "key", ""),
            "value": getattr(item, "value", None),
            "score": getattr(item, "score", None),
            "updated_at": str(getattr(item, "updated_at", "") or ""),
        }
        for item in items
    ]
    return {"namespace": list(ns), "items": _jsonable(out)}


@router.delete("/store/items")
async def store_delete(
    request: Request,
    namespace: str = Query(..., min_length=1),
    key: str = Query(..., min_length=1),
) -> dict[str, Any]:
    store = request.app.state.container.store
    ns = tuple(p for p in namespace.replace("/", ":").split(":") if p)
    await store.adelete(ns, key)
    return {"deleted": True, "namespace": list(ns), "key": key}
