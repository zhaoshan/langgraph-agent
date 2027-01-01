"""推理节点：agent / router / human。"""

from __future__ import annotations

import re
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.types import Command, interrupt

from app.contexts.compilation.domain.expressions import evaluate_condition, extract_keywords
from app.contexts.compilation.domain.spec import NodeDef
from app.contexts.compilation.infrastructure.middleware_factory import build_middlewares
from app.contexts.compilation.infrastructure.node_types.common import dynamic_pydantic_model, node_options
from app.contexts.compilation.infrastructure.rendering import last_user_text, render_template


def _evidence_block(state: dict[str, Any]) -> str:
    docs = state.get("retrieved_docs")
    if not isinstance(docs, list) or not docs:
        return ""
    lines: list[str] = []
    for idx, doc in enumerate(docs[:6]):
        if not isinstance(doc, dict):
            continue
        content = str(doc.get("content") or "").strip()
        if not content:
            continue
        source = str(doc.get("source") or doc.get("document_title") or doc.get("document_id") or "")
        lines.append(f"[{idx + 1}] 来源: {source}\n{content[:1200]}")
    if not lines:
        return ""
    return "以下是本轮检索到的知识库证据，请优先依据这些内容回答，并注明来源：\n" + "\n\n".join(lines)


def compile_agent(ctx: Any, node: NodeDef) -> tuple[Any, dict[str, Any]]:
    from langchain.agents import create_agent

    model = ctx.create_model(node.model)
    tools = ctx.build_tools(node.tools)
    middlewares = build_middlewares(ctx.spec, node, ctx.model_factory)
    prompt = ctx.spec.prompts.get(node.prompt or "")
    prompt_template = prompt.template if prompt else ""
    agent = create_agent(
        model=model,
        tools=tools,
        system_prompt=None,
        middleware=middlewares,
        name=node.id,
    )

    async def fn(state: dict[str, Any]) -> dict[str, Any]:
        prev = list(state.get("messages", []) or [])
        system_text = render_template(prompt_template, ctx.render_values(state)) if prompt_template else ""
        evidence = _evidence_block(state)
        if evidence:
            system_text = f"{system_text}\n\n{evidence}" if system_text else evidence
        input_messages: list[Any] = ([SystemMessage(content=system_text)] if system_text else []) + prev
        result = await agent.ainvoke({"messages": input_messages})
        msgs = result.get("messages", [])
        new_msgs = msgs[len(input_messages) :]
        return {"messages": new_msgs} if new_msgs else {}

    return fn, node_options(node)


def _short_intent(target: str) -> str:
    return target[: -len("_agent")] if target.endswith("_agent") else target


def _keyword_route(node: NodeDef, query: str) -> str:
    q = query.lower()
    rules = sorted(node.rules, key=lambda r: r.priority, reverse=True)
    for rule in rules:
        if not rule.to:
            continue
        kws = extract_keywords(rule.when)
        if any(kw and kw in q for kw in kws):
            return rule.to
    if node.default:
        return node.default
    return rules[0].to if rules else ""


async def _llm_route(ctx: Any, node: NodeDef, state: dict[str, Any], query: str) -> str:
    prompt = ctx.spec.prompts.get(node.prompt or "")
    rules_text = "\n".join(
        f"- {i + 1}. 条件: {r.when} -> 目标: {r.to}" for i, r in enumerate(node.rules)
    )
    base = render_template(prompt.template, ctx.render_values(state)) if prompt else ""
    ask = (
        f"{base}\n\n用户消息：{query}\n可选规则：\n{rules_text}\n"
        f"只输出 JSON：{{\"choice\": \"<目标节点 id>\"}}"
    )
    model = ctx.create_model(node.model)
    resp = await model.ainvoke([HumanMessage(content=ask)])
    text = str(getattr(resp, "content", resp))
    m = re.search(r'"choice"\s*:\s*"([^"]+)"', text)
    if m:
        candidate = m.group(1)
        targets = {r.to for r in node.rules} | ({node.default} if node.default else set())
        if candidate in targets:
            return candidate
    # 文本中直接出现某目标节点 id
    for target in {r.to for r in node.rules} | ({node.default} if node.default else set()):
        if target and target in text:
            return target
    raise ValueError("unparseable router output")


def compile_router(ctx: Any, node: NodeDef) -> tuple[Any, dict[str, Any]]:
    use_command = not ctx.has_branch_edges(node.id)
    mode = node.mode or "keyword"

    async def fn(state: dict[str, Any]) -> Any:
        query = last_user_text(state)
        target = ""
        if mode == "llm_rules":
            try:
                target = await _llm_route(ctx, node, state, query)
            except Exception:  # noqa: BLE001 - LLM 路由失败降级为关键词/默认
                target = _keyword_route(node, query)
        elif mode == "expr":
            for rule in sorted(node.rules, key=lambda r: r.priority, reverse=True):
                if rule.when and evaluate_condition(rule.when, state):
                    target = rule.to
                    break
            target = target or node.default or ""
        else:  # keyword / 默认
            target = _keyword_route(node, query)
        update = {"_route": target, "intent": _short_intent(target)}
        if use_command and target:
            return Command(update=update, goto=target)
        return update

    return fn, node_options(node)


def compile_human(ctx: Any, node: NodeDef) -> tuple[Any, dict[str, Any]]:
    response_model = dynamic_pydantic_model(node.id, node.response_schema)
    channel = node.result_channel or "approval"

    def fn(state: dict[str, Any]) -> dict[str, Any]:
        prompt_text = render_template(
            node.prompt_template or node.title or f"请确认 {node.id}", ctx.render_values(state)
        )
        payload = {"kind": node.kind, "node_id": node.id, "prompt": prompt_text}
        decision = interrupt(payload, response_schema=response_model) if response_model else interrupt(payload)
        if hasattr(decision, "model_dump"):
            value = decision.model_dump()
        elif isinstance(decision, dict):
            value = decision
        else:
            value = {"value": decision}
        return {channel: value}

    return fn, node_options(node)
