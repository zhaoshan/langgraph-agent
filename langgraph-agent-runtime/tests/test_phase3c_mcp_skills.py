"""阶段 3C：MCP 工具执行器与中间件映射测试（离线）。"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import pytest

from app.contexts.compilation.domain.spec import AgentSpec, NodeDef, ToolDef
from app.contexts.compilation.infrastructure.middleware_factory import build_middlewares
from app.contexts.compilation.infrastructure.model_factory import FakeModelFactory
from app.contexts.tools.application.service import ToolExecutionService
from app.contexts.tools.infrastructure.builtin_tools import BuiltinToolBackend
from app.contexts.tools.infrastructure.http_tool import HttpToolBackend
from app.contexts.tools.infrastructure.mcp_tool import McpToolBackend
from app.contexts.tools.infrastructure.secret_resolver import EnvSecretResolver


class _Block:
    def __init__(self, text: str) -> None:
        self.text = text

    def model_dump(self) -> dict[str, Any]:
        return {"type": "text", "text": self.text}


class _Result:
    def __init__(self, texts: list[str], is_error: bool = False) -> None:
        self.content = [_Block(t) for t in texts]
        self.is_error = is_error


async def test_mcp_tool_backend__AC_P3C_01(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEST_MCP_TOKEN", "mcp-secret")
    calls: dict[str, Any] = {}

    @asynccontextmanager
    async def fake_session(url: str, headers: dict[str, str], timeout: float) -> AsyncIterator[Any]:
        calls["url"] = url
        calls["headers"] = headers
        calls["timeout"] = timeout

        class Session:
            async def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> Any:
                calls["name"] = name
                calls["arguments"] = arguments
                if name == "boom":
                    raise RuntimeError("rpc error")
                if name == "slow":
                    import asyncio

                    await asyncio.sleep(5)
                    return _Result(["late"])
                if name == "tool_err":
                    return _Result(["bad input"], is_error=True)
                return _Result(["line1", "line2"])

        yield Session()

    resolver = EnvSecretResolver()
    backend = McpToolBackend(resolver, session_factory=fake_session)
    builtin = BuiltinToolBackend(http_backend=HttpToolBackend(resolver), secret_resolver=resolver, mcp_backend=backend)
    svc = ToolExecutionService(backends={"builtin": builtin})
    ok_tool = ToolDef(
        id="mcp_tool",
        type="builtin",
        config={"builtin": "mcp_call", "url": "https://mcp.example.com/mcp", "tool_name": "search", "auth_ref": "env:" + "TEST_MCP_TOKEN"},
        input_schema={"type": "object", "properties": {"arguments": {"type": "object"}}},
        timeout_seconds=5,
    )
    res = await svc.invoke(ok_tool, {"arguments": {"q": "hello"}}, state={})
    assert res["ok"] is True
    assert res["data"]["text"] == "line1\nline2"
    assert calls["url"] == "https://mcp.example.com/mcp"
    assert calls["headers"]["Authorization"] == "Bearer mcp-secret"
    assert calls["name"] == "search" and calls["arguments"] == {"q": "hello"}

    # 工具返回 error
    err_tool = ToolDef(id="e", type="builtin", config={"builtin": "mcp_call", "url": "https://x/mcp", "tool_name": "tool_err"}, timeout_seconds=5)
    res_err = await svc.invoke(err_tool, {}, state={})
    assert res_err["ok"] is False and res_err["error_code"] == "TOOL_MCP_ERROR"
    assert "bad input" in res_err["error"]

    # rpc 异常
    boom_tool = ToolDef(id="b", type="builtin", config={"builtin": "mcp_call", "url": "https://x/mcp", "tool_name": "boom"}, timeout_seconds=5)
    res_boom = await svc.invoke(boom_tool, {}, state={})
    assert res_boom["ok"] is False and res_boom["error_code"] == "TOOL_MCP_ERROR"

    # 超时
    slow_tool = ToolDef(id="s", type="builtin", config={"builtin": "mcp_call", "url": "https://x/mcp", "tool_name": "slow"}, timeout_seconds=0.05)
    res_slow = await svc.invoke(slow_tool, {}, state={})
    assert res_slow["ok"] is False and res_slow["error_code"] == "TOOL_TIMEOUT"

    # 缺配置/缺密钥
    bad_cfg = await svc.invoke(ToolDef(id="bad", type="builtin", config={"builtin": "mcp_call"}), {}, state={})
    assert bad_cfg["ok"] is False and bad_cfg["error_code"] == "TOOL_CONFIG_INVALID"
    missing_secret = ToolDef(
        id="ms",
        type="builtin",
        config={"builtin": "mcp_call", "url": "https://x/mcp", "tool_name": "search", "auth_ref": "env:" + "NOT_SET_MCP_TOKEN_XYZ"},
    )
    res_ms = await svc.invoke(missing_secret, {}, state={})
    assert res_ms["ok"] is False and res_ms["error_code"] == "TOOL_SECRET_MISSING"


def test_middleware_mapping__AC_P3C_04() -> None:
    spec = AgentSpec.model_validate(
        {
            "schema_version": "1.0",
            "agent": {"id": "mw-agent", "name": "mw"},
            "models": {"default": {"provider": "openai", "name": "fake"}},
            "middleware": [
                {"type": "summarization", "max_tokens_before_summary": 4000, "messages_to_keep": 6},
                {"type": "tool_error"},
                {"type": "tool_retry", "max_retries": 1, "on_failure": "continue"},
                {"type": "model_retry", "max_retries": 1},
                {"type": "model_call_limit", "max_calls": 5},
                {"type": "pii", "mode": "mask"},
                {"type": "human_in_the_loop", "interrupt_on": {"create_refund": True}},
                {"type": "unknown_middleware"},
            ],
        }
    )
    node = NodeDef(
        id="agent_node",
        type="agent",
        model="default",
        middleware=["summarization", "tool_error", "tool_retry", "model_retry", "model_call_limit", "pii", "human_in_the_loop", "unknown_middleware"],
    )
    middlewares = build_middlewares(spec, node, FakeModelFactory())
    names = {type(m).__name__ for m in middlewares}
    assert "SummarizationMiddleware" in names
    assert "ToolErrorMiddleware" in names
    assert "ToolRetryMiddleware" in names
    assert "ModelRetryMiddleware" in names
    assert "ModelCallLimitMiddleware" in names
    assert "PIIMiddleware" in names
    assert "HumanInTheLoopMiddleware" in names
    assert len(middlewares) == 7
