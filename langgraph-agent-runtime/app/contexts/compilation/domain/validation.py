"""AgentSpec 编译前硬校验（纯领域逻辑，无 I/O、无框架依赖）。"""

from __future__ import annotations

from collections import deque

from app.contexts.compilation.domain.expressions import validate_condition_syntax
from app.contexts.compilation.domain.findings import ValidationReport
from app.contexts.compilation.domain.spec import AgentSpec, EdgeDef, NodeDef

SUPPORTED_SCHEMA_VERSION = "1.0"
SUPPORTED_NODE_TYPES = {
    "agent",
    "llm",
    "router",
    "condition",
    "human",
    "tool",
    "template",
    "subgraph",
    "handoff",
    "retrieval",
    "end",
    "deep_agent",
}
SUPPORTED_CHANNEL_TYPES = {"messages", "string", "number", "boolean", "object", "list", "dict", "integer"}
VALID_CHANNEL_REDUCERS = {"", "append", "replace", "merge", "add_messages"}


def _targets_of_edge(edge: EdgeDef) -> list[str]:
    out: list[str] = []
    if isinstance(edge.to, str) and edge.to:
        out.append(edge.to)
    elif isinstance(edge.to, list):
        out.extend(b.to for b in edge.to if b.to)
    if edge.default:
        out.append(edge.default)
    return out


def _node_route_targets(node: NodeDef) -> list[str]:
    out = [r.to for r in node.rules if r.to]
    if node.default:
        out.append(node.default)
    if node.type == "condition":
        out.extend(c.to for c in node.cases if c.to)
        if node.default:
            out.append(node.default)
    return out


def _outgoing_map(spec: AgentSpec) -> dict[str, list[str]]:
    node_ids = {n.id for n in spec.graph.nodes}
    adj: dict[str, list[str]] = {nid: [] for nid in node_ids}
    for edge in spec.graph.edges:
        if edge.from_ in adj:
            for t in _targets_of_edge(edge):
                if t in node_ids:
                    adj[edge.from_].append(t)
    for node in spec.graph.nodes:
        for t in _node_route_targets(node):
            if t in node_ids and t not in adj.get(node.id, []):
                adj.setdefault(node.id, []).append(t)
    return adj


def _reachable(adj: dict[str, list[str]], start: str) -> set[str]:
    seen: set[str] = set()
    q: deque[str] = deque([start])
    while q:
        cur = q.popleft()
        if cur in seen:
            continue
        seen.add(cur)
        for nxt in adj.get(cur, []):
            if nxt not in seen:
                q.append(nxt)
    return seen


def _has_cycle(adj: dict[str, list[str]], start: str) -> bool:
    color: dict[str, int] = {}  # 0=unvisited,1=visiting,2=done

    def dfs(node: str) -> bool:
        color[node] = 1
        for nxt in adj.get(node, []):
            c = color.get(nxt, 0)
            if c == 1:
                return True
            if c == 0 and dfs(nxt):
                return True
        color[node] = 2
        return False

    return dfs(start)


def validate_spec(spec: AgentSpec) -> ValidationReport:
    report = ValidationReport()

    if spec.schema_version != SUPPORTED_SCHEMA_VERSION:
        report.add("error", "UNSUPPORTED_SCHEMA_VERSION", "schema_version", f"不支持的 schema_version: {spec.schema_version}")

    nodes = spec.graph.nodes
    if not nodes:
        report.add("error", "EMPTY_GRAPH", "graph.nodes", "图中至少需要一个节点")
        return report

    # ---- 节点 id 唯一 / 类型
    seen_ids: set[str] = set()
    for i, node in enumerate(nodes):
        path = f"graph.nodes[{i}]"
        if node.id in seen_ids:
            report.add("error", "DUPLICATE_NODE_ID", f"{path}.id", f"节点 id 重复: {node.id}")
        seen_ids.add(node.id)
        if node.type not in SUPPORTED_NODE_TYPES:
            report.add("error", "NODE_TYPE_UNSUPPORTED", f"{path}.type", f"不支持的节点类型: {node.type}（阶段 1 支持: {sorted(SUPPORTED_NODE_TYPES)}）")

    # ---- tools：AgentSpec 只允许 builtin（runtime 内置执行器）/ http（固定地址 HTTP）
    supported_tool_types = {"builtin", "http"}
    for i, tdef in enumerate(spec.tools):
        if tdef.type not in supported_tool_types:
            report.add(
                "error",
                "TOOL_TYPE_UNSUPPORTED",
                f"tools[{i}].type",
                f"不支持的工具类型: {tdef.type}（仅支持 builtin / http；MCP/Skill 请使用 builtin mcp_call/skill_call）",
            )

    # ---- entry
    if not spec.graph.entry:
        report.add("error", "MISSING_ENTRY", "graph.entry", "缺少 graph.entry")
    elif spec.graph.entry not in seen_ids:
        report.add("error", "ENTRY_NOT_FOUND", "graph.entry", f"entry 引用了不存在的节点: {spec.graph.entry}")

    # ---- models / prompts
    model_keys = set(spec.models.keys())
    prompt_keys = set(spec.prompts.keys())
    for i, node in enumerate(nodes):
        path = f"graph.nodes[{i}]"
        if node.type in {"agent", "llm"}:
            if not node.model:
                report.add("error", "MODEL_REQUIRED", f"{path}.model", f"{node.type} 节点必须指定 model")
            elif node.model not in model_keys:
                report.add("error", "MODEL_NOT_FOUND", f"{path}.model", f"未定义的模型: {node.model}")
            if not node.prompt:
                report.add("warning", "MISSING_PROMPT", f"{path}.prompt", f"{node.type} 节点未指定 prompt")
            elif node.prompt not in prompt_keys:
                report.add("error", "PROMPT_NOT_FOUND", f"{path}.prompt", f"未定义的提示词: {node.prompt}")
        if node.type == "router" and node.mode == "llm_rules":
            if node.model and node.model not in model_keys:
                report.add("error", "MODEL_NOT_FOUND", f"{path}.model", f"未定义的模型: {node.model}")
            if node.prompt and node.prompt not in prompt_keys:
                report.add("error", "PROMPT_NOT_FOUND", f"{path}.prompt", f"未定义的提示词: {node.prompt}")

        # ---- tools / retrievers / subgraphs refs
        tool_ids = {t.id for t in spec.tools}
        for j, tid in enumerate(node.tools):
            if tid not in tool_ids:
                report.add("error", "TOOL_NOT_FOUND", f"{path}.tools[{j}]", f"未定义的工具: {tid}")
        retriever_ids = {r.id for r in spec.retrievers}
        for j, rid in enumerate(node.retrievers):
            if rid not in retriever_ids:
                report.add("error", "RETRIEVER_NOT_FOUND", f"{path}.retrievers[{j}]", f"未定义的检索器: {rid}")
        if node.type == "subgraph":
            if not node.ref:
                report.add("error", "SUBGRAPH_REF_REQUIRED", f"{path}.ref", "subgraph 节点必须指定 ref")
            elif node.ref not in {s.id for s in spec.subgraphs}:
                report.add("error", "SUBGRAPH_NOT_FOUND", f"{path}.ref", f"未定义的子图: {node.ref}")

        # ---- router/condition
        if node.type == "router":
            if node.rules:
                if not node.default:
                    report.add("error", "ROUTER_DEFAULT_MISSING", f"{path}.default", "router 配置 rules 时必须提供 default")
                for j, rule in enumerate(node.rules):
                    if not rule.to:
                        report.add("error", "ROUTER_RULE_TARGET_MISSING", f"{path}.rules[{j}].to", "router rule 缺少 to")
                    elif rule.to not in seen_ids:
                        report.add("error", "ROUTER_RULE_TARGET_NOT_FOUND", f"{path}.rules[{j}].to", f"router 目标节点不存在: {rule.to}")
            if node.default and node.default not in seen_ids:
                report.add("error", "ROUTER_DEFAULT_NOT_FOUND", f"{path}.default", f"router default 目标不存在: {node.default}")
        if node.type == "condition":
            if node.expr:
                err = validate_condition_syntax(node.expr)
                if err:
                    report.add("error", "INVALID_EXPRESSION", f"{path}.expr", err)
            for j, case in enumerate(node.cases):
                if not case.to or case.to not in seen_ids:
                    report.add("error", "CONDITION_TARGET_NOT_FOUND", f"{path}.cases[{j}].to", f"condition 目标不存在: {case.to}")
                if case.when:
                    err = validate_condition_syntax(case.when)
                    if err:
                        report.add("error", "INVALID_EXPRESSION", f"{path}.cases[{j}].when", err)

        # ---- human
        if node.type == "human" and node.response_schema is not None:
            rs = node.response_schema
            if not isinstance(rs, dict) or rs.get("type") != "object" or not isinstance(rs.get("properties"), dict):
                report.add("error", "INVALID_RESPONSE_SCHEMA", f"{path}.response_schema", "response_schema 必须为 type=object 且包含 properties 的 JSON Schema")

    # ---- deep_agent
    for i, node in enumerate(nodes):
        if node.type != "deep_agent":
            continue
        path = f"graph.nodes[{i}]"
        if not node.model:
            report.add("error", "MODEL_REQUIRED", f"{path}.model", "deep_agent 节点必须指定 model")
        elif node.model not in model_keys:
            report.add("error", "MODEL_NOT_FOUND", f"{path}.model", f"未定义的模型: {node.model}")
        if not node.prompt:
            report.add("error", "MISSING_PROMPT", f"{path}.prompt", "deep_agent 节点必须指定 prompt")
        elif node.prompt not in prompt_keys:
            report.add("error", "PROMPT_NOT_FOUND", f"{path}.prompt", f"未定义的提示词: {node.prompt}")
        sub_names: set[str] = set()
        for j, sub in enumerate(node.subagents or []):
            sp = f"{path}.subagents[{j}]"
            if not isinstance(sub, dict):
                report.add("error", "INVALID_SUBAGENT", sp, "subagent 必须为对象")
                continue
            name = str(sub.get("name") or "").strip()
            desc = str(sub.get("description") or "").strip()
            if not name:
                report.add("error", "SUBAGENT_NAME_REQUIRED", f"{sp}.name", "subagent 缺少 name")
            elif name in sub_names:
                report.add("error", "SUBAGENT_NAME_DUPLICATE", f"{sp}.name", f"subagent 名称重复: {name}")
            else:
                sub_names.add(name)
            if not desc:
                report.add("error", "SUBAGENT_DESCRIPTION_REQUIRED", f"{sp}.description", "subagent 缺少 description")
            if sub.get("model") and sub.get("model") not in model_keys:
                report.add("error", "MODEL_NOT_FOUND", f"{sp}.model", f"未定义的模型: {sub.get('model')}")
            if sub.get("prompt") and sub.get("prompt") not in prompt_keys:
                report.add("error", "PROMPT_NOT_FOUND", f"{sp}.prompt", f"未定义的提示词: {sub.get('prompt')}")
            for k, tid in enumerate(sub.get("tools") or []):
                if tid not in tool_ids:
                    report.add("error", "TOOL_NOT_FOUND", f"{sp}.tools[{k}]", f"未定义的工具: {tid}")
        backend = node.backend
        backend_type = backend if isinstance(backend, str) else (backend or {}).get("type", "state") if isinstance(backend, dict) else "state"
        if backend_type not in {"state", "store", "filesystem", "composite"}:
            report.add("error", "BACKEND_UNSUPPORTED", f"{path}.backend", f"不支持的 backend: {backend_type}（阶段 3 支持 state/store/filesystem/composite）")
        if backend_type == "filesystem":
            cfg = backend if isinstance(backend, dict) else {}
            root_dir = str(cfg.get("root_dir") or "").strip()
            if not root_dir:
                report.add("error", "FILESYSTEM_ROOT_REQUIRED", f"{path}.backend.root_dir", "filesystem backend 必须显式配置 root_dir 白名单")
            elif root_dir in {"/", "\\"} or ".." in root_dir:
                report.add("error", "FILESYSTEM_ROOT_INVALID", f"{path}.backend.root_dir", "root_dir 不能为根目录或包含 ..")
        for j, perm in enumerate(node.permissions or []):
            pp = f"{path}.permissions[{j}]"
            if not isinstance(perm, dict):
                report.add("error", "INVALID_PERMISSION", pp, "permission 必须为对象")
                continue
            ops = perm.get("operations") or []
            if not ops or any(op not in {"read", "write"} for op in ops):
                report.add("error", "INVALID_PERMISSION", f"{pp}.operations", "operations 只能包含 read/write")
            paths = perm.get("paths") or []
            if not isinstance(paths, list) or not paths:
                report.add("error", "INVALID_PERMISSION", f"{pp}.paths", "paths 必须为非空数组")
            if perm.get("mode", "allow") not in {"allow", "deny", "interrupt"}:
                report.add("error", "INVALID_PERMISSION", f"{pp}.mode", "mode 只能为 allow/deny/interrupt")
        if node.interrupt_on is not None and not isinstance(node.interrupt_on, dict):
            report.add("error", "INVALID_INTERRUPT_ON", f"{path}.interrupt_on", "interrupt_on 必须为对象")
        if node.rubric is not None:
            if not isinstance(node.rubric, dict):
                report.add("error", "INVALID_RUBRIC", f"{path}.rubric", "rubric 必须为对象")
            else:
                criteria = node.rubric.get("criteria")
                if not isinstance(criteria, list) or not criteria:
                    report.add("error", "RUBRIC_CRITERIA_REQUIRED", f"{path}.rubric.criteria", "rubric 必须提供非空 criteria")
                max_iter = node.rubric.get("max_iterations")
                if not isinstance(max_iter, int) or isinstance(max_iter, bool) or max_iter <= 0:
                    report.add("error", "RUBRIC_MAX_ITERATIONS_REQUIRED", f"{path}.rubric.max_iterations", "rubric 必须提供正整数 max_iterations")

    # ---- edges
    for i, edge in enumerate(spec.graph.edges):
        path = f"graph.edges[{i}]"
        if edge.from_ not in seen_ids:
            report.add("error", "EDGE_SOURCE_NOT_FOUND", f"{path}.from", f"边的起点节点不存在: {edge.from_}")
        if isinstance(edge.to, str) and edge.to and edge.to not in seen_ids:
            report.add("error", "EDGE_TARGET_NOT_FOUND", f"{path}.to", f"边的目标节点不存在: {edge.to}")
        elif isinstance(edge.to, list):
            for j, branch in enumerate(edge.to):
                if not branch.to:
                    report.add("error", "EDGE_BRANCH_TARGET_MISSING", f"{path}.to[{j}].to", "分支缺少目标节点")
                elif branch.to not in seen_ids:
                    report.add("error", "EDGE_TARGET_NOT_FOUND", f"{path}.to[{j}].to", f"分支目标节点不存在: {branch.to}")
                if branch.when:
                    err = validate_condition_syntax(branch.when)
                    if err:
                        report.add("error", "INVALID_EXPRESSION", f"{path}.to[{j}].when", err)
        if edge.default and edge.default not in seen_ids:
            report.add("error", "EDGE_DEFAULT_NOT_FOUND", f"{path}.default", f"默认分支目标不存在: {edge.default}")
        if edge.when:
            err = validate_condition_syntax(edge.when)
            if err:
                report.add("error", "INVALID_EXPRESSION", f"{path}.when", err)

    # ---- state channels
    for i, ch in enumerate(spec.state.channels):
        path = f"state.channels[{i}]"
        if ch.type not in SUPPORTED_CHANNEL_TYPES:
            report.add("error", "UNSUPPORTED_CHANNEL_TYPE", f"{path}.type", f"不支持的状态通道类型: {ch.type}")
        if ch.reducer not in VALID_CHANNEL_REDUCERS:
            report.add("error", "UNSUPPORTED_REDUCER", f"{path}.reducer", f"不支持的 reducer: {ch.reducer}")

    # ---- 可达性 / end / cycle
    end_ids = {n.id for n in nodes if n.type == "end"}
    if not end_ids:
        report.add("error", "NO_END_NODE", "graph.nodes", "流程缺少 type=end 的结束节点")
    adj = _outgoing_map(spec)
    if spec.graph.entry in seen_ids:
        reached = _reachable(adj, spec.graph.entry)
        for node in nodes:
            if node.id not in reached:
                report.add("warning", "UNREACHABLE_NODE", f"graph.nodes[{nodes.index(node)}]", f"节点不可达: {node.id}")
        if end_ids and not (reached & end_ids):
            report.add("error", "NO_PATH_TO_END", "graph", "从 entry 出发没有到达结束节点（type=end）的路径")
        if _has_cycle(adj, spec.graph.entry) and spec.effective_recursion_limit() is None:
            report.add("error", "CYCLE_REQUIRES_RECURSION_LIMIT", "graph.recursion_limit", "图存在循环但未设置 recursion_limit")
    else:
        if _has_cycle(adj, nodes[0].id) and spec.effective_recursion_limit() is None:
            report.add("error", "CYCLE_REQUIRES_RECURSION_LIMIT", "graph.recursion_limit", "图存在循环但未设置 recursion_limit")

    return report
