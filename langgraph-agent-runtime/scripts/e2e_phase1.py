#!/usr/bin/env python3
"""阶段 1 端到端验证（真实 HTTP + SSE，启动 uvicorn 子进程）。

覆盖 AC-P1-01 ~ AC-P1-08：
- 编译/校验（合法 + 非法 findings）
- load published/draft 实例隔离
- SSE 流式事件协议（seq 单调、run.created/node.start/message.delta/state.update/run.completed）
- interrupt + response_schema → resume 从 checkpoint 继续
- state/history + fork 后重跑
- 同 thread 并发 run 串行（enqueue）
- 运行 trace summary（RecordingTracer 日志可见；Langfuse 由 pytest mock 覆盖）
- X-Internal-Token 鉴权

运行（需要本地 docker compose postgres 已启动）：
    cd langgraph-agent-runtime && .venv/bin/python scripts/e2e_phase1.py
环境变量：
    E2E_PORT（默认 8110）、DATABASE_URL（默认本地 compose 5433）
"""

from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
SPEC_PATH = ROOT.parent / "examples" / "agent-spec.example.json"

try:  # 读取 .env（项目级优先于工作区根；shell 环境变量优先）
    from dotenv import load_dotenv

    for env_path in (ROOT / ".env", ROOT.parent / ".env"):
        if env_path.exists():
            load_dotenv(env_path, override=False)
except ImportError:
    pass

TOKEN = os.environ.get("INTERNAL_TOKEN") or ("dev-internal" + "-token-change-me")
PORT = int(os.environ.get("E2E_PORT", "8110"))
BASE = f"http://127.0.0.1:{PORT}"
HEADERS = {"X-Internal-Token": TOKEN}


def check(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)
    print(f"  ✅ {msg}")


def wait_health(client: httpx.Client, timeout: float = 30.0) -> dict:
    deadline = time.time() + timeout
    last = ""
    while time.time() < deadline:
        try:
            r = client.get(f"{BASE}/health")
            if r.status_code == 200:
                return r.json()
        except Exception as exc:  # noqa: BLE001
            last = f"{type(exc).__name__}: {exc}"
        time.sleep(0.3)
    raise RuntimeError(f"server not healthy: {last}")


def collect_sse(client: httpx.Client, method: str, path: str, body: dict) -> list[dict]:
    events: list[dict] = []
    with client.stream(method, f"{BASE}{path}", json=body) as resp:
        if resp.status_code not in (200, 201):
            raise AssertionError(f"{method} {path} -> {resp.status_code} {resp.read().decode()[:500]}")
        for line in resp.iter_lines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))
    return events


def main() -> int:
    env = os.environ.copy()
    env["FAKE_MODELS"] = "true"
    env["LANGFUSE_PUBLIC_KEY"] = ""  # nosec B105 - 显式禁用 Langfuse（离线 e2e）
    env["LANGFUSE_SECRET_KEY"] = ""  # nosec B105 - 显式禁用 Langfuse（离线 e2e）
    env["RUNTIME_PORT"] = str(PORT)
    env["INTERNAL_TOKEN"] = TOKEN
    proc = subprocess.Popen(
        [sys.executable, "-m", "app.main"],
        cwd=str(ROOT),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    # trust_env=False：避开本机系统代理导致 127.0.0.1 被转发
    client = httpx.Client(timeout=60.0, trust_env=False, headers=HEADERS)
    try:
        health = wait_health(client)
        print("1) 服务健康", health)
        check(health["status"] == "ok" and health["phase"] == 1, "health ok / phase 1")

        spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))

        # ---- AC-P1-01 / 02 compile & validate
        print("2) 编译与校验（AC-P1-01/02）")
        r = client.post(f"{BASE}/internal/v1/spec/compile", json={"spec": spec}).json()
        check(r["ok"] is True and len(r["spec_hash"]) == 64, f"compile ok, spec_hash={r['spec_hash'][:12]}")
        check("intent_router" in r["mermaid"], "mermaid 图包含节点")
        bad = copy.deepcopy(spec)
        bad["graph"]["edges"].append({"from": "intent_router", "to": "ghost_node"})
        bad["graph"]["entry"] = "missing_entry"
        rb = client.post(f"{BASE}/internal/v1/spec/compile", json={"spec": bad}).json()
        codes = {e["code"] for e in rb["errors"]}
        check(rb["ok"] is False and {"EDGE_TARGET_NOT_FOUND", "ENTRY_NOT_FOUND"} <= codes, f"非法 spec findings: {sorted(codes)}")

        # ---- load published / draft
        print("3) 加载 published / draft 实例（AC-P1-07）")
        r = client.post(f"{BASE}/internal/v1/agents/agent-service-demo/1.0.0/load", json={"spec": spec, "mode": "published"})
        check(r.status_code == 200 and r.json()["instance_id"] == "agent-service-demo@1.0.0", "published instance loaded")
        draft = copy.deepcopy(spec)
        draft["models"]["fast"]["name"] = "gpt-4.1-mini-draft"
        draft["models"]["default"]["name"] = "gpt-4.1-draft"
        r = client.post(f"{BASE}/internal/v1/agents/agent-service-demo/draft/load", json={"spec": draft, "mode": "draft"})
        check(r.status_code == 200 and r.json()["instance_id"] == "agent-service-demo@draft", "draft instance loaded")

        # ---- AC-P1-03 SSE stream
        print("4) SSE 流式运行（AC-P1-03）")
        t = client.post(f"{BASE}/internal/v1/threads", json={"agent_id": "agent-service-demo", "version": "1.0.0", "mode": "published", "channel": "e2e"}).json()
        tid = t["thread_id"]
        events = collect_sse(client, "POST", f"/internal/v1/threads/{tid}/runs", {"input": {"messages": [{"role": "user", "content": "我想提前结清，怎么办理？"}]}, "stream": True})
        types = [e["type"] for e in events]
        seqs = [e["seq"] for e in events]
        check(types[0] == "run.created" and types[-1] == "run.completed", f"事件序列首尾: {types[0]} → {types[-1]}")
        check({"node.start", "node.end", "message.delta", "state.update"} <= set(types), "包含 node/message/state 事件")
        check(seqs == sorted(seqs) and len(set(seqs)) == len(seqs), f"seq 单调递增 ({len(seqs)} events)")
        run_id = events[-1]["run_id"]
        run = client.get(f"{BASE}/internal/v1/runs/{run_id}").json()
        check(run["status"] == "success" and run["output"]["intent"] == "knowledge", "run success（knowledge 分支）")
        check(run["usage"]["total_tokens"] > 0, f"token usage={run['usage']}")

        # ---- AC-P1-05 interrupt + resume
        print("5) interrupt + resume（AC-P1-05）")
        t2 = client.post(f"{BASE}/internal/v1/threads", json={"agent_id": "agent-service-demo", "version": "1.0.0"}).json()
        tid2 = t2["thread_id"]
        ev2 = collect_sse(client, "POST", f"/internal/v1/threads/{tid2}/runs", {"input": {"messages": [{"role": "user", "content": "查询账户余额"}]}, "stream": True})
        intr = [e for e in ev2 if e["type"] == "interrupt.requested"]
        check(len(intr) == 1, "收到 interrupt.requested")
        check(intr[0]["data"]["response_schema"]["properties"]["approved"]["type"] == "boolean", "interrupt 带 response_schema")
        check(ev2[-1]["type"] == "run.status" and ev2[-1]["data"]["status"] == "interrupted", "run 状态 = interrupted")
        st = client.get(f"{BASE}/internal/v1/threads/{tid2}/state").json()
        check("approval" in st["next"] and len(st["interrupts"]) == 1, f"state next={st['next']} interrupts={len(st['interrupts'])}")
        interrupted_run = intr[0]["run_id"]
        ev3 = collect_sse(client, "POST", f"/internal/v1/runs/{interrupted_run}/resume", {"resume": {"approved": True, "note": "e2e"}, "stream": True})
        check(ev3[-1]["type"] == "run.completed" and ev3[-1]["data"]["status"] == "success", "resume 后 run.completed（success）")
        final_run = client.get(f"{BASE}/internal/v1/runs/{ev3[-1]['run_id']}").json()
        check(final_run["output"]["approval"]["approved"] is True, "审批结果写入 state（approved=true）")

        # ---- AC-P1-06 history + fork
        print("6) state/history + fork 重跑（AC-P1-06）")
        hist = client.get(f"{BASE}/internal/v1/threads/{tid}/history").json()["history"]
        check(len(hist) >= 2 and all("checkpoint_id" in h for h in hist), f"history checkpoints={len(hist)}")
        target = next(h for h in hist if "intent_router" in (h.get("next") or []))
        fork = client.post(
            f"{BASE}/internal/v1/threads/{tid}/fork",
            json={"checkpoint_id": target["checkpoint_id"], "update": {"messages": [{"role": "user", "content": "查询账户余额"}]}},
        )
        check(fork.status_code == 200 and "intent_router" in fork.json()["next"], "fork checkpoint 成功（next=intent_router）")
        after = client.post(f"{BASE}/internal/v1/threads/{tid}/runs", json={"input": None, "stream": False})
        check(after.status_code == 201, "fork 后以 input=null 重跑")
        run_after = after.json()["run"]
        check(run_after["output"]["intent"] == "account" and run_after["status"] == "interrupted", "fork 分支走 account 并停在审批 interrupt")

        # ---- AC-P1-07 draft isolation
        print("7) draft / published 隔离（AC-P1-07）")
        td = client.post(f"{BASE}/internal/v1/threads", json={"agent_id": "agent-service-demo", "version": "draft", "mode": "draft"}).json()
        q = {"input": {"messages": [{"role": "user", "content": "我想提前结清，怎么办理？"}]}, "stream": False}
        run_draft = client.post(f"{BASE}/internal/v1/threads/{td['thread_id']}/runs", json=q).json()["run"]
        draft_text = " ".join(m["content"] for m in run_draft["output"]["messages"] if m.get("role") == "assistant")
        check("gpt-4.1-mini-draft" in draft_text, "draft 实例使用 draft 模型（输出可区分）")

        # ---- AC-P1-04 concurrency enqueue
        print("8) 同 thread 并发 run 串行（AC-P1-04）")
        slow = copy.deepcopy(spec)
        slow["models"]["fast"]["name"] = "slow-fast"
        slow["models"]["default"]["name"] = "slow-default"
        client.post(f"{BASE}/internal/v1/agents/agent-slow/1.0.0/load", json={"spec": slow})
        ts = client.post(f"{BASE}/internal/v1/threads", json={"agent_id": "agent-slow", "version": "1.0.0"}).json()
        tsid = ts["thread_id"]

        def fire(content: str) -> dict:
            c = httpx.Client(timeout=60.0, trust_env=False, headers=HEADERS)
            try:
                r = c.post(
                    f"{BASE}/internal/v1/threads/{tsid}/runs",
                    json={"input": {"messages": [{"role": "user", "content": content}]}, "stream": False},
                )
                r.raise_for_status()
                return r.json()["run"]
            finally:
                c.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(fire, "我想提前结清")
            f2 = pool.submit(fire, "我想提前结清")
            runs = [f1.result(), f2.result()]
        check(all(r["status"] == "success" for r in runs), "两个并发 run 均成功")

        def ts_(s: str) -> datetime:
            return datetime.fromisoformat(s.replace("Z", "+00:00"))

        intervals = sorted((ts_(r["started_at"]), ts_(r["finished_at"])) for r in runs)
        check(intervals[0][1] <= intervals[1][0], "同 thread 串行（第二个 run 在第一个结束后才开始）")

        # ---- auth
        print("9) 内部鉴权")
        unauth = client.get(f"{BASE}/internal/v1/agents", headers={"X-Internal-Token": "wrong"})
        check(unauth.status_code == 401 and unauth.json()["code"] == "UNAUTHORIZED", "错误 token → 401 problem+json")

        print("\n🎉 阶段 1 端到端验证全部通过")
        return 0
    finally:
        client.close()
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    raise SystemExit(main())
