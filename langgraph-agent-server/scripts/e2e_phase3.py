#!/usr/bin/env python3
"""阶段 3 端到端验证（真实 uvicorn runtime + server，FAKE_MODELS=true）。

覆盖：3A 工具注册表 + tool/HTTP 执行器；3B 知识库检索 + fusion + Store 记忆；
3C MCP/技能注册表 CRUD；3D deep_agent 节点编译与运行。

运行：
    cd langgraph-agent-server && .venv/bin/python scripts/e2e_phase3.py
环境变量：E2E_RUNTIME_PORT（默认 8120）、E2E_SERVER_PORT（默认 8192）
"""

from __future__ import annotations

import json
import os
import subprocess  # nosec B404 - e2e 脚本使用受控解释器路径启动本地测试服务
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx

SERVER_DIR = Path(__file__).resolve().parents[1]
ROOT = SERVER_DIR.parent
RUNTIME_DIR = ROOT / "langgraph-agent-runtime"

try:
    from dotenv import load_dotenv

    for env_path in (SERVER_DIR / ".env", ROOT / ".env"):
        if env_path.exists():
            load_dotenv(env_path, override=False)
except ImportError:
    pass

RUNTIME_PORT = int(os.environ.get("E2E_RUNTIME_PORT", "8120"))
SERVER_PORT = int(os.environ.get("E2E_SERVER_PORT", "8192"))
FAKE_HTTP_PORT = int(os.environ.get("E2E_HTTP_PORT", "8199"))
RUNTIME_BASE = f"http://127.0.0.1:{RUNTIME_PORT}"
SERVER_BASE = f"http://127.0.0.1:{SERVER_PORT}"
TOKEN = os.environ.get("INTERNAL_TOKEN") or ("dev-internal" + "-token-change-me")


def check(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)
    print(f"  ✅ {msg}")


def wait_health(client: httpx.Client, url: str, timeout: float = 40.0) -> dict:
    deadline = time.time() + timeout
    last = ""
    while time.time() < deadline:
        try:
            r = client.get(url)
            if r.status_code == 200:
                return r.json()
        except Exception as exc:  # noqa: BLE001
            last = f"{type(exc).__name__}: {exc}"
        time.sleep(0.3)
    raise RuntimeError(f"not healthy: {url} ({last})")


def collect_sse(client: httpx.Client, method: str, path: str, body: dict | None = None) -> list[dict]:
    events: list[dict] = []
    with client.stream(method, f"{SERVER_BASE}{path}", json=body) as resp:
        if resp.status_code not in (200, 201):
            raise AssertionError(f"{method} {path} -> {resp.status_code} {resp.read().decode()[:600]}")
        for line in resp.iter_lines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))
    return events


class _FakeHttp(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        if self.path.startswith("/echo/"):
            item = self.path.rsplit("/", 1)[-1]
            payload = json.dumps({"echo": item, "auth": bool(self.headers.get("Authorization"))}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        self.send_response(404)
        self.end_headers()

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return


def _agent_spec(agent_id: str, nodes: list[dict], edges: list[dict], *, tools: list[dict] | None = None, retrievers: list[dict] | None = None, channels: list[dict] | None = None) -> dict:
    return {
        "schema_version": "1.0",
        "agent": {"id": agent_id, "name": f"E2E-{agent_id}", "description": "phase3 e2e"},
        "models": {"default": {"provider": "openai", "name": "fake", "temperature": 0.2, "max_tokens": 256}},
        "prompts": {"p_system": {"name": "system", "template": "你是测试助手"}},
        "state": {
            "channels": channels
            or [
                {"name": "messages", "type": "messages", "reducer": "add_messages"},
                {"name": "tool_results", "type": "list", "reducer": "append", "default": []},
                {"name": "retrieved_docs", "type": "list", "reducer": "replace", "default": []},
            ]
        },
        "graph": {"entry": nodes[0]["id"], "nodes": nodes, "edges": edges},
        "tools": tools or [],
        "retrievers": retrievers or [],
        "runtime": {"durability": "async", "recursion_limit": 25, "run_timeout_seconds": 60, "max_concurrency": 4},
    }


def main() -> int:
    env = os.environ.copy()
    env["FAKE_MODELS"] = "true"
    env["LANGFUSE_PUBLIC_KEY"] = ""  # nosec B105 - 显式禁用 Langfuse（离线 e2e）
    env["LANGFUSE_SECRET_KEY"] = ""  # nosec B105 - 显式禁用 Langfuse（离线 e2e）
    env["FAKE_EMBEDDINGS"] = "true"
    env["EMBEDDING_DIMS"] = "64"
    env["INTERNAL_TOKEN"] = TOKEN
    runtime_env = {**env, "RUNTIME_PORT": str(RUNTIME_PORT), "RUNTIME_HOST": "127.0.0.1"}
    server_env = {**env, "SERVER_PORT": str(SERVER_PORT), "SERVER_HOST": "127.0.0.1", "RUNTIME_BASE_URL": RUNTIME_BASE}
    fake_http = ThreadingHTTPServer(("127.0.0.1", FAKE_HTTP_PORT), _FakeHttp)
    thread = threading.Thread(target=fake_http.serve_forever, daemon=True)
    thread.start()
    rt = subprocess.Popen(  # nosec B603 - 受控本地解释器与路径
        [str(RUNTIME_DIR / ".venv/bin/python"), "-m", "app.main"],
        cwd=str(RUNTIME_DIR),
        env=runtime_env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    sv = subprocess.Popen(  # nosec B603 - 受控本地解释器与路径
        [str(SERVER_DIR / ".venv/bin/python"), "-m", "app.main"],
        cwd=str(SERVER_DIR),
        env=server_env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    client = httpx.Client(timeout=90.0, trust_env=False)
    cleanup: dict[str, list[str]] = {"agents": [], "tools": [], "mcp": [], "skills": [], "kcol": []}
    try:
        print("1) 服务健康")
        h_rt = wait_health(client, f"{RUNTIME_BASE}/health")
        h_sv = wait_health(client, f"{SERVER_BASE}/health")
        check(h_rt["status"] == "ok" and h_sv["status"] == "ok", f"runtime={h_rt.get('phase')} server={h_sv.get('phase')}")

        # ---------------- 3A tools registry + executor
        print("2) 工具注册表 CRUD + builtin/http 执行器（3A）")
        tool_id = "e2e_echo_tool"
        client.delete(f"{SERVER_BASE}/api/v1/tools/{tool_id}")
        r = client.post(f"{SERVER_BASE}/api/v1/tools", json={"id": tool_id, "type": "builtin", "config": {"builtin": "echo"}, "input_schema": {"type": "object", "required": ["text"], "properties": {"text": {"type": "string"}}}})
        check(r.status_code == 201, f"create builtin tool -> {r.status_code}")
        cleanup["tools"].append(tool_id)
        http_tool_id = "e2e_http_tool"
        client.delete(f"{SERVER_BASE}/api/v1/tools/{http_tool_id}")
        r = client.post(
            f"{SERVER_BASE}/api/v1/tools",
            json={
                "id": http_tool_id,
                "type": "http",
                "config": {"method": "GET", "url": f"http://127.0.0.1:{FAKE_HTTP_PORT}/echo/{{item}}"},
                "input_schema": {"type": "object", "required": ["item"], "properties": {"item": {"type": "string"}}},
            },
        )
        check(r.status_code == 201, f"create http tool -> {r.status_code}")
        cleanup["tools"].append(http_tool_id)

        spec3a = _agent_spec(
            "e2e3a",
            nodes=[
                {"id": "call_builtin", "type": "tool", "tools": [tool_id], "metadata": {"args": {"text": "hello"}}},
                {"id": "call_http", "type": "tool", "tools": [http_tool_id], "metadata": {"args": {"item": "world"}}},
                {"id": "finish", "type": "end"},
            ],
            edges=[{"from": "call_builtin", "to": "call_http"}, {"from": "call_http", "to": "finish"}],
            tools=[
                {"id": tool_id, "type": "builtin", "config": {"builtin": "echo"}, "input_schema": {"type": "object", "required": ["text"], "properties": {"text": {"type": "string"}}}},
                {"id": http_tool_id, "type": "http", "config": {"method": "GET", "url": f"http://127.0.0.1:{FAKE_HTTP_PORT}/echo/{{item}}"}, "input_schema": {"type": "object", "required": ["item"], "properties": {"item": {"type": "string"}}}},
            ],
        )
        ag = client.post(f"{SERVER_BASE}/api/v1/agents", json={"name": "e2e3a", "spec": spec3a})
        check(ag.status_code == 201, "create 3A agent")
        aid = ag.json()["agent_id"]
        cleanup["agents"].append(aid)
        check(client.post(f"{SERVER_BASE}/api/v1/agents/{aid}/spec/validate").json()["ok"] is True, "3A spec validate ok")
        s3a = client.post(f"{SERVER_BASE}/api/v1/threads", json={"agent_id": aid, "mode": "draft"}).json()
        ev = collect_sse(client, "POST", f"/api/v1/threads/{s3a['thread_id']}/runs", {"input": {"messages": [{"role": "user", "content": "run tools"}]}, "stream": True})
        check(ev[-1]["type"] == "run.completed" and ev[-1]["data"]["status"] == "success", "3A run completed")
        tr = client.get(f"{SERVER_BASE}/api/v1/threads/{s3a['thread_id']}/state").json()["values"].get("tool_results") or []
        check(any(x["tool_id"] == tool_id and x["result"]["ok"] and x["result"]["data"]["echo"]["text"] == "hello" for x in tr), "builtin echo tool result ok")
        check(any(x["tool_id"] == http_tool_id and x["result"]["ok"] and x["result"]["data"]["body"]["echo"] == "world" for x in tr), "http tool result ok")

        # ---------------- 3B knowledge + retrieval + memory
        print("3) 知识库导入/检索 + retrieval 节点 fusion + Store 记忆（3B）")
        col = client.post(f"{SERVER_BASE}/api/v1/knowledge/collections", json={"name": "E2E 知识库"}).json()
        cid = col["collection_id"]
        cleanup["kcol"].append(cid)
        doc = client.post(f"{SERVER_BASE}/api/v1/knowledge/collections/{cid}/documents", json={"title": "指南", "content": "提前结清办理流程：请在官方 APP 提交申请。"})
        check(doc.status_code == 201 and doc.json()["chunk_count"] >= 1, "knowledge doc imported/chunked")
        sr = client.post(f"{SERVER_BASE}/api/v1/knowledge/collections/{cid}/search", json={"query": "提前结清怎么办理", "top_k": 3}).json()
        check(sr["total"] >= 1 and "提前结清" in sr["results"][0]["content"], "server knowledge search returns evidence")

        spec3b = _agent_spec(
            "e2e3b",
            nodes=[
                {"id": "retrieve_kb", "type": "retrieval", "retrievers": ["e2e_kb"], "query_from": "last_user_message", "fusion": {"enabled": True, "alpha": 0.4, "beta": 0.5, "gamma": 0.1, "min_final_score": 0.0, "top_k": 3}},
                {"id": "store_mem", "type": "tool", "tools": ["store_memory"], "metadata": {"args": {"namespace": "e2e:mem", "key": "k1", "value": {"note": "提前结清需要官方APP"}}}},
                {"id": "search_mem", "type": "tool", "tools": ["memory_search"], "metadata": {"args": {"namespace": "e2e:mem", "query": "提前结清", "limit": 3}}},
                {"id": "finish", "type": "end"},
            ],
            edges=[{"from": "retrieve_kb", "to": "store_mem"}, {"from": "store_mem", "to": "search_mem"}, {"from": "search_mem", "to": "finish"}],
            retrievers=[{"id": "e2e_kb", "type": "vector", "config": {"collection": cid}, "top_k": 3, "min_score": 0.0}],
            tools=[
                {"id": "store_memory", "type": "builtin", "config": {"builtin": "store_memory"}},
                {"id": "memory_search", "type": "builtin", "config": {"builtin": "memory_search"}},
            ],
        )
        ag = client.post(f"{SERVER_BASE}/api/v1/agents", json={"name": "e2e3b", "spec": spec3b})
        check(ag.status_code == 201, "create 3B agent")
        aid = ag.json()["agent_id"]
        cleanup["agents"].append(aid)
        check(client.post(f"{SERVER_BASE}/api/v1/agents/{aid}/spec/validate").json()["ok"] is True, "3B spec validate ok")
        s3b = client.post(f"{SERVER_BASE}/api/v1/threads", json={"agent_id": aid, "mode": "draft"}).json()
        ev = collect_sse(client, "POST", f"/api/v1/threads/{s3b['thread_id']}/runs", {"input": {"messages": [{"role": "user", "content": "提前结清怎么办理"}]}, "stream": True})
        check(ev[-1]["type"] == "run.completed" and ev[-1]["data"]["status"] == "success", "3B run completed")
        vals = client.get(f"{SERVER_BASE}/api/v1/threads/{s3b['thread_id']}/state").json()["values"]
        docs = vals.get("retrieved_docs") or []
        check(bool(docs) and "提前结清" in docs[0]["content"] and "fused_score" in docs[0], "retrieval node returns fused evidence")
        tr = vals.get("tool_results") or []
        check(any(x["tool_id"] == "store_memory" and x["result"]["ok"] for x in tr), "store_memory ok")
        check(any(x["tool_id"] == "memory_search" and x["result"]["ok"] and x["result"]["data"]["items"] for x in tr), "memory_search finds stored item")
        mem_items = client.get(f"{SERVER_BASE}/api/v1/memory/items", params={"namespace": "e2e:mem"}).json().get("items") or []
        check(any(item.get("key") == "k1" for item in mem_items), "BFF memory browser API returns stored item")
        client.delete(f"{SERVER_BASE}/api/v1/memory/items", params={"namespace": "e2e:mem", "key": "k1"})

        # ---------------- 3C mcp/skills registry
        print("4) MCP/技能注册表 CRUD（3C）")
        mcp_id = "e2e_mcp"
        client.delete(f"{SERVER_BASE}/api/v1/mcp-servers/{mcp_id}")
        r = client.post(f"{SERVER_BASE}/api/v1/mcp-servers", json={"id": mcp_id, "transport": "http", "url": "https://mcp.example.com/mcp"})
        check(r.status_code == 201, "create mcp server")
        cleanup["mcp"].append(mcp_id)
        sk_id = "e2e_skill"
        client.delete(f"{SERVER_BASE}/api/v1/skills/{sk_id}")
        r = client.post(f"{SERVER_BASE}/api/v1/skills", json={"id": sk_id, "mode": "llm", "prompt": "总结 {{input}}"})
        check(r.status_code == 201, "create skill")
        cleanup["skills"].append(sk_id)
        check(any(x["id"] == mcp_id for x in client.get(f"{SERVER_BASE}/api/v1/mcp-servers").json()["mcp_servers"]), "list mcp servers")
        check(any(x["id"] == sk_id for x in client.get(f"{SERVER_BASE}/api/v1/skills").json()["skills"]), "list skills")

        # ---------------- 3D deep_agent
        print("5) Deep Agent 节点编译与运行（3D）")
        spec3d = _agent_spec(
            "e2e3d",
            nodes=[
                {
                    "id": "researcher",
                    "type": "deep_agent",
                    "model": "default",
                    "prompt": "p_system",
                    "planning": True,
                    "backend": "state",
                    "subagents": [{"name": "helper", "description": "辅助子 Agent", "prompt": "p_system", "tools": []}],
                    "permissions": [{"operations": ["write"], "paths": ["/secrets/**"], "mode": "deny"}],
                    "rubric": {"criteria": ["回答清晰"], "max_iterations": 2},
                },
                {"id": "finish", "type": "end"},
            ],
            edges=[{"from": "researcher", "to": "finish"}],
        )
        ag = client.post(f"{SERVER_BASE}/api/v1/agents", json={"name": "e2e3d", "spec": spec3d})
        check(ag.status_code == 201, "create 3D deep_agent")
        aid = ag.json()["agent_id"]
        cleanup["agents"].append(aid)
        v = client.post(f"{SERVER_BASE}/api/v1/agents/{aid}/spec/validate").json()
        check(v["ok"] is True, "3D spec validate ok")
        s3d = client.post(f"{SERVER_BASE}/api/v1/threads", json={"agent_id": aid, "mode": "draft"}).json()
        ev = collect_sse(client, "POST", f"/api/v1/threads/{s3d['thread_id']}/runs", {"input": {"messages": [{"role": "user", "content": "你好"}]}, "stream": True})
        check(ev[-1]["type"] == "run.completed" and ev[-1]["data"]["status"] == "success", "3D deep_agent run completed")
        msgs = client.get(f"{SERVER_BASE}/api/v1/threads/{s3d['thread_id']}/messages").json()["messages"]
        check(len(msgs) >= 2 and any(m.get("role") == "assistant" for m in msgs), "3D messages ledger has assistant reply")

        print("\n🎉 阶段 3 端到端验证全部通过")
        return 0
    finally:
        for path in (
            *[f"/api/v1/agents/{aid}" for aid in cleanup["agents"]],
            *[f"/api/v1/tools/{tid}" for tid in cleanup["tools"]],
            *[f"/api/v1/mcp-servers/{mid}" for mid in cleanup["mcp"]],
            *[f"/api/v1/skills/{sid}" for sid in cleanup["skills"]],
            *[f"/api/v1/knowledge/collections/{cid}" for cid in cleanup["kcol"]],
        ):
            _safe_delete(client, path)
        client.close()
        fake_http.shutdown()
        for p in (sv, rt):
            p.terminate()
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()


def _safe_delete(client: httpx.Client, path: str) -> None:
    try:
        client.delete(f"{SERVER_BASE}{path}")
    except Exception as exc:  # noqa: BLE001 - 清理失败仅提示
        print(f"  (cleanup failed: {path}: {type(exc).__name__})")


if __name__ == "__main__":
    raise SystemExit(main())
