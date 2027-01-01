"""阶段 1 编译器单元测试（离线）：AC-P1-01 / AC-P1-02。"""

from __future__ import annotations

import copy
import json
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver

from app.contexts.compilation.application.use_cases import CompileAgentSpecUseCase
from app.contexts.compilation.domain.expressions import (
    evaluate_condition,
    extract_keywords,
    validate_condition_syntax,
)
from app.contexts.compilation.domain.spec import AgentSpec
from app.contexts.compilation.infrastructure.compiler import LangGraphSpecCompiler
from app.contexts.compilation.infrastructure.model_factory import FakeModelFactory

SPEC_PATH = Path(__file__).resolve().parents[2] / "examples" / "agent-spec.example.json"


def load_spec() -> dict:
    return json.loads(SPEC_PATH.read_text(encoding="utf-8"))


def compile_dict(raw: dict):
    spec = AgentSpec.model_validate(raw)
    uc = CompileAgentSpecUseCase(LangGraphSpecCompiler())
    return uc.execute(
        spec,
        model_factory=FakeModelFactory(),
        tool_runner=None,  # type: ignore[arg-type]
        retriever_port=None,  # type: ignore[arg-type]
        checkpointer=InMemorySaver(),
    )


def test_compile_valid_spec_returns_hash_and_mermaid__AC_P1_01() -> None:
    res = compile_dict(load_spec())
    assert res.ok is True
    assert len(res.spec_hash) == 64
    assert res.compiler_version
    assert res.graph is not None
    assert "intent_router" in res.mermaid and "approval" in res.mermaid
    # 指纹确定性 + 同 spec 二次编译命中缓存
    res2 = compile_dict(load_spec())
    assert res2.spec_hash == res.spec_hash
    assert res2.ok is True


def test_compile_cache_reuses_result__AC_P1_01() -> None:
    spec = AgentSpec.model_validate(load_spec())
    uc = CompileAgentSpecUseCase(LangGraphSpecCompiler())
    kw = dict(model_factory=FakeModelFactory(), tool_runner=None, retriever_port=None, checkpointer=InMemorySaver())
    first = uc.execute(spec, **kw)  # type: ignore[arg-type]
    second = uc.execute(spec, **kw)  # type: ignore[arg-type]
    assert first.ok and second.ok
    assert first.cached is False and second.cached is True
    assert first.graph is second.graph


def test_invalid_spec_findings__AC_P1_02() -> None:
    base = load_spec()

    # 1) 未定义节点引用
    bad = copy.deepcopy(base)
    bad["graph"]["edges"].append({"from": "intent_router", "to": "ghost_node"})
    res = compile_dict(bad)
    assert res.ok is False
    codes = {f.code for f in res.errors}
    assert "EDGE_TARGET_NOT_FOUND" in codes

    # 2) entry 不存在
    bad = copy.deepcopy(base)
    bad["graph"]["entry"] = "no_such_entry"
    res = compile_dict(bad)
    assert res.ok is False
    assert "ENTRY_NOT_FOUND" in {f.code for f in res.errors}

    # 3) 无 end 节点 / 无 path to end
    bad = copy.deepcopy(base)
    bad["graph"]["nodes"] = [n for n in bad["graph"]["nodes"] if n["type"] != "end"]
    res = compile_dict(bad)
    assert res.ok is False
    assert "NO_END_NODE" in {f.code for f in res.errors}

    # 4) 存在循环但缺 recursion_limit
    bad = copy.deepcopy(base)
    bad["graph"]["recursion_limit"] = None
    bad["runtime"]["recursion_limit"] = None
    bad["graph"]["edges"].append({"from": "finish", "to": "intent_router"})
    res = compile_dict(bad)
    assert res.ok is False
    assert "CYCLE_REQUIRES_RECURSION_LIMIT" in {f.code for f in res.errors}

    # 5) 提示词引用不存在 + 不支持节点类型
    bad = copy.deepcopy(base)
    bad["graph"]["nodes"][2]["prompt"] = "p_missing"
    bad["graph"]["nodes"].append({"id": "unknown", "type": "unsupported_node", "title": "未支持"})
    res = compile_dict(bad)
    assert res.ok is False
    codes = {f.code for f in res.errors}
    assert "PROMPT_NOT_FOUND" in codes
    assert "NODE_TYPE_UNSUPPORTED" in codes

    # 所有 finding 均含结构化字段
    for f in res.findings:
        assert f.severity in {"error", "warning"}
        assert f.code and f.path and f.message


def test_condition_expression_evaluator() -> None:
    state = {"intent": "account", "approval": {"approved": True}, "state": {"needs_human": False}, "n": 3}
    assert evaluate_condition("intent == 'account'", state) is True
    assert evaluate_condition("intent != 'knowledge'", state) is True
    assert evaluate_condition("approval.approved == true", state) is True
    assert evaluate_condition("state.needs_human == true", state) is False
    assert evaluate_condition("intent == 'account' and approval.approved == true", state) is True
    assert evaluate_condition("intent == 'x' or n >= 3", state) is True
    assert evaluate_condition("n > 5", state) is False
    assert validate_condition_syntax("intent == 'account'") is None
    assert validate_condition_syntax("1 == = 2") is not None
    kws = extract_keywords("用户明确要求转人工或投诉")
    assert "人工" in kws and "投诉" in kws


def test_compiler_core_channels_presets__AC_P1_01() -> None:
    from app.contexts.compilation.domain.spec import AgentSpec as SpecModel
    from app.contexts.compilation.infrastructure.compiler import CORE_CHANNELS, build_state_schema

    names = {c.name for c in CORE_CHANNELS}
    assert {"messages", "intent", "_route", "approval", "handoff", "tool_results", "retrieved_docs"} <= names
    schema = build_state_schema(SpecModel.model_validate(load_spec()))
    assert "intent" in schema.__annotations__


def test_tool_type_only_builtin_or_http__AC_P1_02() -> None:
    bad = load_spec()
    bad["tools"][0]["type"] = "mcp"
    res = compile_dict(bad)
    assert res.ok is False
    finding = next(f for f in res.errors if f.code == "TOOL_TYPE_UNSUPPORTED")
    assert finding.path == "tools[0].type"

