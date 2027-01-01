"""阶段 3D：Deep Agent 节点编译/校验测试（离线）。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from langgraph.checkpoint.memory import InMemorySaver

from app.contexts.compilation.application.use_cases import CompileAgentSpecUseCase
from app.contexts.compilation.domain.spec import AgentSpec
from app.contexts.compilation.domain.validation import validate_spec
from app.contexts.compilation.infrastructure.compiler import LangGraphSpecCompiler
from app.contexts.compilation.infrastructure.model_factory import FakeModelFactory
from app.contexts.tools.application.service import ToolExecutionService
from app.contexts.tools.infrastructure.builtin_tools import BuiltinToolBackend
from app.contexts.tools.infrastructure.http_tool import HttpToolBackend
from app.contexts.tools.infrastructure.secret_resolver import EnvSecretResolver


def _tool_service() -> ToolExecutionService:
    resolver = EnvSecretResolver()
    http = HttpToolBackend(resolver)
    builtin = BuiltinToolBackend(http_backend=http, secret_resolver=resolver)
    return ToolExecutionService(backends={"builtin": builtin, "http": http})


def _base_spec(**node_patch: Any) -> dict[str, Any]:
    node: dict[str, Any] = {
        "id": "researcher",
        "type": "deep_agent",
        "model": "default",
        "prompt": "p_system",
    }
    node.update(node_patch)
    return {
        "schema_version": "1.0",
        "agent": {"id": "deep-agent", "name": "deep-agent"},
        "models": {"default": {"provider": "openai", "name": "fake"}},
        "prompts": {"p_system": {"name": "system", "template": "你是研究助手"}},
        "state": {"channels": [{"name": "messages", "type": "messages", "reducer": "add_messages"}]},
        "tools": [{"id": "echo_tool", "type": "builtin", "config": {"builtin": "echo"}}],
        "graph": {
            "entry": "researcher",
            "nodes": [node, {"id": "finish", "type": "end"}],
            "edges": [{"from": "researcher", "to": "finish"}],
        },
    }


def _compile(raw: dict[str, Any]) -> Any:
    spec = AgentSpec.model_validate(raw)
    uc = CompileAgentSpecUseCase(LangGraphSpecCompiler(), max_cache=4)
    return uc.execute(
        spec,
        model_factory=FakeModelFactory(),
        tool_runner=_tool_service(),
        retriever_port=None,  # type: ignore[arg-type]
        checkpointer=InMemorySaver(),
    )


async def test_deep_agent_compile_and_run__AC_P3D_01() -> None:
    raw = _base_spec(
        planning=True,
        backend="state",
        tools=["echo_tool"],
        subagents=[
            {"name": "helper", "description": "辅助子 Agent", "prompt": "p_system", "tools": ["echo_tool"]},
            {"name": "researcher2", "description": "第二个子 Agent", "model": "default"},
        ],
        permissions=[{"operations": ["write"], "paths": ["/secrets/**"], "mode": "deny"}],
        interrupt_on={"write_file": True},
        rubric={"criteria": ["回答清晰", "有依据"], "max_iterations": 2},
    )
    spec = AgentSpec.model_validate(raw)
    assert validate_spec(spec).findings == []
    outcome = _compile(raw)
    assert outcome.ok is True, outcome.findings
    assert "researcher" in outcome.mermaid
    state = await outcome.graph.ainvoke(
        {"messages": [{"role": "user", "content": "你好"}]},
        config={"configurable": {"thread_id": "deep-1"}},
    )
    assert state["messages"]
    assert "fake" in str(state["messages"][-1].content).lower() or "已收到请求" in str(state["messages"][-1].content)


def test_deep_agent_validation_findings__AC_P3D_02() -> None:
    # 缺 model / prompt
    res = validate_spec(AgentSpec.model_validate(_base_spec(model=None, prompt=None)))
    codes = {f.code for f in res.findings if f.severity == "error"}
    assert {"MODEL_REQUIRED", "MISSING_PROMPT"} <= codes

    # 子 Agent 缺 name/description、重名、引用未定义 tool/model/prompt
    bad_subs = _base_spec(
        subagents=[
            {"name": "", "description": ""},
            {"name": "dup", "description": "a", "tools": ["missing_tool"], "model": "missing_model", "prompt": "missing_prompt"},
            {"name": "dup", "description": "b"},
        ]
    )
    res2 = validate_spec(AgentSpec.model_validate(bad_subs))
    codes2 = {f.code for f in res2.findings if f.severity == "error"}
    assert "SUBAGENT_NAME_REQUIRED" in codes2
    assert "SUBAGENT_DESCRIPTION_REQUIRED" in codes2
    assert "SUBAGENT_NAME_DUPLICATE" in codes2
    assert "TOOL_NOT_FOUND" in codes2
    assert "MODEL_NOT_FOUND" in codes2
    assert "PROMPT_NOT_FOUND" in codes2

    # 权限/rubric/interrupt_on 非法
    bad_cfg = _base_spec(
        permissions=[{"operations": ["execute"], "paths": [], "mode": "maybe"}],
        rubric={"criteria": [], "max_iterations": 0},
        interrupt_on=["write_file"],
    )
    res3 = validate_spec(AgentSpec.model_validate(bad_cfg))
    codes3 = {f.code for f in res3.findings if f.severity == "error"}
    assert {"INVALID_PERMISSION", "RUBRIC_CRITERIA_REQUIRED", "RUBRIC_MAX_ITERATIONS_REQUIRED", "INVALID_INTERRUPT_ON"} <= codes3

    # sandbox backend 阶段 6 之前不支持
    res4 = validate_spec(AgentSpec.model_validate(_base_spec(backend="sandbox")))
    assert any(f.code == "BACKEND_UNSUPPORTED" for f in res4.findings if f.severity == "error")


def test_deep_agent_backend_safety__AC_P3D_03(tmp_path: Path) -> None:
    # 默认 backend state，不暴露宿主 FS/shell
    default_outcome = _compile(_base_spec())
    assert default_outcome.ok is True

    # filesystem 必须显式 root_dir
    missing_root = validate_spec(AgentSpec.model_validate(_base_spec(backend={"type": "filesystem"})))
    assert any(f.code == "FILESYSTEM_ROOT_REQUIRED" for f in missing_root.findings if f.severity == "error")
    bad_root = validate_spec(AgentSpec.model_validate(_base_spec(backend={"type": "filesystem", "root_dir": "/../etc"})))
    assert any(f.code == "FILESYSTEM_ROOT_INVALID" for f in bad_root.findings if f.severity == "error")

    # 合法 workspace root_dir 可编译
    fs_outcome = _compile(_base_spec(backend={"type": "filesystem", "root_dir": str(tmp_path)}))
    assert fs_outcome.ok is True, fs_outcome.findings
