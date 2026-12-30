"""同 thread 串行执行锁（double-texting 默认 enqueue）。"""

from __future__ import annotations

import asyncio


class ThreadRunLocker:
    def __init__(self) -> None:
        self._locks: dict[str, asyncio.Lock] = {}

    def lock(self, thread_id: str) -> asyncio.Lock:
        lock = self._locks.get(thread_id)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[thread_id] = lock
        return lock
