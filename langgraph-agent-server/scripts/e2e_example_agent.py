#!/usr/bin/env python3
"""示例 Agent 端到端验证（真实工具链路：mock service + 知识库检索 + 审批 + Tavily）。

覆盖：
1) 知识问答：retrieve_kb 检索 help_center → knowledge_agent 基于证据回答
2) 账户查询：intent_router → approval 人工审批 → account_agent 调用 mock get_account
3) 退款审批：approval 批准 → account_agent 调用 mock create_refund 写入退款单；拒绝不产生退款
4) 联网搜索：webfetch(tavily_search)（需 TAVILY_API_KEY，未配置时跳过）

运行：
    cd langgraph-agent-server && .venv/bin/python scripts/e2e_example_agent.py
环境变量：
    E2E_FAKE_MODELS=1 时使用 FakeChatModel（只验证图/审批/检索，不触发真实工具调用）
    E2E_RUNTIME_PORT（默认 8115）、E2E_SERVER_PORT（默认 8185）
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess  # nosec B404 - 受控解释器/本地测试进程
import tempfile
import time
from pathlib import Path

import httpx

SERVER_DIR = Path(__file__).resolve().parents[1]
ROOT = SERVER_DIR.parent
RUNTIME_DIR = ROOT / "langgraph-agent-runtime"
MOCK_DIR = ROOT / "agent-mock-service"
SPEC_PATH = ROOT / "examples" / "agent-spec.example.json"

try:
    from dotenv import load_dotenv

    for env_path in (SERVER_DIR / ".env", RUNTIME_DIR / ".env", ROOT / ".env"):
        if env_path.exists():
            load_dotenv(env_path, override=False)
except ImportError:
    pass

RUNTIME_PORT = int(os.environ.get("E2E_RUNTIME_PORT", "8115"))
SERVER_PORT = int(os.environ.get("E2E_SERVER_PORT", "8185"))
MOCK_PORT = int(os.environ.get("E2E_MOCK_PORT", "8310"))
RUNTIME_BASE = f"http://127.0.0.1:{RUNTIME_PORT}"
SERVER_BASE = f"http://127.0.0.1:{SERVER_PORT}"
MOCK_BASE = f"http://127.0.0.1:{MOCK_PORT}"
TOKEN = os.environ.get("INTERNAL_TOKEN") or ("dev-internal" + "-token-change-me")


def check(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)
    print(f"  ✅ {msg}")


def wait_health(client: httpx.Client, url: str, timeout: float = 60.0) -> dict:
    deadline = time.time() + timeout
    last = ""
    while time.time() < deadline:
        try:
            r = client.get(url)
            if r.status_code == 200:
                return r.json()
        except Exception as exc:  # noqa: BLE001
            last = f"{type(exc).__name__}: {exc}"
        time.sleep(0.4)
    raise RuntimeError(f"not healthy: {url} ({last})")


def collect_sse(client: httpx.Client, method: str, path: str, body: dict | None = None) -> list[dict]:
    events: list[dict] = []
    with client.stream(method, f"{SERVER_BASE}{path}", json=body) as resp:
        if resp.status_code not in (200, 201):
            raise AssertionError(f"{method} {path} -> {resp.status_code} {resp.read().decode()[:800]}")
        for line in resp.iter_lines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))
    return events


def _assistant_text(state: dict) -> str:
    messages = state.get("messages") or []
    return "\n".join(str(m.get("content") or "") for m in messages if isinstance(m, dict) and m.get("role") == "assistant")


def _tool_messages(state: dict) -> str:
    messages = state.get("messages") or []
    return "\n".join(str(m.get("content") or "") for m in messages if isinstance(m, dict) and m.get("role") == "tool")


def _ensure_refund_tool_config(spec: dict) -> None:
    for tool in spec.get("tools") or []:
        if tool.get("id") == "create_refund":
            tool.setdefault("config", {})["url"] = f"{MOCK_BASE}/refunds"
        if tool.get("id") == "get_account":
            tool.setdefault("config", {})["url"] = f"{MOCK_BASE}/accounts/{{customer_id}}"


def main() -> int:
    fake_models = os.environ.get("E2E_FAKE_MODELS", "") in {"1", "true", "TRUE"}
    env = os.environ.copy()
    env["LANGFUSE_PUBLIC_KEY"] = ""  # nosec B105 - 离线 e2e 禁用 Langfuse
    env["LANGFUSE_SECRET_KEY"] = ""  # nosec B105 - 离线 e2e 禁用 Langfuse
    env["INTERNAL_TOKEN"] = TOKEN
    env["FAKE_MODELS"] = "true" if fake_models else "false"
    runtime_env = {**env, "RUNTIME_PORT": str(RUNTIME_PORT), "RUNTIME_HOST": "127.0.0.1"}
    server_env = {**env, "SERVER_PORT": str(SERVER_PORT), "SERVER_HOST": "127.0.0.1", "RUNTIME_BASE_URL": RUNTIME_BASE}

    tmp_dir = Path(tempfile.mkdtemp(prefix="agent-mock-e2e-"))
    shutil.copy2(MOCK_DIR / "data" / "accounts.json", tmp_dir / "accounts.json")
    (tmp_dir / "refunds.json").write_text("[]", encoding="utf-8")
    mock_env = {**env, "MOCK_HOST": "127.0.0.1", "MOCK_PORT": str(MOCK_PORT), "MOCK_DATA_DIR": str(tmp_dir)}
    mock_env.pop("MOCK_AUTH_TOKEN", None)

    # 幂等导入 help_center 知识库
    seed = subprocess.run(  # nosec B603 - 受控脚本路径
        [str(SERVER_DIR / ".venv/bin/python"), str(SERVER_DIR / "scripts/seed_demo_resources.py")],
        cwd=str(SERVER_DIR),
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )
    if seed.returncode != 0:
        print(seed.stdout, seed.stderr)
        raise RuntimeError("seed demo knowledge failed")

    procs: list[subprocess.Popen[bytes]] = []
    client = httpx.Client(timeout=180.0, trust_env=False)
    agent_id = ""
    try:
        mock = subprocess.Popen(  # nosec B603 - 受控本地解释器/路径
            [str(SERVER_DIR / ".venv/bin/python"), "-m", "app.main"],
            cwd=str(MOCK_DIR),
            env=mock_env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        procs.append(mock)
        rt = subprocess.Popen(  # nosec B603
            [str(RUNTIME_DIR / ".venv/bin/python"), "-m", "app.main"],
            cwd=str(RUNTIME_DIR),
            env=runtime_env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        procs.append(rt)
        sv = subprocess.Popen(  # nosec B603
            [str(SERVER_DIR / ".venv/bin/python"), "-m", "app.main"],
            cwd=str(SERVER_DIR),
            env=server_env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        procs.append(sv)

        print("1) 服务健康检查")
        h_mock = wait_health(client, f"{MOCK_BASE}/health")
        h_rt = wait_health(client, f"{RUNTIME_BASE}/health")
        h_sv = wait_health(client, f"{SERVER_BASE}/health")
        check(h_mock["status"] == "ok" and h_rt["status"] == "ok" and h_sv["status"] == "ok", f"mock/runtime/server 健康 (fake_models={fake_models})")

        print("2) 导入并校验/发布示例 Agent")
        spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
        _ensure_refund_tool_config(spec)
        r = client.post(f"{SERVER_BASE}/api/v1/agents", json={"name": spec["agent"]["name"], "description": spec["agent"]["description"], "spec": spec})
        check(r.status_code == 201, f"create agent -> {r.status_code} {r.text[:200]}")
        agent_id = r.json()["agent_id"]
        v = client.post(f"{SERVER_BASE}/api/v1/agents/{agent_id}/spec/validate")
        check(v.status_code == 200 and v.json()["ok"] is True, f"spec validate ok findings={len(v.json().get('findings', []))}")
        pub = client.post(f"{SERVER_BASE}/api/v1/agents/{agent_id}/publish", json={})
        check(pub.status_code == 200, f"publish -> {pub.status_code}")

        # ---- 知识问答
        print("3) 知识问答：retrieve_kb → knowledge_agent（help_center 检索证据）")
        s1 = client.post(f"{SERVER_BASE}/api/v1/threads", json={"agent_id": agent_id, "mode": "published"}).json()
        ev1 = collect_sse(client, "POST", f"/api/v1/threads/{s1['thread_id']}/runs", {"input": {"messages": [{"role": "user", "content": "我想提前结清，怎么办理？"}]}, "stream": True})
        check(ev1[-1]["type"] == "run.completed" and ev1[-1]["data"]["status"] == "success", "知识问答 run.completed")
        st1 = client.get(f"{SERVER_BASE}/api/v1/threads/{s1['thread_id']}/state").json()["values"]
        docs = st1.get("retrieved_docs") or []
        check(bool(docs) and any("提前结清" in str(d.get("content") or "") for d in docs), f"retrieve_kb 返回知识库证据（{len(docs)} 条）")
        ans1 = _assistant_text(st1)
        check(bool(ans1.strip()), f"assistant 有回答（{len(ans1)} chars）")
        if not fake_models:
            check("提前结清" in ans1 or "APP" in ans1, "回答引用了知识库内容")

        # ---- 账户查询 + 人工审批
        print("4) 账户查询：approval 审批 → account_agent 调用 mock get_account")
        s2 = client.post(f"{SERVER_BASE}/api/v1/threads", json={"agent_id": agent_id, "mode": "published"}).json()
        ev2 = collect_sse(client, "POST", f"/api/v1/threads/{s2['thread_id']}/runs", {"input": {"messages": [{"role": "user", "content": "查询我的账户余额和订单信息"}]}, "stream": True})
        intr = [e for e in ev2 if e["type"] == "interrupt.requested"]
        check(len(intr) == 1, "账户请求进入人工审批 interrupt")
        check(intr[0]["data"]["response_schema"]["properties"]["approved"]["type"] == "boolean", "interrupt response_schema 含 approved")
        run_id = intr[0]["run_id"]
        ev2r = collect_sse(client, "POST", f"/api/v1/runs/{run_id}/resume", {"resume": {"approved": True, "note": "e2e approve"}, "stream": True})
        check(ev2r[-1]["type"] == "run.completed" and ev2r[-1]["data"]["status"] == "success", "审批通过后 account_agent run.completed")
        st2 = client.get(f"{SERVER_BASE}/api/v1/threads/{s2['thread_id']}/state").json()["values"]
        ans2 = _assistant_text(st2)
        tools2 = _tool_messages(st2)
        if fake_models:
            check(bool(ans2.strip()), "fake 模式 assistant 有回答")
        else:
            check("cus_001" in tools2 or "ord_001" in tools2 or "1280" in tools2, "get_account 实际调用 mock 并返回账户/订单数据")
            check(bool(ans2.strip()), f"account_agent 有回答（{len(ans2)} chars）")

        # ---- 退款审批（批准）
        print("5) 退款审批：批准 → create_refund 写入 mock；拒绝 → 不产生退款")
        s3 = client.post(f"{SERVER_BASE}/api/v1/threads", json={"agent_id": agent_id, "mode": "published"}).json()
        ev3 = collect_sse(client, "POST", f"/api/v1/threads/{s3['thread_id']}/runs", {"input": {"messages": [{"role": "user", "content": "请为订单 ord_001 申请退款 50 元，原因是用不上了"}]}, "stream": True})
        intr3 = [e for e in ev3 if e["type"] == "interrupt.requested"]
        check(len(intr3) == 1, "退款请求先进入人工审批 interrupt")
        ev3r = collect_sse(client, "POST", f"/api/v1/runs/{intr3[0]['run_id']}/resume", {"resume": {"approved": True, "note": "同意退款"}, "stream": True})
        check(ev3r[-1]["type"] == "run.completed" and ev3r[-1]["data"]["status"] == "success", "批准后 run.completed")
        if fake_models:
            refunds_after_approve = client.get(f"{MOCK_BASE}/refunds", params={"order_id": "ord_001"}).json()["count"]
            check(refunds_after_approve == 0, "fake 模式不执行真实退款工具（符合预期）")
        else:
            st3 = client.get(f"{SERVER_BASE}/api/v1/threads/{s3['thread_id']}/state").json()["values"]
            for _ in range(10):
                refunds = client.get(f"{MOCK_BASE}/refunds", params={"order_id": "ord_001"}).json()["refunds"]
                if refunds:
                    break
                time.sleep(0.5)
            refunds = client.get(f"{MOCK_BASE}/refunds", params={"order_id": "ord_001"}).json()["refunds"]
            check(len(refunds) == 1 and refunds[0]["amount"] == 50.0, f"mock 收到退款单 refunds={refunds}")
            check("create_refund" in json.dumps(st3.get("messages") or [], ensure_ascii=False), "state messages 含 create_refund 工具调用/结果")

        # ---- 退款拒绝
        s4 = client.post(f"{SERVER_BASE}/api/v1/threads", json={"agent_id": agent_id, "mode": "published"}).json()
        ev4 = collect_sse(client, "POST", f"/api/v1/threads/{s4['thread_id']}/runs", {"input": {"messages": [{"role": "user", "content": "请为订单 ord_002 申请退款 20 元"}]}, "stream": True})
        intr4 = [e for e in ev4 if e["type"] == "interrupt.requested"]
        check(len(intr4) == 1, "第二个退款请求进入审批 interrupt")
        before_refunds = client.get(f"{MOCK_BASE}/refunds").json()["count"]
        ev4r = collect_sse(client, "POST", f"/api/v1/runs/{intr4[0]['run_id']}/resume", {"resume": {"approved": False, "note": "拒绝"}, "stream": True})
        check(ev4r[-1]["type"] == "run.completed" and ev4r[-1]["data"]["status"] == "success", "拒绝后 run.completed（reply 兜底）")
        after_refunds = client.get(f"{MOCK_BASE}/refunds").json()["count"]
        check(after_refunds == before_refunds, "拒绝审批不产生退款单")

        # ---- 联网搜索
        print("6) 联网搜索 tavily_search")
        if os.environ.get("TAVILY_API_KEY", "").strip():
            s5 = client.post(f"{SERVER_BASE}/api/v1/threads", json={"agent_id": agent_id, "mode": "published"}).json()
            ev5 = collect_sse(client, "POST", f"/api/v1/threads/{s5['thread_id']}/runs", {"input": {"messages": [{"role": "user", "content": "用联网搜索帮我看一下 LangGraph 是什么？"}]}, "stream": True})
            check(ev5[-1]["type"] == "run.completed" and ev5[-1]["data"]["status"] == "success", "Tavily 搜索 run.completed")
            st5 = client.get(f"{SERVER_BASE}/api/v1/threads/{s5['thread_id']}/state").json()["values"]
            tools5 = _tool_messages(st5)
            check("api.tavily.com" not in tools5 and ("results" in tools5 or "url" in tools5), "Tavily 返回结构化搜索结果")
        else:
            print("  ⚠️ TAVILY_API_KEY 未配置，跳过真实联网搜索（单测已覆盖内置实现）")

        print("\n🎉 示例 Agent 端到端验证全部通过")
        return 0
    finally:
        if agent_id:
            try:
                client.delete(f"{SERVER_BASE}/api/v1/agents/{agent_id}")
            except Exception as exc:  # noqa: BLE001
                print(f"  (cleanup agent failed: {type(exc).__name__})")
        client.close()
        for p in reversed(procs):
            p.terminate()
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
