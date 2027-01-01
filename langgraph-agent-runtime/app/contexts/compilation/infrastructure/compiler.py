"""LangGraph 编译器：AgentSpec → CompiledStateGraph（DDD：infrastructure 层装配 langgraph）。"""

from __future__ import annotations

from typing import Annotated, Any

from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from typing_extensions import TypedDict

from app.contexts.compilation.application.dto import GraphBuildResult
from app.contexts.compilation.domain.expressions import evaluate_condition
from app.contexts.compilation.domain.spec import AgentSpec, ChannelDef, EdgeDef, GraphDef
from app.contexts.compilation.infrastructure.model_factory import LangChainModelFactory
from app.contexts.compilation.infrastructure.node_types import NODE_COMPILERS
from app.contexts.compilation.infrastructure.tools_factory import build_langchain_tool
from app.shared.logging import log_warning


def _merge_dicts(left: dict[str, Any] | None, right: dict[str, Any] | None) -> dict[str, Any]:
    return {**(left or {}), **(right or {})}


def _append_list(left: list[Any] | None, right: list[Any] | None) -> list[Any]:
    return list(left or []) + list(right or [])


_PY_TYPES: dict[str, Any] = {
    "string": str,
    "number": float,
    "integer": int,
    "boolean": bool,
    "object": dict[str, Any],
    "list": list[Any],
    "dict": dict[str, Any],
}

CORE_CHANNELS: list[ChannelDef] = [
    ChannelDef(name="messages", type="messages", reducer="add_messages"),
    ChannelDef(name="_route", type="string"),
    ChannelDef(name="intent", type="string"),
    ChannelDef(name="approval", type="dict", reducer="merge"),
    ChannelDef(name="handoff", type="dict", reducer="merge"),
    ChannelDef(name="tool_results", type="list", reducer="append"),
    ChannelDef(name="retrieved_docs", type="list", reducer="replace"),
]


def build_state_schema(spec: AgentSpec) -> type:
    channels: dict[str, ChannelDef] = {c.name: c for c in CORE_CHANNELS}
    for ch in spec.state.channels:
        channels[ch.name] = ch
    fields: dict[str, Any] = {}
    for name, ch in channels.items():
        if ch.type == "messages":
            fields[name] = Annotated[list[Any], add_messages]
        elif ch.type == "list":
            fields[name] = Annotated[list[Any], _append_list] if ch.reducer == "append" else list[Any]
        elif ch.type in {"dict", "object"}:
            fields[name] = Annotated[dict[str, Any], _merge_dicts] if ch.reducer == "merge" else dict[str, Any]
        else:
            fields[name] = _PY_TYPES.get(ch.type, str)
    return TypedDict("AgentGraphState", fields, total=False)  # type: ignore[operator]


def build_context_schema(spec: AgentSpec) -> type | None:
    fields = spec.state.context_schema.fields
    if not fields:
        return None
    schema_fields: dict[str, Any] = {f.name: _PY_TYPES.get(f.type, str) for f in fields}
    return TypedDict("AgentContext", schema_fields, total=False)  # type: ignore[operator]


class CompileContext:
    """一次编译的共享上下文（供节点编译器使用）。"""

    def __init__(
        self,
        spec: AgentSpec,
        *,
        model_factory: Any,
        tool_runner: Any,
        retriever_port: Any,
        edges: list[EdgeDef],
        store: Any = None,
        checkpointer: Any = None,
    ) -> None:
        self.spec = spec
        self.model_factory = model_factory
        self.tool_runner = tool_runner
        self.retriever_port = retriever_port
        self.edges = edges
        self.store = store
        self.checkpointer = checkpointer
        self._tool_cache: dict[str, Any] = {}

    # ---- 模型
    def model_cfg(self, name: str | None) -> Any:
        from app.contexts.compilation.domain.spec import ModelConfig

        key = name or "default"
        if key in self.spec.models:
            return self.spec.models[key]
        if self.spec.models:
            return next(iter(self.spec.models.values()))
        return ModelConfig()

    def create_model(self, name: str | None) -> Any:
        key = name or ("default" if "default" in self.spec.models else next(iter(self.spec.models), "default"))
        return self.model_factory.create(key, self.model_cfg(name))

    # ---- 工具
    def resolve_tool_def(self, tdef: Any) -> Any:
        """builtin retriever_search：把 spec.retrievers 定义注入工具 config，供执行器直接检索。"""
        cfg = dict(getattr(tdef, "config", None) or {})
        if str(cfg.get("builtin") or "") == "retriever_search" and not cfg.get("_resolved_retriever"):
            rid = str(cfg.get("retriever") or cfg.get("retriever_id") or "").strip()
            retriever_map = self.spec.retriever_map()
            if not rid and len(retriever_map) == 1:
                rid = next(iter(retriever_map))
            rdef = retriever_map.get(rid)
            if rdef is not None:
                cfg.setdefault("retriever", rid)
                cfg["_resolved_retriever"] = {
                    "id": rdef.id,
                    "type": rdef.type,
                    "config": dict(rdef.config or {}),
                    "top_k": rdef.top_k,
                    "min_score": rdef.min_score,
                    "rerank": rdef.rerank,
                }
                try:
                    return tdef.model_copy(update={"config": cfg})
                except Exception:  # noqa: BLE001 - 非 pydantic 工具对象时降级原对象
                    return tdef
        return tdef

    def build_tools(self, tool_ids: list[str]) -> list[Any]:
        tools: list[Any] = []
        tool_map = self.spec.tool_map()
        for tid in tool_ids:
            tdef = tool_map.get(tid)
            if tdef is None:
                continue
            resolved = self.resolve_tool_def(tdef)
            if tid not in self._tool_cache:
                self._tool_cache[tid] = build_langchain_tool(resolved, self.tool_runner)
            tools.append(self._tool_cache[tid])
        return tools

    # ---- 模板渲染
    def render_static(self, template: str) -> str:
        from app.contexts.compilation.infrastructure.rendering import render_template

        return render_template(template, {"agent_name": self.spec.agent.name, "locale": self.spec.agent.default_language})

    def render_values(self, state: dict[str, Any]) -> dict[str, Any]:
        values: dict[str, Any] = {
            "agent_name": self.spec.agent.name,
            "locale": self.spec.agent.default_language,
        }
        for k, v in (state or {}).items():
            if isinstance(v, (str, int, float, bool)):
                values[k] = v
        return values

    # ---- 边/shape 查询
    def has_branch_edges(self, node_id: str) -> bool:
        for edge in self.edges:
            if edge.from_ != node_id:
                continue
            if isinstance(edge.to, list) or edge.when or edge.default:
                return True
        return False

    def log_warning(self, message: str, **fields: object) -> None:
        log_warning("compiler", message, **fields)  # type: ignore[arg-type]


class LangGraphSpecCompiler:
    """实现 SpecGraphBuilderPort：装 StateGraph、挂节点/边、compile + mermaid。"""

    def build(
        self,
        spec: AgentSpec,
        *,
        model_factory: Any = None,
        tool_runner: Any = None,
        retriever_port: Any = None,
        checkpointer: Any = None,
        store: Any = None,
    ) -> GraphBuildResult:
        if model_factory is None:
            model_factory = LangChainModelFactory()
        if tool_runner is None:
            tool_runner = _NoopToolRunner()
        if retriever_port is None:
            retriever_port = _NoopRetriever()
        graph = self._build_graph(
            spec,
            spec.graph,
            model_factory=model_factory,
            tool_runner=tool_runner,
            retriever_port=retriever_port,
            checkpointer=checkpointer,
            store=store,
        )
        mermaid = ""
        try:
            mermaid = graph.get_graph().draw_mermaid()
        except Exception as exc:  # noqa: BLE001 - 可视化失败不影响编译
            log_warning("compiler", "draw_mermaid failed", error=type(exc).__name__)
        return GraphBuildResult(graph=graph, mermaid=mermaid)

    def _build_graph(
        self,
        spec: AgentSpec,
        graph_def: GraphDef,
        *,
        model_factory: Any,
        tool_runner: Any,
        retriever_port: Any,
        checkpointer: Any,
        store: Any,
    ) -> Any:
        ctx = CompileContext(
            spec,
            model_factory=model_factory,
            tool_runner=tool_runner,
            retriever_port=retriever_port,
            edges=graph_def.edges,
            store=store,
            checkpointer=checkpointer,
        )
        state_schema = build_state_schema(spec)
        context_schema = build_context_schema(spec)
        builder: Any = StateGraph(state_schema, context_schema=context_schema)

        node_map = {n.id: n for n in graph_def.nodes}

        # ---- 添加节点
        for node in graph_def.nodes:
            if node.type == "subgraph":
                sub = spec.subgraph_map().get(node.ref or "")
                if sub is None:
                    continue
                compiled_sub = self._build_graph(
                    spec,
                    sub.graph,
                    model_factory=model_factory,
                    tool_runner=tool_runner,
                    retriever_port=retriever_port,
                    checkpointer=None,
                    store=None,
                )
                builder.add_node(node.id, compiled_sub)
                continue
            compiler = NODE_COMPILERS.get(node.type)
            if compiler is None:
                log_warning("compiler", "skip unsupported node type", node=node.id, node_type=node.type)
                continue
            fn, options = compiler(ctx, node)
            builder.add_node(node.id, fn, **options)

        # ---- START 入口
        if graph_def.entry in node_map:
            builder.add_edge(START, graph_def.entry)

        # ---- 边：按 from 分组
        by_from: dict[str, list[EdgeDef]] = {}
        for edge in graph_def.edges:
            by_from.setdefault(edge.from_, []).append(edge)

        for node in graph_def.nodes:
            outgoing = by_from.get(node.id, [])
            branch_pairs: list[tuple[str | None, str]] = []
            default_target: str | None = None
            normal_targets: list[str] = []
            for edge in outgoing:
                if isinstance(edge.to, list):
                    branch_pairs.extend((b.when or None, b.to) for b in edge.to if b.to)
                elif isinstance(edge.to, str) and edge.to:
                    if edge.when:
                        branch_pairs.append((edge.when, edge.to))
                    else:
                        normal_targets.append(edge.to)
                if edge.default:
                    default_target = edge.default

            if branch_pairs or default_target is not None:
                targets = [t for _, t in branch_pairs]
                if default_target:
                    targets.append(default_target)
                builder.add_conditional_edges(
                    node.id,
                    self._make_route_fn(
                        branch_pairs,
                        default_target,
                        targets,
                        allow_route_hint=node.type in {"router", "condition"},
                    ),
                    {t: t for t in targets},
                )
            for target in normal_targets:
                builder.add_edge(node.id, target)
            if not outgoing or node.type == "end":
                builder.add_edge(node.id, END)
            elif not branch_pairs and default_target is None and not normal_targets:
                builder.add_edge(node.id, END)

        return builder.compile(checkpointer=checkpointer, store=store)

    @staticmethod
    def _make_route_fn(
        branch_pairs: list[tuple[str | None, str]],
        default_target: str | None,
        targets: list[str],
        *,
        allow_route_hint: bool = False,
    ) -> Any:
        def route(state: dict[str, Any]) -> str:
            route_hint = str(state.get("_route") or "")
            if allow_route_hint and route_hint and route_hint in targets:
                return route_hint
            for when, to in branch_pairs:
                if when:
                    try:
                        if evaluate_condition(when, state):
                            return to
                    except Exception:  # noqa: BLE001 - 表达式异常按未命中处理
                        continue
            if default_target:
                return default_target
            if targets:
                return targets[0]
            return END

        return route


class _NoopToolRunner:
    async def invoke(self, tool: Any, args: dict[str, Any], *, state: dict[str, Any]) -> Any:
        return {"ok": False, "error": "tool_runner_not_configured", "tool": tool.id}


class _NoopRetriever:
    async def search(self, retriever: Any, query: str, *, fusion: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        return []
