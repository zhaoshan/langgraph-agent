"""Server 测试用 Fake RuntimeClient（实现 RuntimeClientPort）。"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from app.shared.clock import utc_now_iso
from app.shared.ids import new_id


class FakeRuntimeClient:
    def __init__(self) -> None:
        self.instances: dict[str, dict[str, Any]] = {}
        self.threads: dict[str, dict[str, Any]] = {}
        self.runs: dict[str, dict[str, Any]] = {}
        self.events: dict[str, list[dict[str, Any]]] = {}
        self.thread_states: dict[str, dict[str, Any]] = {}
        self.history: dict[str, list[dict[str, Any]]] = {}
        self.loaded_calls: list[dict[str, Any]] = []

    async def close(self) -> None:
        return None

    # ---- compilation
    def _validate(self, spec: dict[str, Any]) -> dict[str, Any]:
        graph = spec.get("graph") or {}
        nodes = graph.get("nodes") or []
        ids = {str(n.get("id")) for n in nodes if isinstance(n, dict)}
        findings: list[dict[str, Any]] = []
        entry = graph.get("entry") or ""
        if not nodes:
            findings.append({"severity": "error", "code": "EMPTY_GRAPH", "path": "graph.nodes", "message": "图中至少需要一个节点"})
        elif entry not in ids:
            findings.append({"severity": "error", "code": "ENTRY_NOT_FOUND", "path": "graph.entry", "message": f"entry 不存在: {entry}"})
        ok = not any(f["severity"] == "error" for f in findings)
        errors = [f for f in findings if f["severity"] == "error"]
        warnings = [f for f in findings if f["severity"] == "warning"]
        return {"ok": ok, "spec_hash": "fakehash", "compiler_version": "1.0.0", "errors": errors, "warnings": warnings, "findings": findings}

    async def compile_spec(self, spec: dict[str, Any]) -> dict[str, Any]:
        result = self._validate(spec)
        return {**result, "mermaid": "graph TD; start-->end"}

    async def validate_spec(self, spec: dict[str, Any]) -> dict[str, Any]:
        return self._validate(spec)

    # ---- instances
    async def load_agent(self, agent_id: str, version: str, spec: dict[str, Any], mode: str = "published") -> dict[str, Any]:
        key = f"{agent_id}@{'draft' if mode == 'draft' else version}"
        self.instances[key] = {"instance_id": key, "agent_id": agent_id, "version": "draft" if mode == "draft" else version, "mode": mode}
        self.loaded_calls.append({"agent_id": agent_id, "version": version, "mode": mode})
        return dict(self.instances[key])

    async def unload_agent(self, agent_id: str, version: str) -> dict[str, Any]:
        return {"unloaded": False, "agent_id": agent_id, "version": version}

    # ---- threads
    async def create_thread(self, payload: dict[str, Any]) -> dict[str, Any]:
        thread_id = new_id("thr")
        thread = {
            "thread_id": thread_id,
            "agent_id": payload["agent_id"],
            "agent_version": payload.get("version") or "draft",
            "mode": payload.get("mode") or "published",
            "status": "active",
            "user_id": payload.get("user_id") or "",
            "tenant_id": payload.get("tenant_id") or "",
            "channel": payload.get("channel") or "web",
            "metadata": payload.get("metadata") or {},
            "created_at": utc_now_iso(),
            "updated_at": utc_now_iso(),
        }
        self.threads[thread_id] = thread
        self.thread_states[thread_id] = {"thread_id": thread_id, "checkpoint_id": "ckpt-0", "values": {}, "next": [], "interrupts": [], "metadata": {"step": 0}}
        self.history[thread_id] = [{"thread_id": thread_id, "checkpoint_id": "ckpt-0", "values": {}, "next": [], "interrupts": [], "metadata": {"step": 0}}]
        return thread

    # ---- run simulation
    def _envelope(self, run_id: str, thread_id: str, seq: int, etype: str, data: dict[str, Any]) -> dict[str, Any]:
        return {"seq": seq, "ts": utc_now_iso(), "run_id": run_id, "thread_id": thread_id, "type": etype, "data": data}

    @staticmethod
    def _user_text(payload: dict[str, Any]) -> str:
        inp = payload.get("input") or {}
        messages = inp.get("messages") or []
        for msg in reversed(messages):
            if isinstance(msg, dict) and msg.get("role") == "user":
                return str(msg.get("content") or "")
        return ""

    def _make_events(self, thread_id: str, run_id: str, user_text: str, *, resume_value: Any = None, resume: bool = False) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        seq = 0
        events: list[dict[str, Any]] = []

        def ev(t: str, d: dict[str, Any]) -> None:
            nonlocal seq
            seq += 1
            events.append(self._envelope(run_id, thread_id, seq, t, d))

        ev("run.created", {"run_id": run_id, "thread_id": thread_id, "status": "pending"})
        ev("run.status", {"status": "running"})
        ev("node.start", {"node": "intent_router"})
        ev("message.delta", {"role": "assistant", "delta": f"echo:{user_text}", "node": "knowledge_agent", "usage": {"input_tokens": 1, "output_tokens": 2, "total_tokens": 3}})
        ev("state.update", {"node": "intent_router", "update": {"intent": "knowledge"}})
        ev("node.end", {"node": "intent_router", "status": "ok", "error": None})

        if resume:
            messages = [
                {"role": "user", "content": user_text},
                {"role": "assistant", "content": "请确认是否执行"},
                {"role": "assistant", "content": "approved-and-done"},
            ]
            output = {"messages": messages, "approval": resume_value}
            ev("run.completed", {"status": "success", "output": output, "usage": {"input_tokens": 1, "output_tokens": 2, "total_tokens": 3}, "trace": {"run_id": run_id, "thread_id": thread_id}})
            run = {
                "run_id": run_id, "thread_id": thread_id, "instance_id": "", "status": "success",
                "input": {"resume": resume_value}, "output": output, "interrupts": [], "usage": {"total_tokens": 3},
                "error": None, "trace_id": run_id, "created_at": utc_now_iso(), "started_at": utc_now_iso(), "finished_at": utc_now_iso(),
            }
            self.thread_states[thread_id] = {"thread_id": thread_id, "checkpoint_id": "ckpt-resumed", "values": output, "next": [], "interrupts": [], "metadata": {"step": 4}}
            self.history[thread_id].insert(0, dict(self.thread_states[thread_id]))
            return events, run

        if "账户" in user_text:
            interrupt = {
                "interrupt_id": "int-1",
                "value": {"kind": "approve", "node_id": "approval", "prompt": "是否批准执行该操作？"},
                "response_schema": {"type": "object", "required": ["approved"], "properties": {"approved": {"type": "boolean"}, "note": {"type": "string"}}},
            }
            messages = [{"role": "user", "content": user_text}, {"role": "assistant", "content": "请确认是否执行"}]
            output = {"messages": messages, "intent": "account"}
            ev("node.start", {"node": "approval"})
            ev("interrupt.requested", dict(interrupt))
            ev("node.end", {"node": "approval", "status": "ok", "error": None})
            ev("run.status", {"status": "interrupted", "interrupt_ids": ["int-1"]})
            run = {
                "run_id": run_id, "thread_id": thread_id, "instance_id": "", "status": "interrupted",
                "input": {"messages": [{"role": "user", "content": user_text}]}, "output": output,
                "interrupts": [interrupt], "usage": {"total_tokens": 3}, "error": None, "trace_id": run_id,
                "created_at": utc_now_iso(), "started_at": utc_now_iso(), "finished_at": utc_now_iso(),
            }
            self.thread_states[thread_id] = {"thread_id": thread_id, "checkpoint_id": "ckpt-int", "values": output, "next": ["approval"], "interrupts": [interrupt], "metadata": {"step": 2}}
            self.history[thread_id].insert(0, {"thread_id": thread_id, "checkpoint_id": "ckpt-int", "values": output, "next": ["approval"], "interrupts": [interrupt], "metadata": {"step": 2}})
            return events, run

        messages = [{"role": "user", "content": user_text}, {"role": "assistant", "content": f"echo:{user_text}"}]
        output = {"messages": messages, "intent": "knowledge"}
        ev("run.completed", {"status": "success", "output": output, "usage": {"input_tokens": 1, "output_tokens": 2, "total_tokens": 3}, "trace": {"run_id": run_id, "thread_id": thread_id}})
        run = {
            "run_id": run_id, "thread_id": thread_id, "instance_id": "", "status": "success",
            "input": {"messages": [{"role": "user", "content": user_text}]}, "output": output, "interrupts": [],
            "usage": {"total_tokens": 3}, "error": None, "trace_id": run_id,
            "created_at": utc_now_iso(), "started_at": utc_now_iso(), "finished_at": utc_now_iso(),
        }
        self.thread_states[thread_id] = {"thread_id": thread_id, "checkpoint_id": "ckpt-done", "values": output, "next": [], "interrupts": [], "metadata": {"step": 3}}
        self.history[thread_id].insert(0, {"thread_id": thread_id, "checkpoint_id": "ckpt-done", "values": output, "next": [], "interrupts": [], "metadata": {"step": 3}})
        return events, run

    @asynccontextmanager
    async def stream_run(self, thread_id: str, payload: dict[str, Any]) -> AsyncIterator[AsyncIterator[dict[str, Any]]]:
        run_id = new_id("run")
        events, run = self._make_events(thread_id, run_id, self._user_text(payload))
        self.runs[run_id] = run
        self.events[run_id] = events

        async def _iter() -> AsyncIterator[dict[str, Any]]:
            for e in events:
                yield e

        yield _iter()

    async def start_run(self, thread_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        run_id = new_id("run")
        events, run = self._make_events(thread_id, run_id, self._user_text(payload))
        self.runs[run_id] = run
        self.events[run_id] = events
        return {"run": run, "events": events}

    @asynccontextmanager
    async def stream_resume(self, run_id: str, payload: dict[str, Any]) -> AsyncIterator[AsyncIterator[dict[str, Any]]]:
        orig = self.runs.get(run_id)
        thread_id = orig["thread_id"] if orig else ""
        new_run_id = new_id("run")
        events, run = self._make_events(thread_id, new_run_id, "查询账户余额", resume_value=payload.get("resume"), resume=True)
        self.runs[new_run_id] = run
        self.events[new_run_id] = events

        async def _iter() -> AsyncIterator[dict[str, Any]]:
            for e in events:
                yield e

        yield _iter()

    async def resume_run(self, run_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        orig = self.runs.get(run_id)
        thread_id = orig["thread_id"] if orig else ""
        new_run_id = new_id("run")
        events, run = self._make_events(thread_id, new_run_id, "查询账户余额", resume_value=payload.get("resume"), resume=True)
        self.runs[new_run_id] = run
        self.events[new_run_id] = events
        return {"run": run, "events": events}

    async def cancel_run(self, run_id: str) -> dict[str, Any]:
        return {"run_id": run_id, "status": "cancelling"}

    async def get_run(self, run_id: str) -> dict[str, Any]:
        return dict(self.runs[run_id])

    async def get_state(self, thread_id: str) -> dict[str, Any]:
        return dict(self.thread_states.get(thread_id, {}))

    async def get_history(self, thread_id: str, limit: int = 20) -> dict[str, Any]:
        return {"history": list(self.history.get(thread_id, []))[:limit]}

    async def fork_thread(self, thread_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return {
            "thread_id": thread_id,
            "checkpoint_id": payload.get("checkpoint_id") or "ckpt-fork",
            "values": payload.get("update") or {},
            "next": ["intent_router"],
            "interrupts": [],
            "metadata": {"step": 99},
        }
