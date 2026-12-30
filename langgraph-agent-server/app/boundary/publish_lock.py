"""发布锁（Redis SET NX PX；Redis 不可用时退化进程内 asyncio.Lock）。"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from app.shared.errors import DomainError
from app.shared.logging import log_warning


class PublishLockedError(DomainError):
    code = "PUBLISH_LOCKED"
    http_status = 409


class PublishLock:
    def __init__(self, redis_url: str, *, ttl_seconds: int = 30, key_prefix: str = "langgraph-agent:server") -> None:
        self._redis_url = redis_url
        self._ttl = ttl_seconds
        self._key_prefix = key_prefix.rstrip(":")

    def key_for(self, agent_id: str) -> str:
        """Redis key（应用名前缀 + 业务段 + id，避免跨应用冲突）。"""
        return f"{self._key_prefix}:publish-lock:{agent_id}"
        self._local: dict[str, asyncio.Lock] = {}

    def _local_lock(self, agent_id: str) -> asyncio.Lock:
        lock = self._local.get(agent_id)
        if lock is None:
            lock = asyncio.Lock()
            self._local[agent_id] = lock
        return lock

    @asynccontextmanager
    async def acquire(self, agent_id: str) -> AsyncIterator[None]:
        if not self._redis_url:
            # 未配置 Redis：单副本使用进程内锁
            lock = self._local_lock(agent_id)
            if lock.locked():
                raise PublishLockedError("该 Agent 正在发布中，请稍后重试")
            async with lock:
                yield
            return
        key = self.key_for(agent_id)
        token = uuid.uuid4().hex
        redis_client: Any = None
        acquired = False
        try:
            from redis.asyncio import Redis
            from redis.exceptions import RedisError

            redis_client = Redis.from_url(self._redis_url, socket_connect_timeout=1, socket_timeout=2, decode_responses=True)
            acquired = bool(await redis_client.set(key, token, nx=True, px=self._ttl * 1000))
            if not acquired:
                raise PublishLockedError("该 Agent 正在发布中，请稍后重试")
            try:
                yield
            finally:
                try:
                    current = await redis_client.get(key)
                    if current == token:
                        await redis_client.delete(key)
                except RedisError:
                    pass
        except ImportError:
            acquired = False
        except Exception as exc:  # noqa: BLE001 - Redis 不可用时退化本机锁
            from redis.exceptions import RedisError

            if not isinstance(exc, RedisError):
                raise
            log_warning("publish-lock", "redis unavailable; fallback to in-process lock", agent=agent_id)
            lock = self._local_lock(agent_id)
            if lock.locked():
                raise PublishLockedError("该 Agent 正在发布中，请稍后重试") from None
            async with lock:
                yield
        finally:
            if redis_client is not None:
                try:
                    await redis_client.aclose()
                except Exception:  # noqa: BLE001
                    pass
