"""阶段 0 Spike A 集成测试（需要本地 docker postgres；无连接时跳过）。

覆盖 AC-P0-02（流式 modes）、AC-P0-03（interrupt/resume）、AC-P0-04（时间旅行 fork）、
AC-P0-05（pgvector store 语义搜索）、AC-P0-07（middleware / retry）。
"""

from __future__ import annotations

import socket
from pathlib import Path

import pytest

SPIKE_PATH = Path(__file__).resolve().parents[1] / "spikes" / "spike_phase0.py"


def _pg_reachable(host: str = "127.0.0.1", port: int = 5433) -> bool:
    try:
        with socket.create_connection((host, port), timeout=1):
            return True
    except OSError:
        return False


pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not _pg_reachable(), reason="local postgres (127.0.0.1:5433) not running"),
]


@pytest.mark.asyncio
async def test_phase0_spike_end_to_end__AC_P0_02_03_04_05_07() -> None:
    import importlib.util
    import sys

    spec = importlib.util.spec_from_file_location("spike_phase0", SPIKE_PATH)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["spike_phase0"] = mod
    spec.loader.exec_module(mod)

    summary = await mod.main()
    # AC-P0-02：流式多种 mode（v2 统一 StreamPart）
    assert {"values", "updates", "messages", "custom", "tasks"}.issubset(set(summary["stream_part_types"]))
    # AC-P0-03：interrupt + response_schema + resume
    assert summary["response_schema_present"] is True
    assert summary["paused_next"] == ["approval"]
    assert summary["approved"] is True
    assert "操作已批准并完成。" in summary["final_messages"]
    # AC-P0-04：时间旅行 fork（从 load_context 前分叉，改 query 后 intent 重算）
    assert summary["fork_query"] == "查询账户余额"
    assert summary["fork_intent"] == "account"
    assert summary["fork_paused_at_interrupt"] is True
    assert summary["history_checkpoints_after_fork"] > summary["history_checkpoints"]
    # AC-P0-05：pgvector store 语义搜索（fake embedding 走 pgvector 路径）
    assert summary["store_semantic_search"][0] == "m1"
    # Send 扇出 / RetryPolicy / middleware
    assert summary["send_fanout_results"] == ["done:a", "done:b", "done:c"]
    assert summary["retry_attempts"] == 2 and summary["retry_ok"] is True
    assert summary["middleware_agent_reply"] == "middleware ok"
