"""Platform 应用服务：系统支持模型目录（列表/维护/首次启动种子）。"""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

from app.contexts.platform.domain.models import (
    DEFAULT_SUPPORTED_MODELS,
    ModelAlreadyExistsError,
    ModelNotFoundError,
    SupportedModel,
)
from app.shared.logging import log_warning


class ModelCatalogService:
    def __init__(self, *, repo: Any) -> None:
        self._repo = repo

    async def ensure_seed(self, seed_json: str = "") -> None:
        """仅当目录为空时写入种子（尊重管理员删除/维护结果；并发启动用 ON CONFLICT DO NOTHING 保证幂等）。"""
        if await self._repo.count() > 0:
            return
        entries: list[dict[str, Any]]
        if seed_json.strip():
            try:
                parsed = json.loads(seed_json)
                if not isinstance(parsed, list):
                    raise ValueError("seed 必须为数组")
                entries = []
                for item in parsed:
                    if not isinstance(item, dict):
                        raise ValueError("seed 条目必须为对象")
                    m = SupportedModel(
                        model_id=str(item.get("id") or item.get("model_id") or ""),
                        provider=str(item.get("provider") or ""),
                        name=str(item.get("name") or ""),
                        label=str(item.get("label") or ""),
                        description=str(item.get("description") or ""),
                        default_temperature=float(item.get("default_temperature", 0.2)),
                        default_max_tokens=int(item.get("default_max_tokens", 2048)),
                        enabled=bool(item.get("enabled", True)),
                        base_url=str(item.get("base_url") or ""),
                        secret_ref=str(item.get("secret_ref") or ""),
                        kind=str(item.get("kind") or "chat"),
                        dimensions=int(item["dimensions"]) if item.get("dimensions") is not None else None,
                    ).normalized()
                    entries.append(m.to_dict())
            except Exception as exc:  # noqa: BLE001 - 配置错误降级到内置默认目录
                log_warning("platform-model-catalog", "invalid SUPPORTED_MODELS_SEED, fallback to defaults", error=type(exc).__name__)
                entries = []
        else:
            entries = []
        if not entries:
            entries = [asdict(m) for m in DEFAULT_SUPPORTED_MODELS]
        for entry in entries:
            await self._repo.create(
                model_id=str(entry["id"] if "id" in entry else entry.get("model_id", "")),
                provider=str(entry["provider"]),
                name=str(entry["name"]),
                label=str(entry.get("label") or entry["name"]),
                description=str(entry.get("description") or ""),
                default_temperature=float(entry.get("default_temperature", 0.2)),
                default_max_tokens=int(entry.get("default_max_tokens", 2048)),
                enabled=bool(entry.get("enabled", True)),
                base_url=str(entry.get("base_url") or ""),
                secret_ref=str(entry.get("secret_ref") or ""),
                kind=str(entry.get("kind") or "chat"),
                dimensions=int(entry["dimensions"]) if entry.get("dimensions") is not None else None,
            )

    async def list_models(self, include_disabled: bool = False, kind: str | None = "chat") -> list[dict[str, Any]]:
        return await self._repo.list_models(include_disabled=include_disabled, kind=kind)

    async def get_embedding_model(self) -> dict[str, Any] | None:
        return await self._repo.get_embedding_model()

    async def create_model(
        self,
        *,
        model_id: str = "",
        provider: str,
        name: str,
        label: str = "",
        description: str = "",
        default_temperature: float = 0.2,
        default_max_tokens: int = 2048,
        enabled: bool = True,
        base_url: str = "",
        secret_ref: str = "",
        kind: str = "chat",
        dimensions: int | None = None,
    ) -> dict[str, Any]:
        candidate = SupportedModel(
            model_id=(model_id or "").strip() or f"{provider.strip()}:{name.strip()}",
            provider=provider,
            name=name,
            label=label,
            description=description,
            default_temperature=default_temperature,
            default_max_tokens=default_max_tokens,
            enabled=enabled,
            base_url=base_url,
            secret_ref=secret_ref,
            kind=kind,
            dimensions=dimensions,
        ).normalized()
        if await self._repo.get_model(candidate.model_id) is not None:
            raise ModelAlreadyExistsError(f"模型已存在: {candidate.model_id}")
        created = await self._repo.create(
            model_id=candidate.model_id,
            provider=candidate.provider,
            name=candidate.name,
            label=candidate.label,
            description=candidate.description,
            default_temperature=candidate.default_temperature,
            default_max_tokens=candidate.default_max_tokens,
            enabled=candidate.enabled,
            base_url=candidate.base_url,
            secret_ref=candidate.secret_ref,
            kind=candidate.kind,
            dimensions=candidate.dimensions,
        )
        if created is None:
            raise ModelAlreadyExistsError(f"模型已存在: {candidate.model_id}")
        return created

    async def update_model(
        self,
        model_id: str,
        *,
        provider: str | None = None,
        name: str | None = None,
        label: str | None = None,
        description: str | None = None,
        default_temperature: float | None = None,
        default_max_tokens: int | None = None,
        enabled: bool | None = None,
        base_url: str | None = None,
        secret_ref: str | None = None,
        kind: str | None = None,
        dimensions: int | None = None,
    ) -> dict[str, Any]:
        existing = await self._repo.get_model(model_id)
        if existing is None:
            raise ModelNotFoundError(f"模型不存在: {model_id}")
        merged = SupportedModel(
            model_id=model_id,
            provider=provider if provider is not None else str(existing["provider"]),
            name=name if name is not None else str(existing["name"]),
            label=label if label is not None else str(existing.get("label") or ""),
            description=description if description is not None else str(existing.get("description") or ""),
            default_temperature=(
                default_temperature if default_temperature is not None else float(existing.get("default_temperature", 0.2))
            ),
            default_max_tokens=(
                default_max_tokens if default_max_tokens is not None else int(existing.get("default_max_tokens", 2048))
            ),
            enabled=enabled if enabled is not None else bool(existing.get("enabled", True)),
            base_url=base_url if base_url is not None else str(existing.get("base_url") or ""),
            secret_ref=secret_ref if secret_ref is not None else str(existing.get("secret_ref") or ""),
            kind=kind if kind is not None else str(existing.get("kind") or "chat"),
            dimensions=dimensions if dimensions is not None else existing.get("dimensions"),
        ).normalized()
        return await self._repo.update_model(
            model_id,
            provider=merged.provider,
            name=merged.name,
            label=merged.label,
            description=merged.description,
            default_temperature=merged.default_temperature,
            default_max_tokens=merged.default_max_tokens,
            enabled=merged.enabled,
            base_url=merged.base_url,
            secret_ref=merged.secret_ref,
            kind=merged.kind,
            dimensions=merged.dimensions,
        )

    async def delete_model(self, model_id: str) -> bool:
        existing = await self._repo.get_model(model_id)
        if existing is None:
            raise ModelNotFoundError(f"模型不存在: {model_id}")
        return await self._repo.delete_model(model_id)
