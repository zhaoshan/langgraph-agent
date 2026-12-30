"""AgentSpec 结构差异（domain-aware：按实体 id 对比节点/边/提示词/工具/状态通道等）。"""

from __future__ import annotations

from typing import Any

_MAX_CHANGES = 500


def _d(v: Any) -> Any:
    """规范化便于比较/输出（dict/list/标量原样）。"""
    return v


def _add(changes: list[dict[str, Any]], path: str, kind: str, before: Any = None, after: Any = None) -> None:
    if len(changes) >= _MAX_CHANGES:
        return
    changes.append({"path": path, "kind": kind, "before": _d(before), "after": _d(after)})


def _diff_fields(changes: list[dict[str, Any]], base_path: str, old: dict[str, Any], new: dict[str, Any], fields: list[str]) -> None:
    for f in fields:
        ov, nv = old.get(f), new.get(f)
        if ov != nv:
            _add(changes, f"{base_path}.{f}", "change", ov, nv)


def _diff_by_key(
    changes: list[dict[str, Any]],
    base_path: str,
    old_items: list[dict[str, Any]],
    new_items: list[dict[str, Any]],
    *,
    key: str = "id",
    fields: list[str] | None = None,
) -> None:
    old_map = {str(i.get(key, "")): i for i in old_items if isinstance(i, dict)}
    new_map = {str(i.get(key, "")): i for i in new_items if isinstance(i, dict)}
    for k in sorted(old_map.keys() - new_map.keys()):
        _add(changes, f"{base_path}[{k}]", "remove", old_map[k])
    for k in sorted(new_map.keys() - old_map.keys()):
        _add(changes, f"{base_path}[{k}]", "add", None, new_map[k])
    for k in sorted(old_map.keys() & new_map.keys()):
        o, n = old_map[k], new_map[k]
        keys = fields if fields is not None else sorted((set(o.keys()) | set(n.keys())) - {key})
        for f in keys:
            if o.get(f) != n.get(f):
                _add(changes, f"{base_path}[{k}].{f}", "change", o.get(f), n.get(f))


def _flatten_edges(edges: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for edge in edges or []:
        if not isinstance(edge, dict):
            continue
        src = str(edge.get("from", ""))
        to = edge.get("to")
        when = edge.get("when") or ""
        if isinstance(to, list):
            for branch in to:
                if isinstance(branch, dict) and branch.get("to"):
                    out[f"{src}->{branch['to']}"] = {"when": branch.get("when") or ""}
        elif isinstance(to, str) and to:
            out[f"{src}->{to}"] = {"when": when}
        if edge.get("default"):
            out[f"{src}->{edge['default']}"] = {"when": "default"}
    return out


def diff_specs(old: dict[str, Any], new: dict[str, Any]) -> list[dict[str, Any]]:
    changes: list[dict[str, Any]] = []
    old = old or {}
    new = new or {}

    # agent
    oa, na = old.get("agent") or {}, new.get("agent") or {}
    _diff_fields(changes, "agent", oa, na, ["name", "description", "default_language", "tags"])

    # models / prompts
    _diff_by_key(
        changes,
        "models",
        [{"id": k, **v} for k, v in (old.get("models") or {}).items() if isinstance(v, dict)],
        [{"id": k, **v} for k, v in (new.get("models") or {}).items() if isinstance(v, dict)],
        fields=["provider", "name", "temperature", "max_tokens", "fallbacks"],
    )
    _diff_by_key(
        changes,
        "prompts",
        [{"id": k, **v} for k, v in (old.get("prompts") or {}).items() if isinstance(v, dict)],
        [{"id": k, **v} for k, v in (new.get("prompts") or {}).items() if isinstance(v, dict)],
        fields=["name", "template", "variables"],
    )

    # state
    os_, ns_ = old.get("state") or {}, new.get("state") or {}
    _diff_by_key(
        changes,
        "state.channels",
        os_.get("channels") or [],
        ns_.get("channels") or [],
        key="name",
        fields=["type", "reducer", "default", "description"],
    )
    _diff_by_key(
        changes,
        "state.context_schema.fields",
        (os_.get("context_schema") or {}).get("fields") or [],
        (ns_.get("context_schema") or {}).get("fields") or [],
        key="name",
        fields=["type", "default"],
    )

    # graph
    og, ng = old.get("graph") or {}, new.get("graph") or {}
    _diff_fields(changes, "graph", og, ng, ["entry", "recursion_limit"])
    _diff_by_key(changes, "graph.nodes", og.get("nodes") or [], ng.get("nodes") or [])
    old_edges, new_edges = _flatten_edges(og.get("edges") or []), _flatten_edges(ng.get("edges") or [])
    for k in sorted(old_edges.keys() - new_edges.keys()):
        _add(changes, f"graph.edges[{k}]", "remove", old_edges[k])
    for k in sorted(new_edges.keys() - old_edges.keys()):
        _add(changes, f"graph.edges[{k}]", "add", None, new_edges[k])
    for k in sorted(old_edges.keys() & new_edges.keys()):
        if old_edges[k] != new_edges[k]:
            _add(changes, f"graph.edges[{k}].when", "change", old_edges[k].get("when"), new_edges[k].get("when"))

    # tools / retrievers / subgraphs
    _diff_by_key(
        changes,
        "tools",
        old.get("tools") or [],
        new.get("tools") or [],
        fields=["name", "description", "type", "config", "input_schema", "timeout_seconds", "consequential", "approval_required"],
    )
    _diff_by_key(
        changes,
        "retrievers",
        old.get("retrievers") or [],
        new.get("retrievers") or [],
        fields=["name", "type", "config", "top_k", "min_score", "rerank", "status"],
    )
    _diff_by_key(changes, "subgraphs", old.get("subgraphs") or [], new.get("subgraphs") or [], fields=["graph"])

    # runtime / middleware / guardrails / memory / interrupts
    _diff_fields(
        changes,
        "runtime",
        old.get("runtime") or {},
        new.get("runtime") or {},
        ["durability", "recursion_limit", "run_timeout_seconds", "max_concurrency"],
    )
    for key in ("middleware", "guardrails", "memory", "interrupts", "deployment", "evaluation"):
        if (old.get(key) or {}) != (new.get(key) or {}):
            _add(changes, key, "change", old.get(key), new.get(key))
    return changes
