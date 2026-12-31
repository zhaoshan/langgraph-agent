"""阶段 3A 工具执行器测试（离线）：builtin/http/secret_ref/tool 节点接入。"""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from langgraph.checkpoint.memory import InMemorySaver

from app.contexts.compilation.application.use_cases import CompileAgentSpecUseCase
from app.contexts.compilation.domain.spec import AgentSpec, ToolDef
from app.contexts.compilation.infrastructure.compiler import LangGraphSpecCompiler
from app.contexts.compilation.infrastructure.model_factory import FakeModelFactory
from app.contexts.compilation.infrastructure.tools_factory import build_langchain_tool
from app.contexts.tools.application.service import ToolExecutionService
from app.contexts.tools.infrastructure.builtin_tools import BuiltinToolBackend
from app.contexts.tools.infrastructure.http_tool import HttpToolBackend
from app.contexts.tools.infrastructure.secret_resolver import EnvSecretResolver


def _service(transport: httpx.AsyncBaseTransport | None = None) -> ToolExecutionService:
    resolver = EnvSecretResolver()
    http_backend = HttpToolBackend(resolver, transport=transport)
    builtin_backend = BuiltinToolBackend(http_backend=http_backend, secret_resolver=resolver)
    return ToolExecutionService(backends={"builtin": builtin_backend, "http": http_backend})


def _ref(name: str) -> str:
    return "env:" + name


def _tool(**kwargs: Any) -> ToolDef:
    base: dict[str, Any] = {"id": "t1", "name": "t1", "type": "builtin", "config": {}}
    base.update(kwargs)
    return ToolDef(**base)


async def test_builtin_tools_and_argument_validation__AC_P3A_02() -> None:
    svc = _service()
    echo = _tool(
        id="echo_tool",
        config={"builtin": "echo"},
        input_schema={"type": "object", "required": ["text"], "properties": {"text": {"type": "string"}}},
    )
    missing = await svc.invoke(echo, {}, state={})
    assert missing["ok"] is False
    assert missing["error_code"] == "TOOL_ARGUMENT_INVALID"
    assert "text" in missing["error"]
    assert set(missing) >= {"ok", "data", "error", "error_code", "truncated", "attempts", "duration_ms"}

    wrong_type = await svc.invoke(echo, {"text": 123}, state={})
    assert wrong_type["ok"] is False and wrong_type["error_code"] == "TOOL_ARGUMENT_INVALID"

    ok = await svc.invoke(echo, {"text": "hi"}, state={})
    assert ok["ok"] is True
    assert ok["data"] == {"echo": {"text": "hi"}}
    assert ok["attempts"] == 1 and ok["duration_ms"] >= 0 and ok["truncated"] is False

    now = await svc.invoke(_tool(id="now", config={"builtin": "current_time"}), {}, state={})
    assert now["ok"] is True and isinstance(now["data"]["iso"], str)

    handoff = await svc.invoke(_tool(id="ho", config={"builtin": "handoff"}), {"queue": "vip", "reason": "timeout"}, state={})
    assert handoff["ok"] is True and handoff["data"]["handoff"] == {"queue": "vip", "reason": "timeout"}

    not_impl = await svc.invoke(
        ToolDef(id="search_kb", type="builtin", config={"builtin": "retriever_search", "retriever": "kb"}),
        {"query": "x"},
        state={},
    )
    assert not_impl["ok"] is False
    assert not_impl["error_code"] == "TOOL_NOT_IMPLEMENTED"
    assert "phase 1" not in (not_impl["error"] or "")

    unsupported = await svc.invoke(ToolDef(id="sk", type="skill", config={}), {}, state={})
    assert unsupported["ok"] is False and unsupported["error_code"] == "TOOL_TYPE_UNSUPPORTED"


async def test_secret_resolver__AC_P3A_05(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEST_TOOL_SECRET_KEY", "secret-value-1")
    monkeypatch.setenv("CRM_API_TOKEN", "secret-value-2")
    resolver = EnvSecretResolver()
    assert resolver.resolve("env:TEST_TOOL_SECRET_KEY") == "secret-value-1"
    assert resolver.resolve("secret://env/TEST_TOOL_SECRET_KEY") == "secret-value-1"
    assert resolver.resolve("secret://crm_api_token") == "secret-value-2"
    assert resolver.resolve("env:NOT_EXIST_TOOL_SECRET_XYZ") is None
    assert resolver.resolve("plaintext-secret") is None
    assert resolver.resolve("") is None


async def test_http_tool_headers_template_retry_truncation__AC_P3A_03(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEST_TOOL_API_KEY", "sk-http-secret")
    monkeypatch.setenv("TEST_TOOL_TRACE", "trace-456")
    seen: list[dict[str, Any]] = []
    attempts = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["n"] += 1
        seen.append(
            {
                "method": request.method,
                "url": str(request.url),
                "headers": {k.lower(): v for k, v in request.headers.items()},
                "body": request.content.decode() if request.content else "",
            }
        )
        if request.url.path.startswith("/retry"):
            if attempts["n"] == 1:
                return httpx.Response(500, text="boom")
            return httpx.Response(200, json={"retried": True})
        if request.url.path.startswith("/large"):
            return httpx.Response(200, text="x" * 300, headers={"content-type": "text/plain"})
        return httpx.Response(200, json={"ok": True, "id": "acc-1"})

    svc = _service(httpx.MockTransport(handler))
    tool = _tool(
        id="get_account",
        type="http",
        config={
            "method": "POST",
            "url": "https://api.example.com/accounts/{customer_id}",
            "secret_ref": _ref("TEST_TOOL_API_KEY"),
            "headers": {"X-Trace": "{{secret:TEST_TOOL_TRACE}}", "Content-Type": "application/json"},
        },
        input_schema={
            "type": "object",
            "required": ["customer_id", "amount"],
            "properties": {"customer_id": {"type": "string"}, "amount": {"type": "number"}},
        },
        timeout_seconds=2,
        retry={"max_retries": 1, "backoff_ms": 0},
    )
    res = await svc.invoke(tool, {"customer_id": "u 1", "amount": 10, "idempotency_key": "idem-123"}, state={})
    assert res["ok"] is True
    assert res["data"]["status_code"] == 200
    assert res["data"]["body"] == {"ok": True, "id": "acc-1"}
    assert res["attempts"] == 1
    assert seen[0]["method"] == "POST"
    assert seen[0]["url"].endswith("/accounts/u%201")
    assert seen[0]["headers"]["authorization"] == "Bearer sk-http-secret"
    assert seen[0]["headers"]["x-trace"] == "trace-456"
    assert seen[0]["headers"]["idempotency-key"] == "idem-123"
    assert json.loads(seen[0]["body"]) == {"amount": 10}

    # 5xx 重试后成功
    attempts["n"] = 0
    seen.clear()
    retry_tool = _tool(
        id="retry_tool",
        type="http",
        config={"method": "GET", "url": "https://api.example.com/retry"},
        retry={"max_retries": 1, "backoff_ms": 0},
    )
    res2 = await svc.invoke(retry_tool, {"q": "a b"}, state={})
    assert res2["ok"] is True and res2["attempts"] == 2
    assert seen[-1]["url"].endswith("/retry?q=a+b")
    assert seen[0]["url"].endswith("/retry?q=a+b")

    # 响应截断
    large_tool = _tool(
        id="large_tool",
        type="http",
        config={"method": "GET", "url": "https://api.example.com/large", "max_response_chars": 64},
    )
    res3 = await svc.invoke(large_tool, {}, state={})
    assert res3["ok"] is True and res3["truncated"] is True
    assert len(res3["data"]["body"]) == 64


async def test_http_tool_errors_and_no_retry_4xx__AC_P3A_03(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEST_TOOL_API_KEY_2", "key")
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if request.url.path == "/404":
            return httpx.Response(404, json={"detail": "not found"})
        if request.url.path == "/timeout":
            raise httpx.ReadTimeout("timeout", request=request)
        if request.url.path == "/network":
            raise httpx.ConnectError("refused", request=request)
        return httpx.Response(500, text="server error")

    svc = _service(httpx.MockTransport(handler))
    not_found = _tool(
        id="nf",
        type="http",
        config={"url": "https://api.example.com/404"},
        retry={"max_retries": 2, "backoff_ms": 0},
    )
    res = await svc.invoke(not_found, {}, state={})
    assert res["ok"] is False
    assert res["error_code"] == "TOOL_HTTP_ERROR"
    assert "404" in res["error"]
    assert res["attempts"] == 1
    assert res["data"]["status_code"] == 404
    assert calls["n"] == 1

    calls["n"] = 0
    timeout_tool = _tool(
        id="to",
        type="http",
        config={"url": "https://api.example.com/timeout"},
        timeout_seconds=0.05,
        retry={"max_retries": 2, "backoff_ms": 0},
    )
    res2 = await svc.invoke(timeout_tool, {}, state={})
    assert res2["ok"] is False and res2["error_code"] == "TOOL_TIMEOUT"
    assert res2["attempts"] == 3 and calls["n"] == 3

    calls["n"] = 0
    net_tool = _tool(
        id="net",
        type="http",
        config={"url": "https://api.example.com/network"},
        retry={"max_retries": 1, "backoff_ms": 0},
    )
    res3 = await svc.invoke(net_tool, {}, state={})
    assert res3["ok"] is False and res3["error_code"] == "TOOL_NETWORK_ERROR"
    assert res3["attempts"] == 2

    calls["n"] = 0
    missing_secret = _tool(
        id="ms",
        type="http",
        config={"url": "https://api.example.com/ok", "secret_ref": _ref("NOT_SET_SECRET_XYZ")},
    )
    res4 = await svc.invoke(missing_secret, {}, state={})
    assert res4["ok"] is False and res4["error_code"] == "TOOL_SECRET_MISSING"
    assert calls["n"] == 0


async def test_tool_node_and_agent_tool_integration__AC_P3A_04() -> None:
    svc = _service()
    spec = AgentSpec.model_validate(
        {
            "schema_version": "1.0",
            "agent": {"id": "tool-agent", "name": "tool-agent"},
            "models": {"default": {"provider": "openai", "name": "fake"}},
            "state": {"channels": [{"name": "messages", "type": "messages", "reducer": "add_messages"}, {"name": "tool_results", "type": "list", "reducer": "append"}]},
            "graph": {
                "entry": "call_tool",
                "nodes": [
                    {"id": "call_tool", "type": "tool", "tools": ["echo_tool"], "metadata": {"args": {"text": "hello"}}},
                    {"id": "finish", "type": "end"},
                ],
                "edges": [{"from": "call_tool", "to": "finish"}],
            },
            "tools": [
                {
                    "id": "echo_tool",
                    "type": "builtin",
                    "config": {"builtin": "echo"},
                    "input_schema": {"type": "object", "required": ["text"], "properties": {"text": {"type": "string"}}},
                },
                {"id": "search_kb", "type": "builtin", "config": {"builtin": "retriever_search", "retriever": "kb"}},
            ],
        }
    )
    use_case = CompileAgentSpecUseCase(LangGraphSpecCompiler(), max_cache=4)
    outcome = use_case.execute(
        spec,
        model_factory=FakeModelFactory(),
        tool_runner=svc,
        retriever_port=None,  # type: ignore[arg-type]
        checkpointer=InMemorySaver(),
    )
    assert outcome.ok is True, outcome.findings
    state = await outcome.graph.ainvoke({"messages": []}, config={"configurable": {"thread_id": "t-tool"}})
    results = state["tool_results"]
    assert results[0]["tool_id"] == "echo_tool"
    assert results[0]["result"]["ok"] is True
    assert results[0]["result"]["data"] == {"echo": {"text": "hello"}}

    # agent 节点使用的 StructuredTool 包装返回统一 ToolResult JSON
    echo_def = spec.tool_map()["echo_tool"]
    lc_tool = build_langchain_tool(echo_def, svc)
    out = await lc_tool.ainvoke({"text": "agent"})
    parsed = json.loads(out)
    assert parsed["ok"] is True and parsed["data"] == {"echo": {"text": "agent"}}

    # 示例 Agent 的 search_kb（retriever_search）返回结构化未实现错误
    kb_res = await svc.invoke(spec.tool_map()["search_kb"], {"query": "提前结清"}, state={})
    assert kb_res["ok"] is False and kb_res["error_code"] == "TOOL_NOT_IMPLEMENTED"
    assert "phase 1" not in (kb_res["error"] or "")
