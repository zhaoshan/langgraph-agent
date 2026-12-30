"""Quality（评测）预留数据模型与仓储（PostgreSQL；阶段 5 扩展 runner/评分器）。"""

from __future__ import annotations

from typing import Any

from psycopg.types.json import Jsonb

from app.databases.pg import PgDatabase
from app.shared.clock import to_iso

DDL = """
CREATE TABLE IF NOT EXISTS eval_datasets (
  dataset_id TEXT PRIMARY KEY,
  agent_id TEXT NOT NULL DEFAULT '',
  name TEXT NOT NULL,
  description TEXT NOT NULL DEFAULT '',
  schema JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_by TEXT NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS eval_datasets_agent_idx ON eval_datasets(agent_id, created_at DESC);
CREATE TABLE IF NOT EXISTS eval_items (
  item_id TEXT PRIMARY KEY,
  dataset_id TEXT NOT NULL REFERENCES eval_datasets(dataset_id) ON DELETE CASCADE,
  input JSONB NOT NULL DEFAULT '{}'::jsonb,
  expected_output JSONB,
  metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  source_trace_id TEXT NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS eval_items_dataset_idx ON eval_items(dataset_id, created_at);
CREATE TABLE IF NOT EXISTS eval_evaluators (
  evaluator_id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  type TEXT NOT NULL DEFAULT 'llm_judge',
  config JSONB NOT NULL DEFAULT '{}'::jsonb,
  score_config JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS eval_experiments (
  experiment_id TEXT PRIMARY KEY,
  dataset_id TEXT NOT NULL DEFAULT '',
  agent_id TEXT NOT NULL DEFAULT '',
  agent_version TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'reserved',
  config JSONB NOT NULL DEFAULT '{}'::jsonb,
  summary JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_by TEXT NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  started_at TIMESTAMPTZ,
  finished_at TIMESTAMPTZ
);
CREATE TABLE IF NOT EXISTS eval_results (
  result_id TEXT PRIMARY KEY,
  experiment_id TEXT NOT NULL REFERENCES eval_experiments(experiment_id) ON DELETE CASCADE,
  item_id TEXT NOT NULL DEFAULT '',
  trace_id TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'pending',
  scores JSONB NOT NULL DEFAULT '[]'::jsonb,
  output JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""


class EvalRepository:
    def __init__(self, db: PgDatabase) -> None:
        self._db = db

    async def ensure_schema(self) -> None:
        await self._db.execute(DDL)

    async def list_datasets(self, agent_id: str | None = None) -> list[dict[str, Any]]:
        if agent_id:
            rows = await self._db.fetch_all(
                "SELECT * FROM eval_datasets WHERE agent_id=%s ORDER BY created_at DESC LIMIT 200", (agent_id,)
            )
        else:
            rows = await self._db.fetch_all("SELECT * FROM eval_datasets ORDER BY created_at DESC LIMIT 200")
        return [self._dataset(r) for r in rows]

    @staticmethod
    def _dataset(row: dict[str, Any]) -> dict[str, Any]:
        return {
            "dataset_id": row["dataset_id"],
            "agent_id": row["agent_id"],
            "name": row["name"],
            "description": row["description"],
            "schema": row.get("schema") or {},
            "created_by": row.get("created_by") or "",
            "created_at": to_iso(row.get("created_at")),
            "updated_at": to_iso(row.get("updated_at")),
        }

    async def create_dataset(
        self, *, dataset_id: str, agent_id: str, name: str, description: str, schema: dict[str, Any], created_by: str
    ) -> dict[str, Any]:
        row = await self._db.fetch_one(
            """
            INSERT INTO eval_datasets(dataset_id, agent_id, name, description, schema, created_by)
            VALUES (%s, %s, %s, %s, %s, %s) RETURNING *
            """,
            (dataset_id, agent_id, name, description, Jsonb(schema), created_by),
        )
        assert row is not None
        return self._dataset(row)

    async def get_dataset(self, dataset_id: str) -> dict[str, Any] | None:
        row = await self._db.fetch_one("SELECT * FROM eval_datasets WHERE dataset_id=%s", (dataset_id,))
        if not row:
            return None
        out = self._dataset(row)
        row2 = await self._db.fetch_one("SELECT count(*) AS n FROM eval_items WHERE dataset_id=%s", (dataset_id,))
        out["item_count"] = int((row2 or {}).get("n") or 0)
        return out

    async def add_item(
        self,
        *,
        item_id: str,
        dataset_id: str,
        input: Any,
        expected_output: Any,
        metadata: dict[str, Any],
        source_trace_id: str,
    ) -> dict[str, Any]:
        row = await self._db.fetch_one(
            """
            INSERT INTO eval_items(item_id, dataset_id, input, expected_output, metadata, source_trace_id)
            VALUES (%s, %s, %s, %s, %s, %s) RETURNING *
            """,
            (
                item_id,
                dataset_id,
                Jsonb(input if input is not None else {}),
                Jsonb(expected_output) if expected_output is not None else None,
                Jsonb(metadata),
                source_trace_id,
            ),
        )
        assert row is not None
        await self._db.execute("UPDATE eval_datasets SET updated_at=now() WHERE dataset_id=%s", (dataset_id,))
        return self._item(row)

    @staticmethod
    def _item(row: dict[str, Any]) -> dict[str, Any]:
        return {
            "item_id": row["item_id"],
            "dataset_id": row["dataset_id"],
            "input": row.get("input"),
            "expected_output": row.get("expected_output"),
            "metadata": row.get("metadata") or {},
            "source_trace_id": row.get("source_trace_id") or "",
            "created_at": to_iso(row.get("created_at")),
        }

    async def list_items(self, dataset_id: str) -> list[dict[str, Any]]:
        rows = await self._db.fetch_all(
            "SELECT * FROM eval_items WHERE dataset_id=%s ORDER BY created_at ASC LIMIT 500", (dataset_id,)
        )
        return [self._item(r) for r in rows]

    async def list_evaluators(self) -> list[dict[str, Any]]:
        rows = await self._db.fetch_all("SELECT * FROM eval_evaluators ORDER BY created_at DESC LIMIT 200")
        return [
            {
                "evaluator_id": r["evaluator_id"],
                "name": r["name"],
                "type": r["type"],
                "config": r.get("config") or {},
                "score_config": r.get("score_config") or {},
                "created_at": to_iso(r.get("created_at")),
            }
            for r in rows
        ]

    async def list_experiments(self, agent_id: str | None = None) -> list[dict[str, Any]]:
        if agent_id:
            rows = await self._db.fetch_all(
                "SELECT * FROM eval_experiments WHERE agent_id=%s ORDER BY created_at DESC LIMIT 200", (agent_id,)
            )
        else:
            rows = await self._db.fetch_all("SELECT * FROM eval_experiments ORDER BY created_at DESC LIMIT 200")
        return [
            {
                "experiment_id": r["experiment_id"],
                "dataset_id": r["dataset_id"],
                "agent_id": r["agent_id"],
                "agent_version": r.get("agent_version") or "",
                "status": r["status"],
                "config": r.get("config") or {},
                "summary": r.get("summary") or {},
                "created_by": r.get("created_by") or "",
                "created_at": to_iso(r.get("created_at")),
                "started_at": to_iso(r.get("started_at")) if r.get("started_at") else None,
                "finished_at": to_iso(r.get("finished_at")) if r.get("finished_at") else None,
            }
            for r in rows
        ]
