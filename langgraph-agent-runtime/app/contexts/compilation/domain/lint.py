"""AgentSpec 静态审计（warning 级别，不阻断编译/发布）。"""

from __future__ import annotations

from app.contexts.compilation.domain.findings import ValidationReport
from app.contexts.compilation.domain.spec import AgentSpec

KNOWN_MIDDLEWARE = {
    "summarization",
    "human_in_the_loop",
    "tool_error",
    "tool_retry",
    "model_retry",
    "model_fallback",
    "model_call_limit",
    "tool_call_limit",
    "pii",
    "context_editing",
    "tool_selector",
    "tool_search",
    "model_router",
    "rubric",
    "subagent",
    "filesystem",
    "auto_mode",
    "todo_list",
}


def lint_spec(spec: AgentSpec) -> ValidationReport:
    report = ValidationReport()
    tool_ids = {t.id for t in spec.tools}
    tool_map = spec.tool_map()

    for i, node in enumerate(spec.graph.nodes):
        path = f"graph.nodes[{i}]"
        if node.type == "agent":
            if not node.max_iterations:
                report.add("warning", "AGENT_MAX_ITERATIONS_MISSING", f"{path}.max_iterations", "agent 节点未设置 max_iterations，可能无界循环")
            for m in node.middleware:
                if m not in KNOWN_MIDDLEWARE and not any(mw.type == m for mw in spec.middleware):
                    report.add("warning", "UNKNOWN_MIDDLEWARE", f"{path}.middleware", f"未知的 middleware: {m}")
        if node.type in {"agent", "subgraph"}:
            for j, tid in enumerate(node.tools):
                tdef = tool_map.get(tid)
                if tdef and (tdef.consequential or tdef.approval_required) and not node.middleware and not any(
                    mw.type == "human_in_the_loop" for mw in spec.middleware
                ):
                    report.add("warning", "CONSEQUENTIAL_TOOL_WITHOUT_APPROVAL", f"{path}.tools[{j}]", f"敏感工具 {tid} 未配置审批（human_in_the_loop / human 节点）")
        if node.type == "human":
            if node.timeout_seconds is None and spec.interrupts.default_timeout_seconds is None:
                report.add("warning", "HUMAN_TIMEOUT_MISSING", f"{path}.timeout_seconds", "human 节点未设置超时策略")
        if node.type == "llm" and not node.prompt:
            report.add("warning", "LLM_WITHOUT_PROMPT", f"{path}.prompt", "llm 节点未指定 prompt")

    if not spec.guardrails:
        report.add("warning", "GUARDRAILS_MISSING", "guardrails", "未配置输入/输出护栏")
    if not spec.runtime.run_timeout_seconds:
        report.add("warning", "RUN_TIMEOUT_MISSING", "runtime.run_timeout_seconds", "未设置 run 超时")
    _ = tool_ids
    return report
