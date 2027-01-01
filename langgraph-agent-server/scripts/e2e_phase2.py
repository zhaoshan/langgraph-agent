#!/usr/bin/env python3
"""阶段 2 端到端验证（真实 uvicorn：runtime + server，HTTP/SSE，Postgres + Redis）。

覆盖 AC-P2-01 ~ AC-P2-10（BFF 定义层/发布/版本/差异/回滚、会话代理与台账、SSE、interrupt/resume、fork、评测预留）。

运行：
    cd langgraph-agent-server && .venv/bin/python scripts/e2e_phase2.py
环境变量：
    E2E_RUNTIME_PORT（默认 8110）、E2E_SERVER_PORT（默认 8182）
"""

from __future__ import annotations

import copy
import json
import os
import subprocess
import time
from pathlib import Path

import httpx

SERVER_DIR = Path(__file__).resolve().parents[1]
ROOT = SERVER_DIR.parent
RUNTIME_DIR = ROOT / "langgraph-agent-runtime"
SPEC_PATH = ROOT / "examples" / "agent-spec.example.json"

try:  # 读取 .env（项目级优先于工作区根；shell 环境变量优先）
    from dotenv import load_dotenv

    for env_path in (SERVER_DIR / ".env", ROOT / ".env"):
        if env_path.exists():
            load_dotenv(env_path, override=False)
except ImportError:
    pass

RUNTIME_PORT = int(os.environ.get("E2E_RUNTIME_PORT", "8110"))
SERVER_PORT = int(os.environ.get("E2E_SERVER_PORT", "8182"))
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


def collect_sse(client: httpx.Client, method: str, base: str, path: str, body: dict | None = None) -> list[dict]:
    events: list[dict] = []
    with client.stream(method, f"{base}{path}", json=body) as resp:
        if resp.status_code not in (200, 201):
            raise AssertionError(f"{method} {path} -> {resp.status_code} {resp.read().decode()[:600]}")
        for line in resp.iter_lines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))
    return events


def main() -> int:
    env = os.environ.copy()
    env["FAKE_MODELS"] = "true"
    env["LANGFUSE_PUBLIC_KEY"] = ""  # nosec B105 - 显式禁用 Langfuse（离线 e2e）
    env["LANGFUSE_SECRET_KEY"] = ""  # nosec B105 - 显式禁用 Langfuse（离线 e2e）
    env["INTERNAL_TOKEN"] = TOKEN
    runtime_env = {**env, "RUNTIME_PORT": str(RUNTIME_PORT), "RUNTIME_HOST": "127.0.0.1"}
    server_env = {
        **env,
        "SERVER_PORT": str(SERVER_PORT),
        "SERVER_HOST": "127.0.0.1",
        "RUNTIME_BASE_URL": RUNTIME_BASE,
    }
    rt = subprocess.Popen([str(RUNTIME_DIR / ".venv/bin/python"), "-m", "app.main"], cwd=str(RUNTIME_DIR), env=runtime_env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    sv = subprocess.Popen([str(SERVER_DIR / ".venv/bin/python"), "-m", "app.main"], cwd=str(SERVER_DIR), env=server_env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    client = httpx.Client(timeout=90.0, trust_env=False)
    try:
        print("1) 服务健康")
        h_rt = wait_health(client, f"{RUNTIME_BASE}/health")
        h_sv = wait_health(client, f"{SERVER_BASE}/health")
        check(h_rt["status"] == "ok" and h_sv["status"] == "ok", f"runtime={h_rt.get('phase')} server={h_sv.get('phase')}")

        spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))

        # ---- AC-P2-01
        print("2) Agent 定义/草稿/并发冲突（AC-P2-01）")
        r = client.post(f"{SERVER_BASE}/api/v1/agents", json={"name": "E2E 客服 Agent", "description": "e2e", "spec": spec})
        check(r.status_code == 201, f"create agent -> {r.status_code}")
        agent = r.json()
        agent_id = agent["agent_id"]
        sr = client.get(f"{SERVER_BASE}/api/v1/agents/{agent_id}/spec").json()
        base_hash = sr["spec_hash"]
        check(len(base_hash) == 64 and sr["spec"]["agent"]["id"] == agent_id, f"draft spec_hash={base_hash[:12]}")
        draft = copy.deepcopy(sr["spec"])
        draft["agent"]["name"] = "E2E 客服 Agent（改名）"
        ok_save = client.put(f"{SERVER_BASE}/api/v1/agents/{agent_id}/spec", json={"spec": draft, "base_spec_hash": base_hash})
        check(ok_save.status_code == 200 and ok_save.json()["spec_hash"] != base_hash, "save draft ok")
        conflict = client.put(f"{SERVER_BASE}/api/v1/agents/{agent_id}/spec", json={"spec": draft, "base_spec_hash": base_hash})
        check(conflict.status_code == 409 and conflict.json()["code"] == "SPEC_HASH_MISMATCH", "stale base_spec_hash → 409")

        # ---- AC-P2-02
        print("3) 校验/静态审计/非法草稿阻断发布（AC-P2-02）")
        v = client.post(f"{SERVER_BASE}/api/v1/agents/{agent_id}/spec/validate").json()
        check(v["ok"] is True, f"validate ok（真实 runtime 编译器）findings={len(v.get('findings', []))}")
        audit = client.post(f"{SERVER_BASE}/api/v1/agents/{agent_id}/audit").json()
        check("findings" in audit, f"audit findings={len(audit['findings'])}")

        # ---- AC-P2-03
        print("4) 发布/版本/指针（AC-P2-03）")
        pub = client.post(f"{SERVER_BASE}/api/v1/agents/{agent_id}/publish", json={})
        check(pub.status_code == 200, f"publish -> {pub.status_code} {pub.text[:200]}")
        check(pub.json()["version"] == "1.0.0", "first publish version=1.0.0")
        detail = client.get(f"{SERVER_BASE}/api/v1/agents/{agent_id}").json()
        check(detail["published"]["version"] == "1.0.0", "published pointer updated")

        # 修改草稿再发布 → 1.0.1
        sr = client.get(f"{SERVER_BASE}/api/v1/agents/{agent_id}/spec").json()
        d2 = copy.deepcopy(sr["spec"])
        d2["prompts"]["p_system"]["template"] += "\n（v1.0.1 追加规则）"
        r = client.put(f"{SERVER_BASE}/api/v1/agents/{agent_id}/spec", json={"spec": d2, "base_spec_hash": sr["spec_hash"]})
        check(r.status_code == 200, "save draft v2")
        pub2 = client.post(f"{SERVER_BASE}/api/v1/agents/{agent_id}/publish", json={}).json()
        check(pub2["version"] == "1.0.1", "second publish version=1.0.1")
        versions = client.get(f"{SERVER_BASE}/api/v1/agents/{agent_id}/versions").json()
        check({v["version"] for v in versions["versions"]} == {"1.0.0", "1.0.1"}, "versions list")

        # 非法草稿发布被拒
        sr = client.get(f"{SERVER_BASE}/api/v1/agents/{agent_id}/spec").json()
        bad = copy.deepcopy(sr["spec"])
        bad["graph"]["entry"] = "not_exists"
        client.put(f"{SERVER_BASE}/api/v1/agents/{agent_id}/spec", json={"spec": bad, "base_spec_hash": sr["spec_hash"]})
        blocked = client.post(f"{SERVER_BASE}/api/v1/agents/{agent_id}/publish", json={})
        check(blocked.status_code == 422 and blocked.json()["code"] == "SPEC_COMPILE_FAILED", "compile error blocks publish (422)")
        # 恢复草稿为可编译（v1.0.1 内容）
        sr = client.get(f"{SERVER_BASE}/api/v1/agents/{agent_id}/spec").json()
        fixed = copy.deepcopy(sr["spec"])
        fixed["graph"]["entry"] = "load_memory"
        r = client.put(f"{SERVER_BASE}/api/v1/agents/{agent_id}/spec", json={"spec": fixed, "base_spec_hash": sr["spec_hash"]})
        check(r.status_code == 200, "restore valid draft")

        # ---- AC-P2-08 diff
        print("5) 差异对比（AC-P2-08）")
        sr = client.get(f"{SERVER_BASE}/api/v1/agents/{agent_id}/spec").json()
        d3 = copy.deepcopy(sr["spec"])
        d3["agent"]["name"] = "E2E 改名差异"
        d3["state"]["channels"].append({"name": "extra_channel", "type": "string"})
        r = client.put(f"{SERVER_BASE}/api/v1/agents/{agent_id}/spec", json={"spec": d3, "base_spec_hash": sr["spec_hash"]})
        check(r.status_code == 200, "save draft for diff")
        diff = client.get(f"{SERVER_BASE}/api/v1/agents/{agent_id}/diff").json()
        paths = {c["path"] for c in diff["changes"]}
        check("agent.name" in paths and "state.channels[extra_channel]" in paths, f"diff paths include agent.name & new channel（count={diff['count']}）")

        # ---- AC-P2-04 rollback
        print("6) 回滚与版本钉住（AC-P2-04）")
        rb = client.post(f"{SERVER_BASE}/api/v1/agents/{agent_id}/rollback", json={"version": "1.0.0"})
        check(rb.status_code == 200 and rb.json()["version"] == "1.0.0", "rollback -> 1.0.0")
        check(client.get(f"{SERVER_BASE}/api/v1/agents/{agent_id}").json()["published"]["version"] == "1.0.0", "pointer=1.0.0")

        # ---- AC-P2-05 draft stream
        print("7) 草稿试跑（SSE 流式）（AC-P2-05）")
        s_draft = client.post(f"{SERVER_BASE}/api/v1/threads", json={"agent_id": agent_id, "mode": "draft", "channel": "e2e"}).json()
        check(s_draft["mode"] == "draft" and s_draft["source"] == "manual", f"draft session {s_draft['thread_id']}")
        ev = collect_sse(client, "POST", SERVER_BASE, f"/api/v1/threads/{s_draft['thread_id']}/runs", {"input": {"messages": [{"role": "user", "content": "我想提前结清，怎么办理？"}]}, "stream": True})
        types = [e["type"] for e in ev]
        check(types[0] == "run.created" and types[-1] == "run.completed", "SSE run.created → run.completed")
        check({"node.start", "node.end", "message.delta", "state.update"} <= set(types), "SSE 包含 node/message/state 事件")
        seqs = [e["seq"] for e in ev]
        check(seqs == sorted(seqs) and len(set(seqs)) == len(seqs), f"seq 单调（{len(seqs)} events）")
        check(client.get(f"{SERVER_BASE}/api/v1/agents/{agent_id}").json()["published"]["version"] == "1.0.0", "draft 试跑不改变 published 指针")
        msgs = client.get(f"{SERVER_BASE}/api/v1/threads/{s_draft['thread_id']}/messages").json()["messages"]
        check(len(msgs) >= 2 and msgs[0]["role"] == "user", f"台账 messages={len(msgs)}")

        # ---- AC-P2-06 interrupt + resume（published v1.0.0）
        print("8) 审批 interrupt + resume + 台账（AC-P2-06）")
        s_pub = client.post(f"{SERVER_BASE}/api/v1/threads", json={"agent_id": agent_id, "mode": "published"}).json()
        check(s_pub["agent_version"] == "1.0.0", "published session 绑定 1.0.0")
        ev = collect_sse(client, "POST", SERVER_BASE, f"/api/v1/threads/{s_pub['thread_id']}/runs", {"input": {"messages": [{"role": "user", "content": "查询账户余额"}]}, "stream": True})
        intr = [e for e in ev if e["type"] == "interrupt.requested"]
        check(len(intr) == 1, "收到 interrupt.requested")
        check(intr[0]["data"]["response_schema"]["properties"]["approved"]["type"] == "boolean", "interrupt 含 response_schema")
        check(ev[-1]["type"] == "run.status" and ev[-1]["data"]["status"] == "interrupted", "run=interrupted")
        interrupted_run = intr[0]["run_id"]
        run = client.get(f"{SERVER_BASE}/api/v1/runs/{interrupted_run}").json()
        check(run["status"] == "interrupted" and len(run["interrupts"]) == 1, "会话 run 台账记录 interrupted")
        ev2 = collect_sse(client, "POST", SERVER_BASE, f"/api/v1/runs/{interrupted_run}/resume", {"resume": {"approved": True, "note": "e2e"}, "stream": True})
        check(ev2[-1]["type"] == "run.completed" and ev2[-1]["data"]["status"] == "success", "resume 后 run.completed")
        run2 = client.get(f"{SERVER_BASE}/api/v1/runs/{ev2[-1]['run_id']}").json()
        check(run2["output"]["approval"]["approved"] is True, "审批结果写入 state")
        msgs2 = client.get(f"{SERVER_BASE}/api/v1/threads/{s_pub['thread_id']}/messages").json()["messages"]
        check(len(msgs2) >= 2 and any(m.get("role") == "assistant" for m in msgs2), f"resume 后台账含用户/助手消息（{len(msgs2)}）")

        # ---- AC-P2-07 state/history/fork
        print("9) state/history/fork（AC-P2-07）")
        hist = client.get(f"{SERVER_BASE}/api/v1/threads/{s_draft['thread_id']}/history?limit=20").json()["history"]
        check(len(hist) >= 2, f"history checkpoints={len(hist)}")
        target = next(h for h in hist if "intent_router" in (h.get("next") or []))
        fork = client.post(f"{SERVER_BASE}/api/v1/threads/{s_draft['thread_id']}/fork", json={"checkpoint_id": target["checkpoint_id"], "update": {"messages": [{"role": "user", "content": "查询账户余额"}]}})
        check(fork.status_code == 200 and "intent_router" in fork.json()["next"], "fork ok（next=intent_router）")
        ev3 = collect_sse(client, "POST", SERVER_BASE, f"/api/v1/threads/{s_draft['thread_id']}/runs", {"input": None, "stream": True})
        check(ev3[-1]["type"] in {"run.completed", "run.status"}, "fork 后以 input=null 重跑有终态事件")
        state_after = client.get(f"{SERVER_BASE}/api/v1/threads/{s_draft['thread_id']}/state").json()
        check(state_after["values"].get("intent") == "account", f"fork 分支 intent={state_after['values'].get('intent')}")

        # ---- AC-P2-09 replay
        print("10) SSE 断线续传回放（AC-P2-09）")
        run_id = ev[-1]["run_id"]
        replay = collect_sse(client, "GET", SERVER_BASE, f"/api/v1/runs/{run_id}/stream")
        check(len(replay) == len(ev), f"replay 全量事件数一致（{len(replay)}）")
        replay_tail = collect_sse(client, "GET", SERVER_BASE, f"/api/v1/runs/{run_id}/stream?last_event_id=3")
        check(all(e["seq"] > 3 for e in replay_tail) and len(replay_tail) == len([e for e in ev if e["seq"] > 3]), "Replay 按 last_event_id 续传")

        # ---- AC-P2-10 eval reserved
        print("11) 评测预留入口/数据模型与 source 隔离（AC-P2-10）")
        ds = client.post(f"{SERVER_BASE}/api/v1/eval/datasets", json={"agent_id": agent_id, "name": "E2E 回归集", "description": "phase5 reserved"})
        check(ds.status_code == 201, "create eval dataset")
        ds_id = ds.json()["dataset_id"]
        it = client.post(f"{SERVER_BASE}/api/v1/eval/datasets/{ds_id}/items", json={"input": {"messages": [{"role": "user", "content": "你好"}]}, "expected_output": {"must_contain": ["echo"]}})
        check(it.status_code == 201, "add eval item")
        status = client.get(f"{SERVER_BASE}/api/v1/eval/status").json()
        check(status["reserved"] is True and status["phase"] == 5, f"eval status reserved（datasets={status['datasets']}）")
        exp = client.post(f"{SERVER_BASE}/api/v1/eval/experiments", json={"dataset_id": ds_id, "agent_id": agent_id})
        check(exp.status_code == 501 and exp.json()["code"] == "EVAL_NOT_IMPLEMENTED", "experiments runner 预留 501")
        s_eval = client.post(f"{SERVER_BASE}/api/v1/threads", json={"agent_id": agent_id, "source": "eval"}).json()
        check(s_eval["source"] == "eval", "source=eval 隔离记录")
        # session 版本钉住：rollback 后新建会话用 1.0.0，旧会话保持 1.0.0（此处均 1.0.0）
        check(client.get(f"{SERVER_BASE}/api/v1/threads/{s_pub['thread_id']}").json()["agent_version"] == "1.0.0", "旧会话版本保持")

        print("\n🎉 阶段 2 端到端验证全部通过")
        return 0
    finally:
        client.close()
        for p in (sv, rt):
            p.terminate()
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()


if __name__ == "__main__":
    raise SystemExit(main())
