"""Platform 受支持模型目录仓储（PostgreSQL）。"""

from __future__ import annotations

from typing import Any

from app.contexts.platform.domain.models import ModelNotFoundError
from app.databases.pg import PgDatabase
from app.shared.clock import to_iso

DDL = """
CREATE TABLE IF NOT EXISTS platform_supported_models (
  model_id TEXT PRIMARY KEY,
  provider TEXT NOT NULL,
  model_name TEXT NOT NULL,
  label TEXT NOT NULL DEFAULT '',
  description TEXT NOT NULL DEFAULT '',
  default_temperature DOUBLE PRECISION NOT NULL DEFAULT 0.2,
  default_max_tokens INTEGER NOT NULL DEFAULT 2048,
  enabled BOOLEAN NOT NULL DEFAULT TRUE,
  base_url TEXT NOT NULL DEFAULT '',
  secret_ref TEXT NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE platform_supported_models ADD COLUMN IF NOT EXISTS base_url TEXT NOT NULL DEFAULT '';
ALTER TABLE platform_supported_models ADD COLUMN IF NOT EXISTS secret_ref TEXT NOT NULL DEFAULT '';
"""


class PlatformRepository:
    def __init__(self, db: PgDatabase) -> None:
        self._db = db

    async def ensure_schema(self) -> None:
        await self._db.execute(DDL)

    @staticmethod
    def _model(row: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": row["model_id"],
            "provider": row["provider"],
            "name": row["model_name"],
            "label": row.get("label") or row["model_name"],
            "description": row.get("description") or "",
            "default_temperature": float(row.get("default_temperature", 0.2)),
            "default_max_tokens": int(row.get("default_max_tokens", 2048)),
            "enabled": bool(row.get("enabled", True)),
            "base_url": row.get("base_url") or "",
            "secret_ref": row.get("secret_ref") or "",
            "created_at": to_iso(row.get("created_at")),
            "updated_at": to_iso(row.get("updated_at")),
        }

    async def count(self) -> int:
        row = await self._db.fetch_one("SELECT count(*) AS n FROM platform_supported_models")
        return int((row or {}).get("n") or 0)

    async def list_models(self, *, include_disabled: bool = False) -> list[dict[str, Any]]:
        sql = "SELECT * FROM platform_supported_models"
        if not include_disabled:
            sql += " WHERE enabled = TRUE"
        sql += " ORDER BY provider, model_name"
        rows = await self._db.fetch_all(sql)
        return [self._model(r) for r in rows]

    async def get_model(self, model_id: str) -> dict[str, Any] | None:
        row = await self._db.fetch_one("SELECT * FROM platform_supported_models WHERE model_id = %s", (model_id,))
        return self._model(row) if row else None

    async def create(
        self,
        *,
        model_id: str,
        provider: str,
        name: str,
        label: str,
        description: str,
        default_temperature: float,
        default_max_tokens: int,
        enabled: bool,
        base_url: str = "",
        secret_ref: str = "",
    ) -> dict[str, Any] | None:
        row = await self._db.fetch_one(
            """
            INSERT INTO platform_supported_models
              (model_id, provider, model_name, label, description, default_temperature, default_max_tokens, enabled, base_url, secret_ref)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (model_id) DO NOTHING
            RETURNING *
            """,
            (model_id, provider, name, label, description, default_temperature, default_max_tokens, enabled, base_url, secret_ref),
        )
        return self._model(row) if row else None

    async def update_model(
        self,
        model_id: str,
        *,
        provider: str,
        name: str,
        label: str,
        description: str,
        default_temperature: float,
        default_max_tokens: int,
        enabled: bool,
        base_url: str = "",
        secret_ref: str = "",
    ) -> dict[str, Any]:
        row = await self._db.fetch_one(
            """
            UPDATE platform_supported_models
               SET provider=%s, model_name=%s, label=%s, description=%s,
                   default_temperature=%s, default_max_tokens=%s, enabled=%s,
                   base_url=%s, secret_ref=%s, updated_at=now()
             WHERE model_id=%s
            RETURNING *
            """,
            (provider, name, label, description, default_temperature, default_max_tokens, enabled, base_url, secret_ref, model_id),
        )
        if row is None:
            raise ModelNotFoundError(f"模型不存在: {model_id}")
        return self._model(row)

    async def delete_model(self, model_id: str) -> bool:
        row = await self._db.fetch_one("DELETE FROM platform_supported_models WHERE model_id=%s RETURNING model_id", (model_id,))
        return row is not None
