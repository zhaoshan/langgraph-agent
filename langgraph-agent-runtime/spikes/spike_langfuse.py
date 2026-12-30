"""阶段 0 Spike C：LangGraph → Langfuse 回调接入验证（本地 mock OTLP 接收端，无需 Langfuse 云端账号）。

验证：
1. `langfuse.langchain.CallbackHandler` 可直接放入 LangGraph 运行 config 的 callbacks（无需 LangSmith 账号）
2. `metadata.langfuse_session_id`（= thread_id）、`langfuse_user_id`、`langfuse_trace_name`、`langfuse_tags` 生效
3. graph invoke/stream 产生 OTLP 导出请求到配置的 LANGFUSE_HOST

运行：
    cd langgraph-agent-runtime && .venv/bin/python spikes/spike_langfuse.py
"""

from __future__ import annotations

import json
import os
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_core.messages import HumanMessage
from langgraph.graph import END, START, MessagesState, StateGraph

captured: list[dict] = []


class MockLangfuseHandler(BaseHTTPRequestHandler):
    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length)
        captured.append({
            "path": self.path,
            "content_type": self.headers.get("Content-Type"),
            "bytes": len(body),
            "has_thread_tag": b"thread:" in body or b"spike" in body,
        })
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *args):  # silence
        pass


def start_mock_server() -> tuple[ThreadingHTTPServer, int]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), MockLangfuseHandler)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, port


def build_graph():
    model = FakeListChatModel(responses=["langfuse trace ok"])

    def call_model(state: MessagesState):
        return {"messages": [model.invoke(state["messages"])]}

    b = StateGraph(MessagesState)
    b.add_node("call_model", call_model)
    b.add_edge(START, "call_model")
    b.add_edge("call_model", END)
    return b.compile()


def main() -> dict:
    server, port = start_mock_server()
    os.environ["LANGFUSE_HOST"] = f"http://127.0.0.1:{port}"
    os.environ["LANGFUSE_PUBLIC_KEY"] = "pk-lf-placeholder-local"
    os.environ["LANGFUSE_SECRET_KEY"] = "sk-lf-placeholder-local"
    os.environ["LANGFUSE_TRACING_ENABLED"] = "true"
    os.environ["LANGSMITH_TRACING"] = "false"

    from langfuse import get_client
    from langfuse.langchain import CallbackHandler

    client = get_client()
    handler = CallbackHandler()
    graph = build_graph()
    thread_id = f"thread-spike-{uuid.uuid4().hex[:6]}"
    config = {
        "configurable": {"thread_id": thread_id},
        "callbacks": [handler],
        "tags": ["agent:agent-service-demo", "version:0.1.0", "mode:draft"],
        "metadata": {
            "langfuse_session_id": thread_id,
            "langfuse_user_id": "tenant-demo:user-1",
            "langfuse_trace_name": "run:agent-service-demo:spike",
            "langfuse_tags": ["agent:agent-service-demo", "version:0.1.0", "mode:draft", "source:spike"],
            "run_id": "run_spike_001",
        },
    }
    result = graph.invoke(
        {"messages": [HumanMessage("hello langfuse")]},
        config=config,
    )
    client.flush()
    server.shutdown()
    summary = {
        "reply": result["messages"][-1].content,
        "thread_id": thread_id,
        "otlp_requests": len(captured),
        "requests": captured,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    assert captured, "expected at least one OTLP export request to LANGFUSE_HOST"
    return summary


if __name__ == "__main__":
    main()
