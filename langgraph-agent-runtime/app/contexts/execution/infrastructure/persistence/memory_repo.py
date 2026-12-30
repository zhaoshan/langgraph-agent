"""阶段 1 MVP：thread/run 元数据的内存仓储（checkpointer/store 已用 Postgres）。

多 pod / 重启恢复：阶段 6 替换为 Postgres 仓储（见 plan/04 阶段 6）。
"""

from __future__ import annotations

from app.contexts.execution.domain.entities import Run, Thread


class InMemoryRuntimeRepository:
    def __init__(self) -> None:
        self._threads: dict[str, Thread] = {}
        self._runs: dict[str, Run] = {}

    async def save_thread(self, thread: Thread) -> None:
        self._threads[thread.thread_id] = thread

    async def get_thread(self, thread_id: str) -> Thread | None:
        return self._threads.get(thread_id)

    async def list_threads(self) -> list[Thread]:
        return sorted(self._threads.values(), key=lambda t: t.created_at, reverse=True)

    async def save_run(self, run: Run) -> None:
        self._runs[run.run_id] = run

    async def get_run(self, run_id: str) -> Run | None:
        return self._runs.get(run_id)

    async def list_runs(self, thread_id: str | None = None) -> list[Run]:
        runs = list(self._runs.values())
        if thread_id:
            runs = [r for r in runs if r.thread_id == thread_id]
        return sorted(runs, key=lambda r: r.created_at, reverse=True)
