"""Tools infrastructure：runtime 内置工具实现。"""

from __future__ import annotations

import inspect
import json
import re
from datetime import datetime
from types import SimpleNamespace
from typing import Any
from zoneinfo import ZoneInfo

from app.contexts.tools.application.ports import SecretResolverPort
from app.contexts.tools.domain.embedding import tokenize
from app.contexts.tools.domain.models import RetryPolicy, ToolResult
from app.contexts.tools.infrastructure.http_tool import HttpToolBackend


class BuiltinToolBackend:
    def __init__(
        self,
        *,
        http_backend: HttpToolBackend,
        secret_resolver: SecretResolverPort | None = None,
        store: Any = None,
        retriever_port: Any = None,
        mcp_backend: Any = None,
        database_url: str = "",
        model_factory: Any = None,
        skill_loader: Any = None,
        model_config_loader: Any = None,
    ) -> None:
        self._http = http_backend
        self._secrets = secret_resolver
        self._store = store
        self._retriever_port = retriever_port
        self._mcp_backend = mcp_backend
        self._database_url = database_url
        self._model_factory = model_factory
        self._skill_loader = skill_loader
        self._model_config_loader = model_config_loader

    @staticmethod
    def _namespace(raw: Any) -> tuple[str, ...]:
        if isinstance(raw, list):
            return tuple(str(p) for p in raw if str(p))
        if isinstance(raw, str):
            return tuple(p for p in re.split(r"[:/|]", raw) if p)
        return ()

    async def execute(self, tool: Any, args: dict[str, Any]) -> ToolResult:
        config = getattr(tool, "config", None) or {}
        if not isinstance(config, dict):
            config = {}
        builtin = str(config.get("builtin") or "").strip()
        if builtin == "echo":
            return ToolResult(ok=True, data={"echo": args})
        if builtin == "current_time":
            tz_name = str(args.get("timezone") or "UTC").strip() or "UTC"
            try:
                now = datetime.now(ZoneInfo(tz_name))
            except Exception:  # noqa: BLE001 - 非法时区返回参数错误
                return ToolResult(ok=False, error=f"无效时区: {tz_name}", error_code="TOOL_ARGUMENT_INVALID", attempts=1)
            return ToolResult(ok=True, data={"iso": now.isoformat(), "timezone": tz_name})
        if builtin == "handoff":
            return ToolResult(
                ok=True,
                data={"handoff": {"queue": str(args.get("queue") or "default"), "reason": str(args.get("reason") or "")}},
            )
        if builtin == "tavily_search":
            return await self._tavily_search(tool, args)
        if builtin == "retriever_search":
            return await self._retriever_search(tool, args)
        if builtin == "mcp_call":
            return await self._mcp_call(tool, args)
        if builtin == "skill_call":
            return await self._skill_call(tool, args)
        if builtin == "webfetch":
            url = args.get("url")
            if not isinstance(url, str) or not url:
                return ToolResult(ok=False, error="webfetch 缺少 url 参数", error_code="TOOL_ARGUMENT_INVALID")
            return await self._http.request(
                config={"url": url, "method": "GET", "max_response_chars": 8000},
                args={},
                timeout=float(getattr(tool, "timeout_seconds", None) or 15.0),
                policy=RetryPolicy.from_tool(tool),
                tool_id=str(getattr(tool, "id", "") or ""),
            )
        if builtin in {"store_memory", "memory_search"}:
            return await self._memory_tool(builtin, args)
        return ToolResult(
            ok=False,
            error=f"内置工具未实现（阶段 3B/3C 接入）: {builtin or getattr(tool, 'id', '')}",
            error_code="TOOL_NOT_IMPLEMENTED",
        )




    async def _mcp_call(self, tool: Any, args: dict[str, Any]) -> ToolResult:
        config = getattr(tool, "config", None) or {}
        if not isinstance(config, dict):
            config = {}
        url = str(config.get("url") or args.get("url") or "").strip()
        tool_name = str(config.get("tool_name") or args.get("tool_name") or "").strip()
        auth_ref = str(config.get("auth_ref") or args.get("auth_ref") or "").strip()
        if not url:
            return ToolResult(ok=False, error="mcp_call 缺少 MCP 服务地址（config.url）", error_code="TOOL_CONFIG_INVALID", attempts=1)
        if not tool_name:
            return ToolResult(ok=False, error="mcp_call 缺少 MCP 工具名（config.tool_name）", error_code="TOOL_CONFIG_INVALID", attempts=1)
        if self._mcp_backend is None:
            return ToolResult(ok=False, error="MCP 执行器未装配", error_code="TOOL_NOT_IMPLEMENTED", attempts=1)
        if isinstance(args.get("arguments"), dict):
            arguments = dict(args["arguments"])
        else:
            arguments = {k: v for k, v in args.items() if k not in {"url", "tool_name", "auth_ref", "arguments"}}
        synthetic = SimpleNamespace(
            id=str(getattr(tool, "id", "") or tool_name),
            config={"url": url, "tool_name": tool_name, "auth_ref": auth_ref},
            timeout_seconds=getattr(tool, "timeout_seconds", None),
        )
        return await self._mcp_backend.execute(synthetic, arguments)

    async def _default_load_skill(self, skill_id: str) -> dict[str, Any] | None:
        if not self._database_url:
            return None
        try:
            import psycopg
            from psycopg.rows import dict_row

            async with await psycopg.AsyncConnection.connect(self._database_url, autocommit=True) as conn:
                async with conn.cursor(row_factory=dict_row) as cur:
                    await cur.execute(
                        "SELECT skill_id, name, description, mode, prompt, script, enabled FROM public.skills WHERE skill_id = %s",
                        (skill_id,),
                    )
                    row = await cur.fetchone()
                    return dict(row) if row else None
        except Exception:  # noqa: BLE001 - 技能表不可用时返回未找到（由上层结构化报错）
            return None

    async def _default_load_chat_model_config(self) -> dict[str, Any] | None:
        if not self._database_url:
            return None
        try:
            import psycopg
            from psycopg.rows import dict_row

            async with await psycopg.AsyncConnection.connect(self._database_url, autocommit=True) as conn:
                async with conn.cursor(row_factory=dict_row) as cur:
                    await cur.execute(
                        """
                        SELECT provider, model_name AS name, base_url, secret_ref, default_temperature, default_max_tokens
                          FROM public.platform_models
                         WHERE kind = 'chat' AND enabled = TRUE
                         ORDER BY updated_at DESC, model_id
                         LIMIT 1
                        """
                    )
                    row = await cur.fetchone()
                    return dict(row) if row else None
        except Exception:  # noqa: BLE001 - 模型目录不可用时由上层结构化报错
            return None

    async def _skill_call(self, tool: Any, args: dict[str, Any]) -> ToolResult:
        config = getattr(tool, "config", None) or {}
        if not isinstance(config, dict):
            config = {}
        skill_id = str(config.get("skill_id") or args.get("skill_id") or "").strip()
        if not skill_id:
            return ToolResult(ok=False, error="skill_call 缺少 skill_id（config.skill_id）", error_code="TOOL_CONFIG_INVALID", attempts=1)
        raw_input = args.get("input") if args.get("input") is not None else args.get("query", "")
        input_text = raw_input if isinstance(raw_input, str) else json.dumps(raw_input, ensure_ascii=False, default=str)
        loader = self._skill_loader or self._default_load_skill
        try:
            loaded = loader(skill_id)
            skill = await loaded if inspect.isawaitable(loaded) else loaded
        except Exception as exc:  # noqa: BLE001 - 技能读取失败结构化返回
            return ToolResult(ok=False, error=f"技能读取失败: {type(exc).__name__}", error_code="TOOL_EXECUTION_ERROR", attempts=1)
        if not isinstance(skill, dict):
            return ToolResult(ok=False, error=f"技能不存在: {skill_id}", error_code="TOOL_SKILL_NOT_FOUND", attempts=1)
        if skill.get("enabled") is False:
            return ToolResult(ok=False, error=f"技能已停用: {skill_id}", error_code="TOOL_SKILL_DISABLED", attempts=1)
        mode = str(skill.get("mode") or "llm").lower()
        if mode != "llm":
            return ToolResult(
                ok=False,
                error=f"技能模式 {mode} 的执行（脚本沙箱）尚未接入",
                error_code="TOOL_NOT_IMPLEMENTED",
                attempts=1,
            )
        if self._model_factory is None:
            return ToolResult(ok=False, error="skill_call 缺少 LLM model_factory 装配", error_code="TOOL_NOT_IMPLEMENTED", attempts=1)
        cfg_loader = self._model_config_loader or self._default_load_chat_model_config
        try:
            loaded_cfg = cfg_loader()
            model_cfg = await loaded_cfg if inspect.isawaitable(loaded_cfg) else loaded_cfg
        except Exception as exc:  # noqa: BLE001
            return ToolResult(ok=False, error=f"模型目录读取失败: {type(exc).__name__}", error_code="TOOL_EXECUTION_ERROR", attempts=1)
        if not isinstance(model_cfg, dict) or not model_cfg.get("name"):
            return ToolResult(ok=False, error="未配置可用聊天模型（platform_models）", error_code="TOOL_CONFIG_INVALID", attempts=1)
        prompt_template = str(skill.get("prompt") or skill.get("prompt_template") or "")
        prompt = prompt_template.replace("{{input}}", input_text) if "{{input}}" in prompt_template else f"{prompt_template}\n\n输入：{input_text}"
        try:
            cfg = SimpleNamespace(
                provider=str(model_cfg.get("provider") or "openai"),
                name=str(model_cfg.get("name") or ""),
                temperature=float(model_cfg.get("default_temperature", model_cfg.get("temperature", 0.2)) or 0.2),
                max_tokens=int(model_cfg.get("default_max_tokens", model_cfg.get("max_tokens", 2048)) or 2048),
                base_url=str(model_cfg.get("base_url") or ""),
                secret_ref=str(model_cfg.get("secret_ref") or ""),
            )
            model = self._model_factory.create("skill_call", cfg)
            resp = await model.ainvoke(prompt)
            output = getattr(resp, "content", resp)
            return ToolResult(ok=True, data={"skill_id": skill_id, "skill_name": str(skill.get("name") or skill_id), "mode": "llm", "output": str(output)})
        except Exception as exc:  # noqa: BLE001 - LLM/技能执行失败结构化返回
            return ToolResult(ok=False, error=f"技能执行失败: {type(exc).__name__}", error_code="TOOL_EXECUTION_ERROR", attempts=1)

    async def _tavily_search(self, tool: Any, args: dict[str, Any]) -> ToolResult:
        query = str(args.get("query") or "").strip()
        if not query:
            return ToolResult(ok=False, error="tavily_search 缺少 query 参数", error_code="TOOL_ARGUMENT_INVALID", attempts=1)
        config = getattr(tool, "config", None) or {}
        if not isinstance(config, dict):
            config = {}
        try:
            max_results = max(1, min(int(args.get("max_results") or 5), 10))
        except (TypeError, ValueError):
            max_results = 5
        secret_ref = str(config.get("secret_ref") or "env:TAVILY_API_KEY").strip()
        api_key = self._secrets.resolve(secret_ref) if self._secrets is not None else None
        if not api_key:
            return ToolResult(
                ok=False,
                error="TAVILY_API_KEY 未配置（请在 runtime .env 设置 TAVILY_API_KEY，或工具 config.secret_ref 指向可用 secret）",
                error_code="TOOL_SECRET_MISSING",
                attempts=1,
            )
        res = await self._http.request(
            config={
                "url": "https://api.tavily.com/search",
                "method": "POST",
                "headers": {"Content-Type": "application/json"},
            },
            args={"api_key": api_key, "query": query, "max_results": max_results},
            timeout=float(getattr(tool, "timeout_seconds", None) or 20.0),
            policy=RetryPolicy.from_tool(tool),
            tool_id=str(getattr(tool, "id", "") or "tavily_search"),
        )
        if not res.ok:
            return res
        payload = res.data.get("body") if isinstance(res.data, dict) else None
        if not isinstance(payload, dict):
            return ToolResult(ok=False, error="Tavily 返回格式异常", error_code="TOOL_RESPONSE_INVALID", attempts=res.attempts, duration_ms=res.duration_ms)
        results: list[dict[str, Any]] = []
        for item in payload.get("results") or []:
            if not isinstance(item, dict):
                continue
            results.append(
                {
                    "title": str(item.get("title") or ""),
                    "url": str(item.get("url") or ""),
                    "content": str(item.get("content") or ""),
                    "score": item.get("score"),
                }
            )
        return ToolResult(
            ok=True,
            data={"query": query, "results": results, "total": len(results)},
            truncated=res.truncated,
            attempts=res.attempts,
            duration_ms=res.duration_ms,
        )

    async def _retriever_search(self, tool: Any, args: dict[str, Any]) -> ToolResult:
        query = str(args.get("query") or "").strip()
        if not query:
            return ToolResult(ok=False, error="retriever_search 缺少 query 参数", error_code="TOOL_ARGUMENT_INVALID", attempts=1)
        config = getattr(tool, "config", None) or {}
        if not isinstance(config, dict):
            config = {}
        rid = str(config.get("retriever") or config.get("retriever_id") or "").strip()
        resolved = config.get("_resolved_retriever")
        if self._retriever_port is None or not isinstance(resolved, dict):
            return ToolResult(
                ok=False,
                error=f"检索器未装配或未定义: {rid or '(empty)'}",
                error_code="TOOL_NOT_IMPLEMENTED",
                attempts=1,
            )
        rcfg = dict(resolved.get("config") or {})
        try:
            if args.get("top_k") is not None:
                rcfg["top_k"] = int(args["top_k"])
        except (TypeError, ValueError):
            pass
        retriever = SimpleNamespace(
            id=str(resolved.get("id") or rid),
            type=str(resolved.get("type") or "vector"),
            config=rcfg,
            top_k=int(rcfg.get("top_k") or resolved.get("top_k") or 5),
            min_score=float(rcfg.get("min_score", resolved.get("min_score", 0.0)) or 0.0),
            rerank=bool(resolved.get("rerank", False)),
        )
        hits = await self._retriever_port.search(retriever, query, fusion=None)
        return ToolResult(ok=True, data={"retriever": rid, "query": query, "results": hits, "total": len(hits)})

    async def _memory_tool(self, builtin: str, args: dict[str, Any]) -> ToolResult:
        ns = self._namespace(args.get("namespace"))
        if not ns:
            return ToolResult(ok=False, error="namespace 不能为空", error_code="TOOL_ARGUMENT_INVALID")
        if self._store is None:
            return ToolResult(ok=False, error="memory store 未装配", error_code="TOOL_NOT_IMPLEMENTED")
        if builtin == "store_memory":
            key = str(args.get("key") or "").strip()
            if not key:
                return ToolResult(ok=False, error="store_memory 缺少 key", error_code="TOOL_ARGUMENT_INVALID")
            value = args.get("value")
            payload = value if isinstance(value, dict) else {"value": value}
            try:
                await self._store.aput(ns, key, payload)
            except Exception as exc:  # noqa: BLE001 - Store 错误结构化返回
                return ToolResult(ok=False, error=f"memory store 写入失败: {type(exc).__name__}", error_code="TOOL_EXECUTION_ERROR")
            return ToolResult(ok=True, data={"namespace": list(ns), "key": key, "stored": True})

        query = str(args.get("query") or "").strip()
        try:
            limit = max(1, min(int(args.get("limit") or 5), 50))
        except (TypeError, ValueError):
            limit = 5
        try:
            try:
                items = await self._store.asearch(ns, query=query, limit=limit)
            except Exception:  # noqa: BLE001 - 未建向量索引时退化为枚举 + 本地关键词排序
                items = await self._store.asearch(ns, limit=max(limit * 4, 20))
        except Exception as exc:  # noqa: BLE001 - Store 错误结构化返回
            return ToolResult(ok=False, error=f"memory store 检索失败: {type(exc).__name__}", error_code="TOOL_EXECUTION_ERROR")
        q_tokens = set(tokenize(query))
        results: list[dict[str, Any]] = []
        for item in items:
            value = getattr(item, "value", None)
            text = json.dumps(value, ensure_ascii=False, default=str) if not isinstance(value, str) else value
            c_tokens = set(tokenize(text))
            score = len(q_tokens & c_tokens) / max(1, len(q_tokens)) if q_tokens else float(getattr(item, "score", 0.0) or 0.0)
            results.append(
                {
                    "namespace": list(getattr(item, "namespace", ns)),
                    "key": getattr(item, "key", ""),
                    "value": value,
                    "score": round(float(score), 4),
                }
            )
        results.sort(key=lambda x: float(x["score"]), reverse=True)
        return ToolResult(ok=True, data={"items": results[:limit]})
