"""Deep Agent 节点编译（阶段 3D v1）：仅在本文件 import deepagents（infrastructure 边界）。"""

from __future__ import annotations

from contextlib import suppress
from typing import Any, cast

from app.contexts.compilation.domain.spec import NodeDef
from app.contexts.compilation.infrastructure.middleware_factory import build_middlewares
from app.contexts.compilation.infrastructure.node_types.common import node_options
from app.contexts.compilation.infrastructure.rendering import render_template


def _render_prompt(ctx: Any, prompt_key: str | None, fallback: str = "") -> str:
    prompt = ctx.spec.prompts.get(prompt_key or "")
    if prompt is None:
        return fallback
    return render_template(prompt.template, ctx.render_values({}))


def _build_backend(ctx: Any, node: NodeDef) -> Any:
    from deepagents.backends import CompositeBackend, FilesystemBackend, StateBackend, StoreBackend

    raw = node.backend
    cfg = raw if isinstance(raw, dict) else {}
    backend_type = raw if isinstance(raw, str) else str(cfg.get("type") or "state")
    if backend_type == "store":
        namespace = cfg.get("namespace")
        if isinstance(namespace, list) and namespace:
            ns_tuple = tuple(str(p) for p in namespace)
            ns_fn = lambda _rt: ns_tuple  # noqa: E731
        else:
            ns_fn = lambda _rt: ("deep_agent", node.id)  # noqa: E731
        return StoreBackend(namespace=ns_fn, store=ctx.store)
    if backend_type == "filesystem":
        return FilesystemBackend(root_dir=str(cfg.get("root_dir") or ""), virtual_mode=True)
    if backend_type == "composite":
        return CompositeBackend(default=StateBackend(), routes={})
    return StateBackend()


def _build_subagents(ctx: Any, node: NodeDef) -> list[Any]:
    subagents: list[Any] = []
    for sub in node.subagents or []:
        if not isinstance(sub, dict):
            continue
        name = str(sub.get("name") or "").strip()
        description = str(sub.get("description") or "").strip()
        if not name or not description:
            continue
        model_key = sub.get("model") or node.model
        sub_tools = ctx.build_tools(list(sub.get("tools") or []))
        system_prompt = _render_prompt(ctx, sub.get("prompt"), str(sub.get("system_prompt") or ""))
        entry: dict[str, Any] = {
            "name": name,
            "description": description,
            "system_prompt": system_prompt,
            "model": ctx.create_model(model_key),
            "tools": sub_tools,
        }
        if sub.get("mode") in {"isolated", "fork"}:
            entry["mode"] = sub["mode"]
        subagents.append(entry)
    return subagents


def _build_permissions(node: NodeDef) -> list[Any]:
    from deepagents import FilesystemPermission

    perms: list[Any] = []
    for perm in node.permissions or []:
        if not isinstance(perm, dict):
            continue
        perms.append(
            FilesystemPermission(
                operations=list(perm.get("operations") or []),
                paths=[str(p) for p in (perm.get("paths") or [])],
                mode=cast(Any, str(perm.get("mode") or "allow")),
            )
        )
    return perms


def _build_rubric_middleware(ctx: Any, node: NodeDef) -> Any:
    rubric = node.rubric
    if not isinstance(rubric, dict):
        return None
    from deepagents import RubricMiddleware

    criteria = [str(c) for c in (rubric.get("criteria") or []) if str(c).strip()]
    if not criteria:
        return None
    system_prompt = str(rubric.get("system_prompt") or "").strip() or (
        "请依据以下标准审查并改进回答：\n" + "\n".join(f"- {c}" for c in criteria)
    )
    return RubricMiddleware(
        model=ctx.create_model(rubric.get("judge_model") or node.model),
        system_prompt=system_prompt,
        max_iterations=int(rubric.get("max_iterations") or 2),
    )


def compile_deep_agent(ctx: Any, node: NodeDef) -> tuple[Any, dict[str, Any]]:
    from deepagents import create_deep_agent

    model = ctx.create_model(node.model)
    tools = ctx.build_tools(node.tools)
    middlewares = build_middlewares(ctx.spec, node, ctx.model_factory)
    rubric_mw = _build_rubric_middleware(ctx, node)
    if rubric_mw is not None:
        middlewares.append(rubric_mw)
    system_prompt = _render_prompt(ctx, node.prompt)
    backend = _build_backend(ctx, node)
    subagents = _build_subagents(ctx, node)
    permissions = _build_permissions(node)
    interrupt_on = node.interrupt_on if isinstance(node.interrupt_on, dict) and node.interrupt_on else None
    skills = [str(s) for s in node.skills] if node.skills else None
    memory_paths: list[str] = []
    for item in node.memory or []:
        if isinstance(item, str):
            memory_paths.append(item)
        elif isinstance(item, dict) and item.get("path"):
            memory_paths.append(str(item["path"]))
    agent = create_deep_agent(
        model=model,
        tools=tools,
        system_prompt=system_prompt or None,
        middleware=middlewares,
        subagents=subagents or None,
        backend=backend,
        permissions=permissions or None,
        interrupt_on=interrupt_on,
        skills=skills,
        memory=memory_paths or None,
        name=node.id,
    )

    async def fn(state: dict[str, Any]) -> dict[str, Any]:
        prev = list(state.get("messages", []) or [])
        result = await agent.ainvoke({"messages": prev})
        todos = result.get("todos")
        if isinstance(todos, list) and todos:
            with suppress(Exception):
                from langgraph.config import get_stream_writer

                get_stream_writer()({"type": "todo.updated", "todos": todos})
        msgs = result.get("messages", [])
        new_msgs = msgs[len(prev) :]
        return {"messages": new_msgs} if new_msgs else {}

    return fn, node_options(node)
