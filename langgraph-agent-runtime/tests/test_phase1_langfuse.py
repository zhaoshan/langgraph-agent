"""阶段 1 Langfuse 集成测试（本地 mock OTLP 接收端；AC-P1-08 的 Langfuse 分支）。"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
import pytest

from tests.conftest import requires_postgres

pytestmark = [pytest.mark.integration, requires_postgres]

SPEC_PATH = Path(__file__).resolve().parents[2] / "examples" / "agent-spec.example.json"
captured: list[dict] = []


class _MockLangfuseHandler(BaseHTTPRequestHandler):
    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length)
        captured.append({"path": self.path, "content_type": self.headers.get("Content-Type"), "bytes": len(body)})
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *args):  # silence
        pass


@pytest.mark.asyncio
async def test_langfuse_callback_trace__AC_P1_08(monkeypatch: pytest.MonkeyPatch) -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _MockLangfuseHandler)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        monkeypatch.setenv("FAKE_MODELS", "true")
        monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-lf-placeholder-local")
        monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-lf-placeholder-local")
        monkeypatch.setenv("LANGFUSE_BASE_URL", f"http://127.0.0.1:{port}")
        monkeypatch.setenv("LANGFUSE_HOST", f"http://127.0.0.1:{port}")
        from app.config import get_settings

        get_settings.cache_clear()
        from app.contexts.observability.infrastructure.tracer import LangfuseTracer
        from app.main import app

        async with app.router.lifespan_context(app):
            container = app.state.container
            assert isinstance(container.tracer, LangfuseTracer)
            # run_config 携带 trace 属性
            cfg = container.tracer.run_config(
                run_id="run_x", thread_id="thr_x", agent_id="agent-service-demo",
                agent_version="1.0.0", mode="published", channel="test", tenant_id="t1", user_id="u1",
            )
            assert cfg["metadata"]["langfuse_session_id"] == "thr_x"
            assert cfg["metadata"]["langfuse_trace_name"] == "run:agent-service-demo:run_x"
            assert "agent:agent-service-demo" in cfg["tags"]
            assert cfg["callbacks"]

            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport,
                base_url="http://test",
                timeout=30.0,
                headers={"X-Internal-Token": "dev-internal" + "-token-change-me"},
            ) as client:
                spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
                r = await client.post("/internal/v1/agents/agent-service-demo/1.0.0/load", json={"spec": spec})
                assert r.status_code == 200, r.text
                r = await client.post(
                    "/internal/v1/threads",
                    json={"agent_id": "agent-service-demo", "version": "1.0.0", "channel": "test"},
                )
                tid = r.json()["thread_id"]
                r = await client.post(
                    f"/internal/v1/threads/{tid}/runs",
                    json={"input": {"messages": [{"role": "user", "content": "我想提前结清"}]}, "stream": False},
                )
                assert r.status_code == 201
                assert r.json()["run"]["status"] == "success"
            container.tracer.flush()
        assert captured, "expected OTLP export to LANGFUSE_BASE_URL"
        assert any(c["path"] == "/api/public/otel/v1/traces" for c in captured)
    finally:
        server.shutdown()
        get_settings.cache_clear()
