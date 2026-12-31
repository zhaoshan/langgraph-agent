"""Assets 工具注册表仓储（PostgreSQL）。"""

from __future__ import annotations

from typing import Any

from psycopg.types.json import Jsonb

from app.contexts.assets.domain.models import ToolNotFoundError
from app.databases.pg import PgDatabase
from app.shared.clock import to_iso

DDL = """
CREATE TABLE IF NOT EXISTS tools (
  tool_id TEXT PRIMARY KEY,
  name TEXT NOT NULL DEFAULT '',
  description TEXT NOT NULL DEFAULT '',
  type TEXT NOT NULL DEFAULT 'builtin',
  config JSONB NOT NULL DEFAULT '{}'::jsonb,
  input_schema JSONB NOT NULL DEFAULT '{}'::jsonb,
  timeout_seconds DOUBLE PRECISION,
  retry JSONB,
  consequential BOOLEAN NOT NULL DEFAULT FALSE,
  approval_required BOOLEAN NOT NULL DEFAULT FALSE,
  enabled BOOLEAN NOT NULL DEFAULT TRUE,
  created_by TEXT NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS tools_type_idx ON tools(type, tool_id);
"""


class AssetsRepository:
    def __init__(self, db: PgDatabase) -> None:
        self._db = db

    async def ensure_schema(self) -> None:
        await self._db.execute(DDL)

    @staticmethod
    def _tool(row: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": row["tool_id"],
            "tool_id": row["tool_id"],
            "name": row.get("name") or "",
            "description": row.get("description") or "",
            "type": row.get("type") or "builtin",
            "config": row.get("config") or {},
            "input_schema": row.get("input_schema") or {},
            "timeout_seconds": row.get("timeout_seconds"),
            "retry": row.get("retry"),
            "consequential": bool(row.get("consequential")),
            "approval_required": bool(row.get("approval_required")),
            "enabled": bool(row.get("enabled", True)),
            "created_by": row.get("created_by") or "",
            "created_at": to_iso(row.get("created_at")),
            "updated_at": to_iso(row.get("updated_at")),
        }

    async def list_tools(self, *, type: str | None = None, include_disabled: bool = False) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if type:
            clauses.append("type = %s")
            params.append(type)
        if not include_disabled:
            clauses.append("enabled = TRUE")
        sql = "SELECT * FROM tools"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY tool_id LIMIT 200"
        rows = await self._db.fetch_all(sql, tuple(params))
        return [self._tool(r) for r in rows]

    async def get_tool(self, tool_id: str) -> dict[str, Any] | None:
        row = await self._db.fetch_one("SELECT * FROM tools WHERE tool_id = %s", (tool_id,))
        return self._tool(row) if row else None

    async def create_tool(
        self,
        *,
        tool_id: str,
        name: str,
        description: str,
        type: str,
        config: dict[str, Any],
        input_schema: dict[str, Any],
        timeout_seconds: float | None,
        retry: dict[str, Any] | None,
        consequential: bool,
        approval_required: bool,
        enabled: bool,
        created_by: str,
    ) -> dict[str, Any] | None:
        row = await self._db.fetch_one(
            """
            INSERT INTO tools
              (tool_id, name, description, type, config, input_schema, timeout_seconds, retry,
               consequential, approval_required, enabled, created_by)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (tool_id) DO NOTHING
            RETURNING *
            """,
            (
                tool_id,
                name,
                description,
                type,
                Jsonb(config),
                Jsonb(input_schema),
                timeout_seconds,
                Jsonb(retry) if retry is not None else None,
                consequential,
                approval_required,
                enabled,
                created_by,
            ),
        )
        return self._tool(row) if row else None

    async def update_tool(
        self,
        tool_id: str,
        *,
        name: str,
        description: str,
        type: str,
        config: dict[str, Any],
        input_schema: dict[str, Any],
        timeout_seconds: float | None,
        retry: dict[str, Any] | None,
        consequential: bool,
        approval_required: bool,
        enabled: bool,
    ) -> dict[str, Any]:
        row = await self._db.fetch_one(
            """
            UPDATE tools
               SET name=%s, description=%s, type=%s, config=%s, input_schema=%s,
                   timeout_seconds=%s, retry=%s, consequential=%s, approval_required=%s,
                   enabled=%s, updated_at=now()
             WHERE tool_id=%s
            RETURNING *
            """,
            (
                name,
                description,
                type,
                Jsonb(config),
                Jsonb(input_schema),
                timeout_seconds,
                Jsonb(retry) if retry is not None else None,
                consequential,
                approval_required,
                enabled,
                tool_id,
            ),
        )
        if row is None:
            raise ToolNotFoundError(f"工具不存在: {tool_id}")
        return self._tool(row)

    async def delete_tool(self, tool_id: str) -> bool:
        row = await self._db.fetch_one("DELETE FROM tools WHERE tool_id=%s RETURNING tool_id", (tool_id,))
        return row is not None
