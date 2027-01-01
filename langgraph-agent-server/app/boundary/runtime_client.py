"""Runtime 内部 API 客户端（httpx，trust_env=False + timeout；统一 problem+json 错误映射）。"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx

from app.shared.errors import DomainError
from app.shared.sse import parse_sse_data


class RuntimeClientError(DomainError):
    """runtime 返回 problem+json 或不可达时的映射错误。"""


class RuntimeClient:
    def __init__(self, base_url: str, *, internal_token: str, timeout: float = 60.0, load_timeout: float = 120.0) -> None:
        self._base = base_url.rstrip("/")
        self._token = internal_token
        self._client = httpx.AsyncClient(
            base_url=self._base,
            timeout=httpx.Timeout(timeout, connect=5.0),
            trust_env=False,
            headers={"X-Internal-Token": internal_token},
        )
        self._load_timeout = load_timeout

    async def close(self) -> None:
        await self._client.aclose()

    @staticmethod
    async def _raise_for_problem(resp: httpx.Response) -> None:
        if resp.status_code < 400:
            return
        body: dict[str, Any] = {}
        try:
            body = resp.json()
        except Exception:  # noqa: BLE001 - 非 JSON 错误体
            body = {"detail": resp.text[:500]}
        raise RuntimeClientError(
            str(body.get("detail") or body.get("title") or f"runtime error {resp.status_code}"),
            code=str(body.get("code") or "UPSTREAM_ERROR"),
            http_status=resp.status_code,
            details={k: v for k, v in body.items() if k in {"findings", "errors"}},
        )

    async def _request(self, method: str, path: str, *, json_body: Any = None, timeout: float | None = None) -> dict[str, Any]:
        try:
            resp = await self._client.request(method, path, json=json_body, timeout=timeout)
        except httpx.HTTPError as exc:
            raise RuntimeClientError(f"runtime 不可达: {type(exc).__name__}", code="UPSTREAM_UNAVAILABLE", http_status=502) from exc
        await self._raise_for_problem(resp)
        if not resp.content:
            return {}
        data = resp.json()
        return data if isinstance(data, dict) else {"data": data}

    # ------------------------------------------------------------ compilation
    async def compile_spec(self, spec: dict[str, Any]) -> dict[str, Any]:
        return await self._request("POST", "/internal/v1/spec/compile", json_body={"spec": spec})

    async def validate_spec(self, spec: dict[str, Any]) -> dict[str, Any]:
        return await self._request("POST", "/internal/v1/spec/validate", json_body={"spec": spec})

    # ------------------------------------------------------------ agents/instances
    async def load_agent(self, agent_id: str, version: str, spec: dict[str, Any], mode: str = "published") -> dict[str, Any]:
        return await self._request(
            "POST",
            f"/internal/v1/agents/{agent_id}/{version}/load",
            json_body={"spec": spec, "mode": mode},
            timeout=self._load_timeout,
        )

    async def unload_agent(self, agent_id: str, version: str) -> dict[str, Any]:
        return await self._request("DELETE", f"/internal/v1/agents/{agent_id}/{version}")

    # ------------------------------------------------------------ threads / runs
    async def create_thread(self, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._request("POST", "/internal/v1/threads", json_body=payload)

    async def start_run(self, thread_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        body = {**payload, "stream": False}
        return await self._request("POST", f"/internal/v1/threads/{thread_id}/runs", json_body=body)

    @asynccontextmanager
    async def stream_run(self, thread_id: str, payload: dict[str, Any]) -> AsyncIterator[AsyncIterator[dict[str, Any]]]:
        body = {**payload, "stream": True}
        try:
            async with self._client.stream("POST", f"/internal/v1/threads/{thread_id}/runs", json=body) as resp:
                if resp.status_code >= 400:
                    await resp.aread()
                    await self._raise_for_problem(resp)
                yield self._iter_sse(resp)
        except httpx.HTTPError as exc:
            raise RuntimeClientError(f"runtime 不可达: {type(exc).__name__}", code="UPSTREAM_UNAVAILABLE", http_status=502) from exc

    async def resume_run(self, run_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        body = {**payload, "stream": False}
        return await self._request("POST", f"/internal/v1/runs/{run_id}/resume", json_body=body)

    @asynccontextmanager
    async def stream_resume(self, run_id: str, payload: dict[str, Any]) -> AsyncIterator[AsyncIterator[dict[str, Any]]]:
        body = {**payload, "stream": True}
        try:
            async with self._client.stream("POST", f"/internal/v1/runs/{run_id}/resume", json=body) as resp:
                if resp.status_code >= 400:
                    await resp.aread()
                    await self._raise_for_problem(resp)
                yield self._iter_sse(resp)
        except httpx.HTTPError as exc:
            raise RuntimeClientError(f"runtime 不可达: {type(exc).__name__}", code="UPSTREAM_UNAVAILABLE", http_status=502) from exc

    async def cancel_run(self, run_id: str) -> dict[str, Any]:
        return await self._request("POST", f"/internal/v1/runs/{run_id}/cancel")

    async def store_items(self, namespace: str, query: str = "", limit: int = 20) -> dict[str, Any]:
        from urllib.parse import urlencode

        qs = urlencode({"namespace": namespace, "query": query, "limit": limit})
        return await self._request("GET", f"/internal/v1/store/items?{qs}")

    async def store_delete(self, namespace: str, key: str) -> dict[str, Any]:
        from urllib.parse import urlencode

        qs = urlencode({"namespace": namespace, "key": key})
        return await self._request("DELETE", f"/internal/v1/store/items?{qs}")

    async def get_run(self, run_id: str) -> dict[str, Any]:
        return await self._request("GET", f"/internal/v1/runs/{run_id}")

    async def get_state(self, thread_id: str) -> dict[str, Any]:
        return await self._request("GET", f"/internal/v1/threads/{thread_id}/state")

    async def get_history(self, thread_id: str, limit: int = 20) -> dict[str, Any]:
        return await self._request("GET", f"/internal/v1/threads/{thread_id}/history?limit={limit}")

    async def fork_thread(self, thread_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._request("POST", f"/internal/v1/threads/{thread_id}/fork", json_body=payload)

    @staticmethod
    async def _iter_sse(resp: httpx.Response) -> AsyncIterator[dict[str, Any]]:
        async for line in resp.aiter_lines():
            envelope = parse_sse_data(line)
            if envelope is not None:
                yield envelope
