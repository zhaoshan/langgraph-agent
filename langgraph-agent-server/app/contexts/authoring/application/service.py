"""Authoring 应用服务：Agent 定义/草稿/校验/审计/发布/回滚/差异/布局。"""

from __future__ import annotations

import copy
from typing import Any

from app.contexts.authoring.application.ports import (
    AuthoringRepositoryPort,
    PublishLockPort,
    RuntimeGatewayPort,
)
from app.contexts.authoring.domain.audit import audit_spec
from app.contexts.authoring.domain.diff import diff_specs
from app.contexts.authoring.domain.entities import AgentRecord, SpecRecord
from app.contexts.authoring.domain.errors import (
    AgentNotFoundError,
    AgentNotPublishedError,
    PreconditionFailedError,
    PublishBlockedError,
    SpecConflictError,
    VersionConflictError,
    VersionNotFoundError,
)
from app.contexts.authoring.domain.hashing import spec_hash
from app.shared.clock import to_iso
from app.shared.ids import new_id
from app.shared.logging import log_info, log_warning

_NEXT_VERSION_KEYS = ("version",)


def _semver_tuple(v: str) -> tuple[int, int, int]:
    parts = (v or "").split(".")
    nums = []
    for p in parts[:3]:
        try:
            nums.append(int(p))
        except ValueError:
            nums.append(0)
    while len(nums) < 3:
        nums.append(0)
    return (nums[0], nums[1], nums[2])


def _next_version(versions: list[SpecRecord]) -> str:
    if not versions:
        return "1.0.0"
    major, minor, patch = max((_semver_tuple(v.version) for v in versions), default=(1, 0, 0))
    return f"{major}.{minor}.{patch + 1}"


def _env_ref(name: str) -> str:
    return "env:" + name


def _minimal_spec(agent_id: str, name: str, description: str, tags: list[str]) -> dict[str, Any]:
    """空白创建时的默认预设：可编译的最小图 + 系统提示/开场白 + 核心状态通道。"""
    return {
        "schema_version": "1.0",
        "agent": {
            "id": agent_id,
            "name": name,
            "description": description,
            "tags": tags,
            "default_language": "zh-CN",
        },
        "models": {
            "default": {
                "provider": "deepseek",
                "name": "deepseek-flash",
                "temperature": 0.2,
                "max_tokens": 4096,
                "base_url": "https://api.deepseek.com",
                "secret_ref": _env_ref("LLM_DEEPSEEK_API_KEY"),
            },
            "fast": {
                "provider": "deepseek",
                "name": "deepseek-flash",
                "temperature": 0,
                "max_tokens": 4096,
                "base_url": "https://api.deepseek.com",
                "secret_ref": _env_ref("LLM_DEEPSEEK_API_KEY"),
            },
        },
        "prompts": {
            "p_system": {
                "name": "系统提示",
                "template": "你是 {{agent_name}} 的智能助手。请基于对话上下文准确、简洁地回答用户问题；不确定时明确说明，不要编造。用户语言：{{locale}}。",
                "variables": ["agent_name", "locale"],
            },
            "p_greeting": {
                "name": "开场白",
                "template": "您好，我是 {{agent_name}}，请问有什么可以帮您？",
                "variables": ["agent_name"],
            },
        },
        "state": {
            "channels": [
                {"name": "messages", "type": "messages", "reducer": "add_messages", "description": "对话历史"},
                {"name": "intent", "type": "string", "description": "路由结果（router/condition 写入）"},
                {"name": "_route", "type": "string", "description": "内部路由提示（router/condition 写入）"},
                {"name": "approval", "type": "object", "reducer": "merge", "default": {}, "description": "人工审批结果（human 节点写入）"},
                {"name": "handoff", "type": "object", "reducer": "merge", "default": {}, "description": "转人工信息（handoff 节点写入）"},
                {"name": "tool_results", "type": "list", "reducer": "append", "default": [], "description": "工具执行结果（tool 节点写入）"},
                {"name": "retrieved_docs", "type": "list", "reducer": "replace", "default": [], "description": "检索证据（retrieval 节点写入）"},
            ],
            "context_schema": {
                "fields": [
                    {"name": "tenant_id", "type": "string"},
                    {"name": "user_id", "type": "string"},
                    {"name": "channel", "type": "string"},
                    {"name": "locale", "type": "string", "default": "zh-CN"},
                    {"name": "request_id", "type": "string"},
                ]
            },
        },
        "graph": {
            "entry": "reply",
            "recursion_limit": 25,
            "nodes": [
                {"id": "reply", "type": "llm", "title": "默认回复", "model": "default", "prompt": "p_system"},
                {"id": "finish", "type": "end", "title": "结束"},
            ],
            "edges": [{"from": "reply", "to": "finish"}],
        },
        "tools": [],
        "runtime": {"durability": "async", "recursion_limit": 25, "run_timeout_seconds": 120, "max_concurrency": 4},
    }


def _normalize_spec(raw: dict[str, Any], agent_id: str) -> dict[str, Any]:
    spec = copy.deepcopy(raw) if isinstance(raw, dict) else {}
    spec.setdefault("schema_version", "1.0")
    raw_agent = spec.get("agent")
    agent_meta0: dict[str, Any] = raw_agent if isinstance(raw_agent, dict) else {}
    agent_meta0["id"] = agent_id
    spec["agent"] = agent_meta0
    return spec


class AuthoringService:
    def __init__(
        self,
        *,
        repo: AuthoringRepositoryPort,
        runtime: RuntimeGatewayPort,
        lock: PublishLockPort,
    ) -> None:
        self._repo = repo
        self._runtime = runtime
        self._lock = lock

    # ------------------------------------------------------------ agents
    async def create_agent(
        self,
        *,
        name: str,
        description: str = "",
        spec: dict[str, Any] | None = None,
        tags: list[str] | None = None,
        created_by: str = "",
    ) -> dict[str, Any]:
        agent_id = new_id("agt")
        tags = tags or []
        if spec is None:
            normalized = _minimal_spec(agent_id, name, description, tags)
        else:
            normalized = _normalize_spec(spec, agent_id)
            existing_agent = normalized.get("agent")
            if isinstance(existing_agent, dict):
                if name:
                    existing_agent["name"] = name
                if description:
                    existing_agent["description"] = description
                if tags:
                    existing_agent["tags"] = tags
        candidate = normalized.get("agent")
        agent_meta: dict[str, Any] = candidate if isinstance(candidate, dict) else {}
        agent_name = str(agent_meta.get("name") or name or agent_id)
        agent_desc = str(agent_meta.get("description") or description or "")
        agent_tags = list(agent_meta.get("tags") or tags)
        agent_meta["name"] = agent_name
        agent_meta["description"] = agent_desc
        agent_meta["tags"] = agent_tags
        normalized["agent"] = agent_meta
        hash_ = spec_hash(normalized)
        await self._repo.create_agent(AgentRecord(agent_id=agent_id, name=agent_name, description=agent_desc, tags=agent_tags))
        await self._repo.upsert_draft(agent_id, normalized, hash_, created_by)
        log_info("authoring", "agent created", agent=agent_id, spec_hash=hash_[:12])
        return await self.get_agent(agent_id)

    async def list_agents(self) -> list[dict[str, Any]]:
        agents = await self._repo.list_agents()
        return [a.to_dict() for a in agents]

    async def get_agent(self, agent_id: str) -> dict[str, Any]:
        agent = await self._repo.get_agent(agent_id)
        if agent is None:
            raise AgentNotFoundError(f"Agent 不存在: {agent_id}")
        out = agent.to_dict()
        pointer = await self._repo.get_pointer(agent_id)
        out["published"] = pointer
        draft = await self._repo.get_spec(agent_id, "draft")
        out["draft"] = (
            {"version": "draft", "spec_hash": draft.spec_hash, "updated_at": draft.updated_at}
            if draft
            else None
        )
        out["has_unpublished_changes"] = bool(draft and (not pointer or pointer.get("version") != draft.spec_hash))
        # 未发布更改基于 spec_hash 与已发布版本的 spec_hash 对比
        if draft and pointer:
            published = await self._repo.get_spec(agent_id, pointer["version"])
            out["has_unpublished_changes"] = bool(published and published.spec_hash != draft.spec_hash)
        elif draft and not pointer:
            out["has_unpublished_changes"] = True
        out["published_spec_hash"] = None
        if pointer:
            published = await self._repo.get_spec(agent_id, pointer["version"])
            out["published_spec_hash"] = published.spec_hash if published else None
        return out

    async def delete_agent(self, agent_id: str) -> dict[str, Any]:
        agent = await self._repo.get_agent(agent_id)
        if agent is None:
            raise AgentNotFoundError(f"Agent 不存在: {agent_id}")
        pointer = await self._repo.get_pointer(agent_id)
        deleted = await self._repo.delete_agent(agent_id)
        # 尽力卸载 runtime 实例（失败不影响删除）
        for version in {v for v in ["draft", pointer["version"] if pointer else ""] if v}:
            try:
                await self._runtime.unload_agent(agent_id, version)
            except Exception as exc:  # noqa: BLE001 - 清理失败仅告警
                log_warning("authoring", "runtime unload failed on delete", agent=agent_id, error=type(exc).__name__)
        return {"deleted": deleted, "agent_id": agent_id}

    # ------------------------------------------------------------ specs
    async def get_spec(self, agent_id: str, version: str = "draft") -> dict[str, Any]:
        agent = await self._repo.get_agent(agent_id)
        if agent is None:
            raise AgentNotFoundError(f"Agent 不存在: {agent_id}")
        record = await self._repo.get_spec(agent_id, version)
        if record is None and version == "draft":
            pointer = await self._repo.get_pointer(agent_id)
            if pointer:
                record = await self._repo.get_spec(agent_id, pointer["version"])
        if record is None:
            raise VersionNotFoundError(f"版本不存在: {agent_id}@{version}")
        return {
            "agent_id": agent_id,
            "version": "draft" if record.status == "draft" else record.version,
            "status": record.status,
            "spec": record.spec,
            "spec_hash": record.spec_hash,
            "updated_at": record.updated_at,
            "validation": record.validation,
        }

    async def save_draft(
        self,
        agent_id: str,
        spec: dict[str, Any],
        *,
        base_spec_hash: str | None = None,
        if_match: str | None = None,
        updated_by: str = "",
    ) -> dict[str, Any]:
        agent = await self._repo.get_agent(agent_id)
        if agent is None:
            raise AgentNotFoundError(f"Agent 不存在: {agent_id}")
        current = await self._repo.get_spec(agent_id, "draft")
        current_hash = current.spec_hash if current else ""
        if base_spec_hash is not None and current_hash and base_spec_hash != current_hash:
            raise SpecConflictError("草稿已被其他请求修改，请刷新后重试")
        if if_match is not None:
            tag = if_match.strip().strip('"').removeprefix("W/").strip('"')
            if current_hash and tag != current_hash:
                raise PreconditionFailedError("If-Match 与当前草稿版本不一致")
        normalized = _normalize_spec(spec, agent_id)
        agent_meta = normalized.get("agent") or {}
        if agent_meta.get("name"):
            agent.name = str(agent_meta["name"])
        if "description" in agent_meta:
            agent.description = str(agent_meta.get("description") or "")
        if isinstance(agent_meta.get("tags"), list):
            agent.tags = [str(t) for t in agent_meta["tags"]]
        hash_ = spec_hash(normalized)
        saved = await self._repo.upsert_draft(agent_id, normalized, hash_, updated_by)
        await self._repo.update_agent(agent_id, agent.name, agent.description, agent.tags)
        log_info("authoring", "draft saved", agent=agent_id, spec_hash=hash_[:12])
        return {
            "agent_id": agent_id,
            "version": "draft",
            "spec_hash": saved.spec_hash,
            "updated_at": saved.updated_at,
            "has_unpublished_changes": True,
        }

    async def validate_agent(self, agent_id: str) -> dict[str, Any]:
        draft = await self._get_draft_record(agent_id)
        result = await self._runtime.validate_spec(draft.spec)
        await self._repo.update_validation(draft.spec_id, result)
        return {**result, "agent_id": agent_id, "spec_hash": result.get("spec_hash") or draft.spec_hash}

    async def audit_agent(self, agent_id: str) -> dict[str, Any]:
        draft = await self._get_draft_record(agent_id)
        findings = audit_spec(draft.spec)
        audit_id = await self._repo.save_audit(agent_id, draft.spec_hash, "audit", findings)
        errors = [f for f in findings if f.get("severity") == "error"]
        return {
            "agent_id": agent_id,
            "audit_id": audit_id,
            "spec_hash": draft.spec_hash,
            "ok": not errors,
            "findings": findings,
            "errors": errors,
            "warnings": [f for f in findings if f.get("severity") == "warning"],
        }

    # ------------------------------------------------------------ publish / versions
    async def publish_agent(self, agent_id: str, *, version: str | None = None, published_by: str = "") -> dict[str, Any]:
        if (await self._repo.get_agent(agent_id)) is None:
            raise AgentNotFoundError(f"Agent 不存在: {agent_id}")
        async with self._lock.acquire(agent_id):
            draft = await self._get_draft_record(agent_id)
            compile_result = await self._runtime.compile_spec(draft.spec)
            findings = compile_result.get("findings") or []
            if not compile_result.get("ok", False):
                log_warning("authoring", "publish blocked by compile errors", agent=agent_id, findings=len(findings))
                raise PublishBlockedError("编译校验未通过，发布被拒绝", findings=findings)
            if version is not None:
                if not version.strip() or version == "draft":
                    raise VersionConflictError("非法版本号")
                if await self._repo.version_exists(agent_id, version):
                    raise VersionConflictError(f"版本已存在: {version}")
                target_version = version
            else:
                existing = await self._repo.list_versions(agent_id)
                target_version = _next_version(existing)
            # 先推 runtime 加载（成功后再切库指针，失败不改状态）
            await self._runtime.load_agent(agent_id, target_version, draft.spec, mode="published")
            audit_findings = audit_spec(draft.spec)
            compiler_version = str(compile_result.get("compiler_version") or "")
            stored = await self._repo.publish_version(
                agent_id=agent_id,
                version=target_version,
                spec=draft.spec,
                spec_hash=draft.spec_hash,
                compiler_version=compiler_version,
                created_by=published_by,
                validation={"findings": findings},
            )
            await self._repo.save_audit(agent_id, draft.spec_hash, "publish", audit_findings)
            pointer = await self._repo.get_pointer(agent_id)
            log_info("authoring", "published", agent=agent_id, version=target_version)
            return {
                "agent_id": agent_id,
                "version": target_version,
                "spec_id": stored.spec_id,
                "spec_hash": stored.spec_hash,
                "compiler_version": compiler_version,
                "published_at": pointer.get("published_at") if pointer else stored.created_at,
                "audit": audit_findings,
            }

    async def list_versions(self, agent_id: str) -> dict[str, Any]:
        if (await self._repo.get_agent(agent_id)) is None:
            raise AgentNotFoundError(f"Agent 不存在: {agent_id}")
        versions = await self._repo.list_versions(agent_id)
        pointer = await self._repo.get_pointer(agent_id)
        current = pointer["version"] if pointer else None
        items = []
        for v in versions:
            item = v.to_summary()
            item["is_current"] = v.version == current
            items.append(item)
        return {"agent_id": agent_id, "published_version": current, "versions": items}

    async def rollback(self, agent_id: str, version: str, *, published_by: str = "") -> dict[str, Any]:
        if (await self._repo.get_agent(agent_id)) is None:
            raise AgentNotFoundError(f"Agent 不存在: {agent_id}")
        target = await self._repo.get_spec(agent_id, version)
        if target is None or target.status == "draft":
            raise VersionNotFoundError(f"版本不存在: {version}")
        await self._runtime.load_agent(agent_id, target.version, target.spec, mode="published")
        pointer = await self._repo.set_published_pointer(agent_id, target, published_by)
        log_info("authoring", "rolled back", agent=agent_id, version=version)
        return {"agent_id": agent_id, **pointer}

    async def delete_version(self, agent_id: str, version: str) -> dict[str, Any]:
        if (await self._repo.get_agent(agent_id)) is None:
            raise AgentNotFoundError(f"Agent 不存在: {agent_id}")
        pointer = await self._repo.get_pointer(agent_id)
        if pointer and pointer["version"] == version:
            raise VersionConflictError("不能删除当前已发布版本")
        deleted = await self._repo.delete_version(agent_id, version)
        if not deleted:
            raise VersionNotFoundError(f"版本不存在: {version}")
        return {"deleted": True, "agent_id": agent_id, "version": version}

    async def diff(self, agent_id: str, from_version: str = "published", to_version: str = "draft") -> dict[str, Any]:
        if (await self._repo.get_agent(agent_id)) is None:
            raise AgentNotFoundError(f"Agent 不存在: {agent_id}")

        async def resolve(version: str) -> SpecRecord:
            if version == "published":
                pointer = await self._repo.get_pointer(agent_id)
                if not pointer:
                    raise AgentNotPublishedError("该 Agent 尚未发布")
                rec = await self._repo.get_spec(agent_id, pointer["version"])
            else:
                rec = await self._repo.get_spec(agent_id, version)
            if rec is None:
                raise VersionNotFoundError(f"版本不存在: {version}")
            return rec

        old = await resolve(from_version)
        new = await resolve(to_version)
        changes = diff_specs(old.spec, new.spec)
        return {
            "agent_id": agent_id,
            "from": {"version": old.version, "spec_hash": old.spec_hash},
            "to": {"version": new.version, "spec_hash": new.spec_hash},
            "changes": changes,
            "count": len(changes),
        }

    # ------------------------------------------------------------ layouts
    async def get_layout(self, agent_id: str, graph_id: str) -> dict[str, Any]:
        if (await self._repo.get_agent(agent_id)) is None:
            raise AgentNotFoundError(f"Agent 不存在: {agent_id}")
        data = await self._repo.get_layout(agent_id, graph_id)
        return data or {"layout": {}, "updated_at": None}

    async def save_layout(self, agent_id: str, graph_id: str, layout: dict[str, Any]) -> dict[str, Any]:
        if (await self._repo.get_agent(agent_id)) is None:
            raise AgentNotFoundError(f"Agent 不存在: {agent_id}")
        return await self._repo.save_layout(agent_id, graph_id, layout)

    # ------------------------------------------------------------ catalog helpers
    async def get_spec_raw(self, agent_id: str, version: str) -> dict[str, Any] | None:
        """供跨 context 契约使用：返回 spec dict（不存在返回 None）。"""
        rec = await self._repo.get_spec(agent_id, version)
        return rec.spec if rec else None

    async def get_agent_specs_for_catalog(self, agent_id: str) -> dict[str, Any]:
        return {
            "pointer": await self._repo.get_pointer(agent_id),
            "draft": await self._repo.get_spec(agent_id, "draft"),
        }

    async def _get_draft_record(self, agent_id: str) -> SpecRecord:
        if (await self._repo.get_agent(agent_id)) is None:
            raise AgentNotFoundError(f"Agent 不存在: {agent_id}")
        draft = await self._repo.get_spec(agent_id, "draft")
        if draft is None:
            pointer = await self._repo.get_pointer(agent_id)
            if pointer:
                draft = await self._repo.get_spec(agent_id, pointer["version"])
        if draft is None:
            raise VersionNotFoundError(f"草稿不存在: {agent_id}")
        return draft

    # 供 catalog facade 使用的时间格式
    @staticmethod
    def _iso(value: Any) -> str:
        return to_iso(value)
