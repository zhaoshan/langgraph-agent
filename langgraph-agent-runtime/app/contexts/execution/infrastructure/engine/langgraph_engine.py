"""LangGraph 引擎适配器（唯一 import langgraph 执行 API 的位置之一）。"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from langgraph.types import Command

from app.contexts.execution.application.dto import ResumeInput
from app.contexts.execution.domain.entities import GraphInstance
from app.contexts.execution.domain.events import EngineEvent
from app.contexts.execution.infrastructure.engine.serialization import (
    serialize_interrupt,
    serialize_value,
    snapshot_to_dict,
)
from app.shared.messages import message_role, text_of

STREAM_MODES = ["updates", "values", "messages", "custom", "tasks"]


class LangGraphEngine:
    async def astream_run(
        self,
        instance: GraphInstance,
        *,
        thread_id: str,
        run_id: str,
        stream_input: Any,
        context: dict[str, Any] | None = None,
        trace_config: dict[str, Any] | None = None,
        recursion_limit: int | None = None,
    ) -> AsyncIterator[EngineEvent]:
        graph = instance.graph
        config: dict[str, Any] = {
            "configurable": {"thread_id": thread_id},
            "recursion_limit": recursion_limit or 25,
        }
        if trace_config:
            for key in ("callbacks", "tags", "metadata"):
                if key in trace_config and trace_config[key]:
                    config[key] = trace_config[key]

        if isinstance(stream_input, ResumeInput):
            lang_input: Any = Command(resume=stream_input.resume_value)
        else:
            lang_input = stream_input

        seen_interrupt_ids: set[str] = set()
        kwargs: dict[str, Any] = {
            "config": config,
            "stream_mode": STREAM_MODES,
            "version": "v2",
            "subgraphs": False,
        }
        if context:
            kwargs["context"] = context

        async for part in graph.astream(lang_input, **kwargs):
            for event in self._map_part(part, seen_interrupt_ids):
                yield event

    def _map_part(self, part: dict[str, Any], seen_interrupt_ids: set[str]) -> list[EngineEvent]:
        ptype = part.get("type")
        data = part.get("data")
        ns = part.get("ns") or ()
        events: list[EngineEvent] = []

        if ptype == "tasks" and isinstance(data, dict) and not ns:
            name = data.get("name")
            task_id = data.get("id")
            is_start = "input" in data and "result" not in data and "error" not in data
            if is_start:
                events.append(EngineEvent("node.start", {"node": name, "task_id": task_id}))
            else:
                error = data.get("error")
                events.append(
                    EngineEvent(
                        "node.end",
                        {
                            "node": name,
                            "task_id": task_id,
                            "status": "error" if error else "ok",
                            "error": str(error)[:300] if error else None,
                        },
                    )
                )
        elif ptype == "updates" and isinstance(data, dict) and not ns:
            for node_name, update in dict(data).items():
                if node_name == "__interrupt__":
                    continue
                events.append(
                    EngineEvent("state.update", {"node": node_name, "update": serialize_value(update)})
                )
        elif ptype == "messages":
            if isinstance(data, tuple) and len(data) == 2:
                chunk, metadata = data
            else:
                chunk, metadata = data, {}
            content = text_of(getattr(chunk, "content", ""))
            role = message_role(chunk) or "assistant"
            usage = getattr(chunk, "usage_metadata", None)
            ev_data: dict[str, Any] = {
                "role": role,
                "delta": content,
                "node": metadata.get("langgraph_node") if isinstance(metadata, dict) else None,
            }
            if usage:
                ev_data["usage"] = serialize_value(usage)
            events.append(EngineEvent("message.delta", ev_data))
        elif ptype == "custom":
            events.append(EngineEvent("custom", data if isinstance(data, dict) else {"value": serialize_value(data)}))
        elif ptype == "values":
            interrupts = part.get("interrupts") or ()
            for intr in interrupts:
                payload = serialize_interrupt(intr)
                iid = str(payload.get("interrupt_id") or id(intr))
                if iid in seen_interrupt_ids:
                    continue
                seen_interrupt_ids.add(iid)
                events.append(
                    EngineEvent(
                        "interrupt.requested",
                        {
                            "interrupt_id": iid,
                            "value": payload.get("value"),
                            "response_schema": payload.get("response_schema"),
                        },
                    )
                )
        return events

    async def get_state(self, instance: GraphInstance, thread_id: str) -> dict[str, Any]:
        config = {"configurable": {"thread_id": thread_id}}
        snapshot = await instance.graph.aget_state(config)
        return snapshot_to_dict(snapshot, thread_id=thread_id)

    async def get_state_history(self, instance: GraphInstance, thread_id: str, limit: int = 20) -> list[dict[str, Any]]:
        config = {"configurable": {"thread_id": thread_id}}
        items: list[dict[str, Any]] = []
        async for snapshot in instance.graph.aget_state_history(config):
            items.append(snapshot_to_dict(snapshot, thread_id=thread_id))
            if len(items) >= limit:
                break
        return items

    async def update_state(
        self,
        instance: GraphInstance,
        thread_id: str,
        *,
        checkpoint_id: str | None = None,
        values: dict[str, Any],
        as_node: str | None = None,
    ) -> dict[str, Any]:
        configurable: dict[str, Any] = {"thread_id": thread_id}
        if checkpoint_id:
            configurable["checkpoint_id"] = checkpoint_id
        fork_config = await instance.graph.aupdate_state(
            {"configurable": configurable}, values, as_node=as_node
        )
        snapshot = await instance.graph.aget_state(fork_config)
        return snapshot_to_dict(snapshot, thread_id=thread_id)
