"""预置 Agent 模板（供 Agents 首页「从模板创建」使用）。"""

from __future__ import annotations

import copy
from typing import Any


def _env_ref(name: str) -> str:
    """构造环境变量密钥引用（不存放明文密钥）。"""
    return "env:" + name


_DEEPSEEK_MODEL = {
    "provider": "deepseek",
    "name": "deepseek-flash",
    "temperature": 0.2,
    "max_tokens": 4096,
    "base_url": "https://api.deepseek.com",
    "secret_ref": _env_ref("LLM_DEEPSEEK_API_KEY"),
}

_CORE_CHANNELS = [
    {"name": "messages", "type": "messages", "reducer": "add_messages", "description": "对话历史"},
    {"name": "intent", "type": "string", "description": "路由结果"},
    {"name": "_route", "type": "string", "description": "内部路由提示"},
    {"name": "approval", "type": "object", "reducer": "merge", "default": {}, "description": "人工审批结果"},
    {"name": "handoff", "type": "object", "reducer": "merge", "default": {}, "description": "转人工信息"},
    {"name": "tool_results", "type": "list", "reducer": "append", "default": [], "description": "工具执行结果"},
    {"name": "retrieved_docs", "type": "list", "reducer": "replace", "default": [], "description": "检索证据"},
]

_SYSTEM_PROMPT = {
    "name": "系统提示",
    "template": "你是 {{agent_name}} 的智能助手。请基于可用工具和上下文准确、简洁地回答；不确定时明确说明，不要编造。",
    "variables": ["agent_name"],
}

_RUNTIME = {"durability": "async", "recursion_limit": 25, "run_timeout_seconds": 120, "max_concurrency": 4}


def _base(name: str, description: str, tags: list[str], graph: dict[str, Any], tools: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {
        "schema_version": "1.0",
        "agent": {"name": name, "description": description, "tags": tags, "default_language": "zh-CN"},
        "models": {"default": copy.deepcopy(_DEEPSEEK_MODEL)},
        "prompts": {"p_system": copy.deepcopy(_SYSTEM_PROMPT)},
        "state": {"channels": copy.deepcopy(_CORE_CHANNELS)},
        "graph": graph,
        "tools": tools or [],
        "runtime": copy.deepcopy(_RUNTIME),
    }


TEMPLATES: list[dict[str, Any]] = [
    {
        "id": "tool_assistant",
        "name": "工具调用助手",
        "description": "ReAct 型 Agent：挂载 current_time / echo 内置工具，演示模型-工具循环。",
        "tags": ["template", "tools"],
        "spec": _base(
            "工具调用助手",
            "演示 Agent 工具调用循环的基础模板",
            ["template", "tools"],
            {
                "entry": "assistant",
                "nodes": [
                    {"id": "assistant", "type": "agent", "title": "助手", "model": "default", "prompt": "p_system", "tools": ["current_time", "echo"]},
                    {"id": "finish", "type": "end", "title": "结束"},
                ],
                "edges": [{"from": "assistant", "to": "finish"}],
            },
            tools=[
                {"id": "current_time", "name": "当前时间", "type": "builtin", "config": {"builtin": "current_time"}, "input_schema": {"type": "object", "properties": {"timezone": {"type": "string"}}}},
                {"id": "echo", "name": "Echo", "type": "builtin", "config": {"builtin": "echo"}, "input_schema": {"type": "object", "properties": {"text": {"type": "string"}}}},
            ],
        ),
    },
    {
        "id": "approval_flow",
        "name": "人工审批流程",
        "description": "LLM 生成方案 → human 节点 interrupt 审批（approved/note）→ 结束。",
        "tags": ["template", "hitl"],
        "spec": _base(
            "人工审批流程",
            "演示 human 节点 interrupt / response_schema / resume",
            ["template", "hitl"],
            {
                "entry": "draft",
                "nodes": [
                    {"id": "draft", "type": "llm", "title": "生成方案", "model": "default", "prompt": "p_system", "template": "请给出处理方案"},
                    {"id": "approval", "type": "human", "title": "人工审批", "kind": "approve", "prompt_template": "是否批准该操作？", "response_schema": {"type": "object", "required": ["approved"], "properties": {"approved": {"type": "boolean"}, "note": {"type": "string"}}}},
                    {"id": "finish", "type": "end", "title": "结束"},
                ],
                "edges": [{"from": "draft", "to": "approval"}, {"from": "approval", "to": "finish"}],
            },
        ),
    },
    {
        "id": "deep_research",
        "name": "Deep Agent 研究助手",
        "description": "deep_agent 节点：子 Agent 委派、状态文件后端、权限规则与 rubric 自评。",
        "tags": ["template", "deep_agent"],
        "spec": _base(
            "Deep Agent 研究助手",
            "展示 Deep Agents harness 的声明式配置",
            ["template", "deep_agent"],
            {
                "entry": "deep_research",
                "nodes": [
                    {
                        "id": "deep_research",
                        "type": "deep_agent",
                        "title": "深度研究",
                        "model": "default",
                        "prompt": "p_system",
                        "tools": ["webfetch"],
                        "backend": "state",
                        "planning": {"enabled": True},
                        "subagents": [
                            {"name": "web_researcher", "description": "检索并核对公开资料，返回带来源摘要", "prompt": "p_system", "tools": ["webfetch"]},
                        ],
                        "permissions": [
                            {"operations": ["read"], "paths": ["/workspace/**"], "mode": "allow"},
                            {"operations": ["write"], "paths": ["/secrets/**"], "mode": "deny"},
                        ],
                        "rubric": {"criteria": ["回答清晰", "关键结论有来源"], "max_iterations": 2},
                    },
                    {"id": "finish", "type": "end", "title": "结束"},
                ],
                "edges": [{"from": "deep_research", "to": "finish"}],
            },
            tools=[
                {"id": "webfetch", "name": "网页抓取", "type": "builtin", "config": {"builtin": "webfetch"}, "input_schema": {"type": "object", "required": ["url"], "properties": {"url": {"type": "string"}}}},
            ],
        ),
    },
]


def list_agent_templates() -> list[dict[str, Any]]:
    return copy.deepcopy(TEMPLATES)
