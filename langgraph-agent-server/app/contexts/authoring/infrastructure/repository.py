"""Authoring 仓储（PostgreSQL，psycopg；ensure_schema 幂等建表）。"""

from __future__ import annotations

from typing import Any

from psycopg.types.json import Jsonb

from app.contexts.authoring.domain.entities import AgentRecord, SpecRecord
from app.databases.pg import PgDatabase
from app.shared.clock import to_iso
from app.shared.ids import new_id

DDL = """
CREATE TABLE IF NOT EXISTS agents (
  agent_id TEXT PRIMARY KEY,
  name TEXT NOT NULL DEFAULT '',
  description TEXT NOT NULL DEFAULT '',
  tags JSONB NOT NULL DEFAULT '[]'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS agent_specs (
  spec_id TEXT PRIMARY KEY,
  agent_id TEXT NOT NULL REFERENCES agents(agent_id) ON DELETE CASCADE,
  version TEXT NOT NULL,
  status TEXT NOT NULL,
  spec JSONB NOT NULL,
  spec_hash TEXT NOT NULL,
  compiler_version TEXT NOT NULL DEFAULT '',
  validation JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_by TEXT NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (agent_id, version)
);
CREATE UNIQUE INDEX IF NOT EXISTS agent_specs_draft_uniq ON agent_specs(agent_id) WHERE status = 'draft';
CREATE TABLE IF NOT EXISTS published_pointers (
  agent_id TEXT PRIMARY KEY REFERENCES agents(agent_id) ON DELETE CASCADE,
  spec_id TEXT NOT NULL,
  version TEXT NOT NULL,
  published_by TEXT NOT NULL DEFAULT '',
  published_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS graph_layouts (
  agent_id TEXT NOT NULL,
  graph_id TEXT NOT NULL DEFAULT 'main',
  layout JSONB NOT NULL DEFAULT '{}'::jsonb,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (agent_id, graph_id)
);
CREATE TABLE IF NOT EXISTS agent_audits (
  id TEXT PRIMARY KEY,
  agent_id TEXT NOT NULL,
  spec_hash TEXT NOT NULL DEFAULT '',
  kind TEXT NOT NULL DEFAULT 'audit',
  findings JSONB NOT NULL DEFAULT '[]'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""


def _agent_from_row(row: dict[str, Any]) -> AgentRecord:
    return AgentRecord(
        agent_id=row["agent_id"],
        name=row.get("name") or "",
        description=row.get("description") or "",
        tags=list(row.get("tags") or []),
        created_at=to_iso(row.get("created_at")),
        updated_at=to_iso(row.get("updated_at")),
        published_version=row.get("published_version"),
        published_spec_id=row.get("published_spec_id"),
        published_at=to_iso(row.get("published_at")) if row.get("published_at") else None,
        draft_spec_hash=row.get("draft_spec_hash"),
    )


def _spec_from_row(row: dict[str, Any]) -> SpecRecord:
    return SpecRecord(
        spec_id=row["spec_id"],
        agent_id=row["agent_id"],
        version=row["version"],
        status=row["status"],
        spec=row.get("spec") or {},
        spec_hash=row["spec_hash"],
        compiler_version=row.get("compiler_version") or "",
        validation=row.get("validation") or {},
        created_by=row.get("created_by") or "",
        created_at=to_iso(row.get("created_at")),
        updated_at=to_iso(row.get("updated_at")),
    )


class AuthoringRepository:
    def __init__(self, db: PgDatabase) -> None:
        self._db = db

    async def ensure_schema(self) -> None:
        await self._db.execute(DDL)

    # ------------------------------------------------------------ agents
    async def create_agent(self, agent: AgentRecord) -> None:
        await self._db.execute(
            "INSERT INTO agents(agent_id, name, description, tags) VALUES (%s, %s, %s, %s)",
            (agent.agent_id, agent.name, agent.description, Jsonb(agent.tags)),
        )

    async def update_agent(self, agent_id: str, name: str, description: str, tags: list[str]) -> None:
        await self._db.execute(
            "UPDATE agents SET name=%s, description=%s, tags=%s, updated_at=now() WHERE agent_id=%s",
            (name, description, Jsonb(tags), agent_id),
        )

    async def get_agent(self, agent_id: str) -> AgentRecord | None:
        row = await self._db.fetch_one(
            """
            SELECT a.*, pp.version AS published_version, pp.spec_id AS published_spec_id, pp.published_at AS published_at,
                   d.spec_hash AS draft_spec_hash
            FROM agents a
            LEFT JOIN published_pointers pp ON pp.agent_id = a.agent_id
            LEFT JOIN agent_specs d ON d.agent_id = a.agent_id AND d.status = 'draft'
            WHERE a.agent_id = %s
            """,
            (agent_id,),
        )
        return _agent_from_row(row) if row else None

    async def list_agents(self) -> list[AgentRecord]:
        rows = await self._db.fetch_all(
            """
            SELECT a.*, pp.version AS published_version, pp.spec_id AS published_spec_id, pp.published_at AS published_at,
                   d.spec_hash AS draft_spec_hash
            FROM agents a
            LEFT JOIN published_pointers pp ON pp.agent_id = a.agent_id
            LEFT JOIN agent_specs d ON d.agent_id = a.agent_id AND d.status = 'draft'
            ORDER BY a.updated_at DESC, a.agent_id
            """
        )
        return [_agent_from_row(r) for r in rows]

    async def delete_agent(self, agent_id: str) -> bool:
        async with self._db.connection() as conn:
            cur = await conn.execute("DELETE FROM agents WHERE agent_id=%s", (agent_id,))
            return (cur.rowcount or 0) > 0

    # ------------------------------------------------------------ specs
    async def get_spec(self, agent_id: str, version: str) -> SpecRecord | None:
        if version == "draft":
            row = await self._db.fetch_one(
                "SELECT * FROM agent_specs WHERE agent_id=%s AND status='draft'", (agent_id,)
            )
        else:
            row = await self._db.fetch_one(
                "SELECT * FROM agent_specs WHERE agent_id=%s AND version=%s", (agent_id, version)
            )
        return _spec_from_row(row) if row else None

    async def upsert_draft(
        self,
        agent_id: str,
        spec: dict[str, Any],
        spec_hash: str,
        created_by: str,
        validation: dict[str, Any] | None = None,
    ) -> SpecRecord:
        row = await self._db.fetch_one(
            """
            INSERT INTO agent_specs(spec_id, agent_id, version, status, spec, spec_hash, validation, created_by)
            VALUES (%s, %s, 'draft', 'draft', %s, %s, %s, %s)
            ON CONFLICT (agent_id) WHERE status = 'draft'
            DO UPDATE SET spec = EXCLUDED.spec, spec_hash = EXCLUDED.spec_hash,
                          validation = EXCLUDED.validation, created_by = EXCLUDED.created_by, updated_at = now()
            RETURNING *
            """,
            (new_id("spec"), agent_id, Jsonb(spec), spec_hash, Jsonb(validation or {}), created_by),
        )
        assert row is not None
        return _spec_from_row(row)

    async def update_validation(self, spec_id: str, validation: dict[str, Any]) -> None:
        await self._db.execute(
            "UPDATE agent_specs SET validation=%s, updated_at=now() WHERE spec_id=%s",
            (Jsonb(validation), spec_id),
        )

    async def list_versions(self, agent_id: str) -> list[SpecRecord]:
        rows = await self._db.fetch_all(
            "SELECT * FROM agent_specs WHERE agent_id=%s AND status <> 'draft' ORDER BY created_at DESC",
            (agent_id,),
        )
        return [_spec_from_row(r) for r in rows]

    async def publish_version(
        self,
        *,
        agent_id: str,
        version: str,
        spec: dict[str, Any],
        spec_hash: str,
        compiler_version: str,
        created_by: str,
        validation: dict[str, Any],
    ) -> SpecRecord:
        spec_id = new_id("ver")
        async with self._db.connection() as conn:
            async with conn.transaction():
                await conn.execute(
                    "UPDATE agent_specs SET status='archived', updated_at=now() WHERE agent_id=%s AND status='published'",
                    (agent_id,),
                )
                row = await conn.execute(
                    """
                    INSERT INTO agent_specs(spec_id, agent_id, version, status, spec, spec_hash, compiler_version, validation, created_by)
                    VALUES (%s, %s, %s, 'published', %s, %s, %s, %s, %s) RETURNING *
                    """,
                    (spec_id, agent_id, version, Jsonb(spec), spec_hash, compiler_version, Jsonb(validation), created_by),
                )
                new_row = await row.fetchone()
                await conn.execute(
                    """
                    INSERT INTO published_pointers(agent_id, spec_id, version, published_by, published_at)
                    VALUES (%s, %s, %s, %s, now())
                    ON CONFLICT (agent_id) DO UPDATE SET spec_id=EXCLUDED.spec_id, version=EXCLUDED.version,
                        published_by=EXCLUDED.published_by, published_at=now()
                    """,
                    (agent_id, spec_id, version, created_by),
                )
                await conn.execute("UPDATE agents SET updated_at=now() WHERE agent_id=%s", (agent_id,))
        assert new_row is not None
        return _spec_from_row(new_row)

    async def set_published_pointer(self, agent_id: str, version_row: SpecRecord, published_by: str) -> dict[str, Any]:
        async with self._db.connection() as conn:
            async with conn.transaction():
                await conn.execute(
                    "UPDATE agent_specs SET status='archived', updated_at=now() WHERE agent_id=%s AND status='published' AND spec_id<>%s",
                    (agent_id, version_row.spec_id),
                )
                await conn.execute(
                    "UPDATE agent_specs SET status='published', updated_at=now() WHERE spec_id=%s", (version_row.spec_id,)
                )
                row = await conn.execute(
                    """
                    INSERT INTO published_pointers(agent_id, spec_id, version, published_by, published_at)
                    VALUES (%s, %s, %s, %s, now())
                    ON CONFLICT (agent_id) DO UPDATE SET spec_id=EXCLUDED.spec_id, version=EXCLUDED.version,
                        published_by=EXCLUDED.published_by, published_at=now()
                    RETURNING *
                    """,
                    (agent_id, version_row.spec_id, version_row.version, published_by),
                )
                ptr = await row.fetchone()
        assert ptr is not None
        return {
            "agent_id": agent_id,
            "version": ptr["version"],
            "spec_id": ptr["spec_id"],
            "published_by": ptr.get("published_by") or "",
            "published_at": to_iso(ptr.get("published_at")),
        }

    async def get_pointer(self, agent_id: str) -> dict[str, Any] | None:
        row = await self._db.fetch_one("SELECT * FROM published_pointers WHERE agent_id=%s", (agent_id,))
        if not row:
            return None
        return {
            "agent_id": row["agent_id"],
            "version": row["version"],
            "spec_id": row["spec_id"],
            "published_by": row.get("published_by") or "",
            "published_at": to_iso(row.get("published_at")),
        }

    async def delete_version(self, agent_id: str, version: str) -> bool:
        async with self._db.connection() as conn:
            cur = await conn.execute(
                "DELETE FROM agent_specs WHERE agent_id=%s AND version=%s AND status <> 'draft'", (agent_id, version)
            )
            return (cur.rowcount or 0) > 0

    async def version_exists(self, agent_id: str, version: str) -> bool:
        row = await self._db.fetch_one(
            "SELECT 1 AS x FROM agent_specs WHERE agent_id=%s AND version=%s", (agent_id, version)
        )
        return row is not None

    # ------------------------------------------------------------ audits / layouts
    async def save_audit(self, agent_id: str, spec_hash: str, kind: str, findings: list[dict[str, Any]]) -> str:
        audit_id = new_id("aud")
        await self._db.execute(
            "INSERT INTO agent_audits(id, agent_id, spec_hash, kind, findings) VALUES (%s, %s, %s, %s, %s)",
            (audit_id, agent_id, spec_hash, kind, Jsonb(findings)),
        )
        return audit_id

    async def get_layout(self, agent_id: str, graph_id: str) -> dict[str, Any] | None:
        row = await self._db.fetch_one(
            "SELECT layout, updated_at FROM graph_layouts WHERE agent_id=%s AND graph_id=%s", (agent_id, graph_id)
        )
        if not row:
            return None
        return {"layout": row.get("layout") or {}, "updated_at": to_iso(row.get("updated_at"))}

    async def save_layout(self, agent_id: str, graph_id: str, layout: dict[str, Any]) -> dict[str, Any]:
        row = await self._db.fetch_one(
            """
            INSERT INTO graph_layouts(agent_id, graph_id, layout, updated_at) VALUES (%s, %s, %s, now())
            ON CONFLICT (agent_id, graph_id) DO UPDATE SET layout=EXCLUDED.layout, updated_at=now()
            RETURNING layout, updated_at
            """,
            (agent_id, graph_id, Jsonb(layout)),
        )
        assert row is not None
        return {"layout": row.get("layout") or {}, "updated_at": to_iso(row.get("updated_at"))}
