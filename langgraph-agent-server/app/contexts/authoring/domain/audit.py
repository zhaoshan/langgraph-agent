"""定义静态审计 v1（确定性规则，无 LLM；服务端侧发布参考）。"""

from __future__ import annotations

from typing import Any


def _finding(severity: str, code: str, path: str, message: str) -> dict[str, str]:
    return {"severity": severity, "code": code, "path": path, "message": message}


def audit_spec(spec: dict[str, Any]) -> list[dict[str, str]]:
    findings: list[dict[str, str]] = []
    spec = spec or {}
    agent = spec.get("agent") or {}
    graph = spec.get("graph") or {}
    nodes = graph.get("nodes") or []
    tools = {str(t.get("id")): t for t in (spec.get("tools") or []) if isinstance(t, dict)}
    middleware = spec.get("middleware") or []

    if not str(agent.get("name") or "").strip():
        findings.append(_finding("warning", "AGENT_NAME_MISSING", "agent.name", "Agent 名称未填写"))
    if not str(agent.get("description") or "").strip():
        findings.append(_finding("warning", "AGENT_DESCRIPTION_MISSING", "agent.description", "Agent 描述未填写"))

    has_approval = any(isinstance(n, dict) and n.get("type") in {"human", "handoff"} for n in nodes) or any(
        isinstance(m, dict) and m.get("type") == "human_in_the_loop" for m in middleware
    )

    for i, node in enumerate(nodes):
        if not isinstance(node, dict):
            continue
        ntype = node.get("type")
        path = f"graph.nodes[{i}]"
        if ntype == "agent" and not node.get("max_iterations"):
            findings.append(_finding("warning", "AGENT_MAX_ITERATIONS_MISSING", f"{path}.max_iterations", "agent 节点未设置 max_iterations"))
        if ntype in {"agent", "subgraph"}:
            for j, tid in enumerate(node.get("tools") or []):
                tdef = tools.get(str(tid))
                if tdef and (tdef.get("consequential") or tdef.get("approval_required")) and not has_approval:
                    findings.append(
                        _finding(
                            "warning",
                            "CONSEQUENTIAL_TOOL_WITHOUT_APPROVAL",
                            f"{path}.tools[{j}]",
                            f"敏感工具 {tid} 未配置审批（human 节点 / human_in_the_loop）",
                        )
                    )
        if ntype == "human" and node.get("timeout_seconds") is None and not (spec.get("interrupts") or {}).get("default_timeout_seconds"):
            findings.append(_finding("warning", "HUMAN_TIMEOUT_MISSING", f"{path}.timeout_seconds", "human 节点未设置超时策略"))
        if ntype == "llm" and not node.get("prompt"):
            findings.append(_finding("warning", "LLM_WITHOUT_PROMPT", f"{path}.prompt", "llm 节点未指定 prompt"))

    has_end = any(isinstance(n, dict) and n.get("type") == "end" for n in nodes)
    if not has_end:
        findings.append(_finding("error", "NO_END_NODE", "graph.nodes", "流程缺少 type=end 的结束节点"))
    if not spec.get("guardrails"):
        findings.append(_finding("warning", "GUARDRAILS_MISSING", "guardrails", "未配置输入/输出护栏"))
    if not (spec.get("runtime") or {}).get("run_timeout_seconds"):
        findings.append(_finding("warning", "RUN_TIMEOUT_MISSING", "runtime.run_timeout_seconds", "未设置 run 超时"))

    return findings
