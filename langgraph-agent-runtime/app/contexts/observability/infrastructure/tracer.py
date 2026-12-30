"""Tracer 适配器：RecordingTracer（测试/内存）与 LangfuseTracer（Langfuse CallbackHandler）。"""

from __future__ import annotations

import os
from typing import Any

from app.contexts.observability.application.contracts import TraceSummary
from app.shared.logging import log_info, log_warning


class RecordingTracer:
    """内存记录器：记录 TraceSummary（测试 / 本地无 key 时使用），trace_id=run_id。"""

    def __init__(self) -> None:
        self.summaries: list[TraceSummary] = []

    def run_config(
        self,
        *,
        run_id: str,
        thread_id: str,
        agent_id: str,
        agent_version: str,
        mode: str,
        channel: str = "",
        tenant_id: str = "",
        user_id: str = "",
    ) -> dict[str, Any]:
        return {}

    def record_summary(self, summary: TraceSummary) -> None:
        if not summary.trace_id:
            summary.trace_id = summary.run_id
        self.summaries.append(summary)
        log_info(
            "observability",
            "run trace summary",
            trace_id=summary.trace_id,
            agent=summary.agent_id,
            version=summary.agent_version,
            thread=summary.thread_id,
            nodes=len(summary.node_path),
            tokens=summary.token_usage.get("total_tokens", 0),
            latency_ms=round(summary.latency_ms, 1),
            interrupted=summary.interrupts,
        )


class LangfuseTracer:
    """Langfuse CallbackHandler 适配器（无需 LangSmith 账号）。

    - callbacks：langfuse.langchain.CallbackHandler，放入 LangGraph 运行 config.callbacks
    - metadata/tags：langfuse_session_id / langfuse_user_id / langfuse_trace_name / langfuse_tags
    - record_summary：记录根 span 终态摘要到结构化日志（Langfuse trace 本体由 callback 上报）
    """

    def __init__(self, *, public_key: str, secret_key: str, base_url: str) -> None:
        self._enabled = bool(public_key and secret_key)
        self._public_key = public_key
        self._secret_key = secret_key
        self._base_url = base_url
        self._handler: Any = None
        if self._enabled:
            try:
                os.environ.setdefault("LANGFUSE_PUBLIC_KEY", public_key)
                os.environ.setdefault("LANGFUSE_SECRET_KEY", secret_key)
                os.environ.setdefault("LANGFUSE_HOST", base_url)
                os.environ.setdefault("LANGFUSE_BASE_URL", base_url)
                from langfuse.langchain import CallbackHandler

                self._handler = CallbackHandler()
                log_info("observability", "langfuse tracer enabled", host=base_url)
            except Exception as exc:  # noqa: BLE001 - 观测失败降级
                log_warning("observability", "langfuse tracer init failed; disabled", error=type(exc).__name__)
                self._enabled = False
                self._handler = None

    @property
    def enabled(self) -> bool:
        return self._enabled and self._handler is not None

    def run_config(
        self,
        *,
        run_id: str,
        thread_id: str,
        agent_id: str,
        agent_version: str,
        mode: str,
        channel: str = "",
        tenant_id: str = "",
        user_id: str = "",
    ) -> dict[str, Any]:
        if not self.enabled:
            return {}
        tags = [
            f"agent:{agent_id}",
            f"version:{agent_version}",
            f"mode:{mode}",
            f"channel:{channel or 'internal'}",
            "source:runtime",
        ]
        metadata: dict[str, Any] = {
            "langfuse_session_id": thread_id,
            "langfuse_user_id": user_id or tenant_id or "anonymous",
            "langfuse_trace_name": f"run:{agent_id}:{run_id}",
            "langfuse_tags": tags,
            "run_id": run_id,
            "thread_id": thread_id,
            "agent_id": agent_id,
            "agent_version": agent_version,
            "mode": mode,
            "tenant_id": tenant_id,
            "channel": channel,
        }
        return {"callbacks": [self._handler], "tags": tags, "metadata": metadata}

    def record_summary(self, summary: TraceSummary) -> None:
        log_info(
            "observability",
            "run trace summary",
            trace_id=summary.trace_id or summary.run_id,
            agent=summary.agent_id,
            version=summary.agent_version,
            thread=summary.thread_id,
            nodes=len(summary.node_path),
            tokens=summary.token_usage.get("total_tokens", 0),
            latency_ms=round(summary.latency_ms, 1),
            interrupted=summary.interrupts,
        )

    def flush(self) -> None:
        if not self.enabled:
            return
        try:
            from langfuse import get_client

            get_client().flush()
        except Exception as exc:  # noqa: BLE001 - flush 失败不影响主链路
            log_warning("observability", "langfuse flush failed", error=type(exc).__name__)
