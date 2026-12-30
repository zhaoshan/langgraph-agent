"""Execution（BFF）仓储：user_sessions / session_messages / session_runs（PostgreSQL）。"""

from __future__ import annotations

from typing import Any

from psycopg.types.json import Jsonb

from app.contexts.execution.domain.entities import Session, SessionRun
from app.databases.pg import PgDatabase
from app.shared.clock import to_iso

DDL = """
CREATE TABLE IF NOT EXISTS user_sessions (
  session_id TEXT PRIMARY KEY,
  thread_id TEXT NOT NULL UNIQUE,
  agent_id TEXT NOT NULL,
  agent_version TEXT NOT NULL DEFAULT '',
  mode TEXT NOT NULL DEFAULT 'published',
  user_id TEXT NOT NULL DEFAULT '',
  tenant_id TEXT NOT NULL DEFAULT '',
  channel TEXT NOT NULL DEFAULT 'web',
  source TEXT NOT NULL DEFAULT 'manual',
  status TEXT NOT NULL DEFAULT 'active',
  metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS user_sessions_agent_idx ON user_sessions(agent_id, created_at DESC);
CREATE TABLE IF NOT EXISTS session_messages (
  id BIGSERIAL PRIMARY KEY,
  session_id TEXT NOT NULL,
  thread_id TEXT NOT NULL,
  run_id TEXT NOT NULL DEFAULT '',
  message_id TEXT NOT NULL,
  role TEXT NOT NULL,
  content TEXT NOT NULL DEFAULT '',
  node TEXT NOT NULL DEFAULT '',
  trace_id TEXT NOT NULL DEFAULT '',
  seq INTEGER NOT NULL DEFAULT 0,
  source TEXT NOT NULL DEFAULT 'manual',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (session_id, message_id)
);
CREATE INDEX IF NOT EXISTS session_messages_thread_idx ON session_messages(thread_id, seq);
CREATE TABLE IF NOT EXISTS session_runs (
  run_id TEXT PRIMARY KEY,
  thread_id TEXT NOT NULL,
  session_id TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending',
  input JSONB,
  output JSONB,
  interrupts JSONB NOT NULL DEFAULT '[]'::jsonb,
  usage JSONB NOT NULL DEFAULT '{}'::jsonb,
  error JSONB,
  trace JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS session_runs_thread_idx ON session_runs(thread_id, created_at DESC);
"""


def _session_from_row(row: dict[str, Any]) -> Session:
    return Session(
        session_id=row["session_id"],
        thread_id=row["thread_id"],
        agent_id=row["agent_id"],
        agent_version=row.get("agent_version") or "",
        mode=row.get("mode") or "published",
        user_id=row.get("user_id") or "",
        tenant_id=row.get("tenant_id") or "",
        channel=row.get("channel") or "web",
        source=row.get("source") or "manual",
        status=row.get("status") or "active",
        metadata=row.get("metadata") or {},
        created_at=to_iso(row.get("created_at")),
        updated_at=to_iso(row.get("updated_at")),
    )


def _run_from_row(row: dict[str, Any]) -> SessionRun:
    return SessionRun(
        run_id=row["run_id"],
        thread_id=row["thread_id"],
        session_id=row["session_id"],
        status=row.get("status") or "unknown",
        input=row.get("input"),
        output=row.get("output"),
        interrupts=list(row.get("interrupts") or []),
        usage=dict(row.get("usage") or {}),
        error=row.get("error"),
        trace=dict(row.get("trace") or {}),
        created_at=to_iso(row.get("created_at")),
        updated_at=to_iso(row.get("updated_at")),
    )


class ExecutionRepository:
    def __init__(self, db: PgDatabase) -> None:
        self._db = db

    async def ensure_schema(self) -> None:
        await self._db.execute(DDL)

    # ------------------------------------------------------------ sessions
    async def save_session(self, session: Session) -> None:
        await self._db.execute(
            """
            INSERT INTO user_sessions(session_id, thread_id, agent_id, agent_version, mode, user_id, tenant_id, channel, source, status, metadata)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (session_id) DO UPDATE SET status=EXCLUDED.status, metadata=EXCLUDED.metadata, updated_at=now()
            """,
            (
                session.session_id,
                session.thread_id,
                session.agent_id,
                session.agent_version,
                session.mode,
                session.user_id,
                session.tenant_id,
                session.channel,
                session.source,
                session.status,
                Jsonb(session.metadata or {}),
            ),
        )

    async def get_session_by_thread(self, thread_id: str) -> Session | None:
        row = await self._db.fetch_one("SELECT * FROM user_sessions WHERE thread_id=%s", (thread_id,))
        return _session_from_row(row) if row else None

    async def get_session(self, session_id: str) -> Session | None:
        row = await self._db.fetch_one("SELECT * FROM user_sessions WHERE session_id=%s", (session_id,))
        return _session_from_row(row) if row else None

    async def list_sessions(self, agent_id: str | None = None) -> list[Session]:
        if agent_id:
            rows = await self._db.fetch_all(
                "SELECT * FROM user_sessions WHERE agent_id=%s ORDER BY created_at DESC LIMIT 200", (agent_id,)
            )
        else:
            rows = await self._db.fetch_all("SELECT * FROM user_sessions ORDER BY created_at DESC LIMIT 200")
        return [_session_from_row(r) for r in rows]

    # ------------------------------------------------------------ runs
    async def upsert_run(self, run: SessionRun) -> None:
        await self._db.execute(
            """
            INSERT INTO session_runs(run_id, thread_id, session_id, status, input, output, interrupts, usage, error, trace, created_at, updated_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, COALESCE(%s::timestamptz, now()), now())
            ON CONFLICT (run_id) DO UPDATE SET status=EXCLUDED.status, output=EXCLUDED.output, interrupts=EXCLUDED.interrupts,
                usage=EXCLUDED.usage, error=EXCLUDED.error, trace=EXCLUDED.trace, updated_at=now()
            """,
            (
                run.run_id,
                run.thread_id,
                run.session_id,
                run.status,
                Jsonb(run.input) if run.input is not None else None,
                Jsonb(run.output) if run.output is not None else None,
                Jsonb(run.interrupts or []),
                Jsonb(run.usage or {}),
                Jsonb(run.error) if run.error is not None else None,
                Jsonb(run.trace or {}),
                run.created_at or None,
            ),
        )

    async def get_run(self, run_id: str) -> SessionRun | None:
        row = await self._db.fetch_one("SELECT * FROM session_runs WHERE run_id=%s", (run_id,))
        return _run_from_row(row) if row else None

    async def list_runs(self, thread_id: str | None = None) -> list[SessionRun]:
        if thread_id:
            rows = await self._db.fetch_all(
                "SELECT * FROM session_runs WHERE thread_id=%s ORDER BY created_at DESC LIMIT 200", (thread_id,)
            )
        else:
            rows = await self._db.fetch_all("SELECT * FROM session_runs ORDER BY created_at DESC LIMIT 200")
        return [_run_from_row(r) for r in rows]

    # ------------------------------------------------------------ messages
    async def append_messages(
        self,
        *,
        session_id: str,
        thread_id: str,
        run_id: str,
        source: str,
        messages: list[dict[str, Any]],
    ) -> int:
        existing = await self._db.fetch_one(
            "SELECT count(*) AS n FROM session_messages WHERE session_id=%s", (session_id,)
        )
        offset = int((existing or {}).get("n") or 0)
        new_items = messages[offset:] if offset > 0 else messages
        inserted = 0
        for i, msg in enumerate(new_items):
            idx = offset + i
            if not isinstance(msg, dict):
                continue
            role = str(msg.get("role") or msg.get("type") or "assistant")
            content = msg.get("content")
            if not isinstance(content, str):
                content = str(content) if content is not None else ""
            message_id = f"{run_id}:{idx}:{role}"
            row = await self._db.fetch_one(
                """
                INSERT INTO session_messages(session_id, thread_id, run_id, message_id, role, content, source, seq)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (session_id, message_id) DO NOTHING
                RETURNING id
                """,
                (session_id, thread_id, run_id, message_id, role, content[:20000], source, idx),
            )
            if row:
                inserted += 1
        return inserted

    async def list_messages(self, thread_id: str) -> list[dict[str, Any]]:
        rows = await self._db.fetch_all(
            "SELECT * FROM session_messages WHERE thread_id=%s ORDER BY seq ASC, id ASC LIMIT 500", (thread_id,)
        )
        return [
            {
                "id": r["id"],
                "session_id": r["session_id"],
                "thread_id": r["thread_id"],
                "run_id": r["run_id"],
                "message_id": r["message_id"],
                "role": r["role"],
                "content": r["content"],
                "source": r["source"],
                "seq": r["seq"],
                "created_at": to_iso(r.get("created_at")),
            }
            for r in rows
        ]
