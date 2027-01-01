"""Assets 工具注册表仓储（PostgreSQL）。"""

from __future__ import annotations

from typing import Any

from psycopg.types.json import Jsonb

from app.contexts.assets.domain.knowledge import KnowledgeNotFoundError
from app.contexts.assets.domain.models import ToolNotFoundError
from app.contexts.assets.domain.resources import ResourceNotFoundError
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
ALTER TABLE tools ADD COLUMN IF NOT EXISTS version INTEGER NOT NULL DEFAULT 1;
ALTER TABLE tools ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'active';
CREATE TABLE IF NOT EXISTS platform_tool_versions (
  tool_id TEXT NOT NULL REFERENCES tools(tool_id) ON DELETE CASCADE,
  version INTEGER NOT NULL,
  name TEXT NOT NULL DEFAULT '',
  description TEXT NOT NULL DEFAULT '',
  type TEXT NOT NULL DEFAULT 'builtin',
  config JSONB NOT NULL DEFAULT '{}'::jsonb,
  input_schema JSONB NOT NULL DEFAULT '{}'::jsonb,
  timeout_seconds DOUBLE PRECISION,
  retry JSONB,
  consequential BOOLEAN NOT NULL DEFAULT FALSE,
  approval_required BOOLEAN NOT NULL DEFAULT FALSE,
  created_by TEXT NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (tool_id, version)
);
INSERT INTO platform_tool_versions(tool_id, version, name, description, type, config, input_schema, timeout_seconds, retry, consequential, approval_required, created_by)
SELECT tool_id, version, name, description, type, config, input_schema, timeout_seconds, retry, consequential, approval_required, created_by
  FROM tools ON CONFLICT (tool_id, version) DO NOTHING;
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS knowledge_collections (
  collection_id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  description TEXT NOT NULL DEFAULT '',
  metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS knowledge_documents (
  document_id TEXT PRIMARY KEY,
  collection_id TEXT NOT NULL REFERENCES knowledge_collections(collection_id) ON DELETE CASCADE,
  title TEXT NOT NULL DEFAULT '',
  content TEXT NOT NULL DEFAULT '',
  metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS knowledge_documents_col_idx ON knowledge_documents(collection_id, created_at);
CREATE TABLE IF NOT EXISTS knowledge_chunks (
  chunk_id TEXT PRIMARY KEY,
  document_id TEXT NOT NULL REFERENCES knowledge_documents(document_id) ON DELETE CASCADE,
  collection_id TEXT NOT NULL REFERENCES knowledge_collections(collection_id) ON DELETE CASCADE,
  chunk_index INTEGER NOT NULL DEFAULT 0,
  content TEXT NOT NULL,
  embedding vector NOT NULL,
  embedding_dims INTEGER NOT NULL DEFAULT 64,
  metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS knowledge_chunks_col_idx ON knowledge_chunks(collection_id);
ALTER TABLE knowledge_chunks ALTER COLUMN embedding TYPE vector USING embedding::vector;
ALTER TABLE knowledge_chunks ADD COLUMN IF NOT EXISTS embedding_dims INTEGER NOT NULL DEFAULT 64;
CREATE TABLE IF NOT EXISTS mcp_servers (
  server_id TEXT PRIMARY KEY,
  name TEXT NOT NULL DEFAULT '',
  description TEXT NOT NULL DEFAULT '',
  transport TEXT NOT NULL DEFAULT 'http',
  url TEXT NOT NULL DEFAULT '',
  command TEXT NOT NULL DEFAULT '',
  args JSONB NOT NULL DEFAULT '[]'::jsonb,
  auth_ref TEXT NOT NULL DEFAULT '',
  tools_allowlist JSONB NOT NULL DEFAULT '[]'::jsonb,
  enabled BOOLEAN NOT NULL DEFAULT TRUE,
  created_by TEXT NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS skills (
  skill_id TEXT PRIMARY KEY,
  name TEXT NOT NULL DEFAULT '',
  description TEXT NOT NULL DEFAULT '',
  mode TEXT NOT NULL DEFAULT 'llm',
  prompt TEXT NOT NULL DEFAULT '',
  script TEXT NOT NULL DEFAULT '',
  input_schema JSONB NOT NULL DEFAULT '{}'::jsonb,
  output_contract JSONB NOT NULL DEFAULT '{}'::jsonb,
  enabled BOOLEAN NOT NULL DEFAULT TRUE,
  created_by TEXT NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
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
            "version": int(row.get("version") or 1),
            "status": row.get("status") or "active",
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
        async with self._db.connection() as conn:
            async with conn.transaction():
                cur = await conn.execute(
                    """
                    INSERT INTO tools
                      (tool_id, name, description, type, config, input_schema, timeout_seconds, retry,
                       consequential, approval_required, enabled, created_by, version, status)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 1, 'active')
                    ON CONFLICT (tool_id) DO NOTHING
                    RETURNING *
                    """,
                    (
                        tool_id, name, description, type, Jsonb(config), Jsonb(input_schema), timeout_seconds,
                        Jsonb(retry) if retry is not None else None, consequential, approval_required, enabled, created_by,
                    ),
                )
                row = await cur.fetchone()
                if row is None:
                    return None
                await conn.execute(
                    """
                    INSERT INTO platform_tool_versions
                      (tool_id, version, name, description, type, config, input_schema, timeout_seconds, retry,
                       consequential, approval_required, created_by)
                    VALUES (%s, 1, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        tool_id, name, description, type, Jsonb(config), Jsonb(input_schema), timeout_seconds,
                        Jsonb(retry) if retry is not None else None, consequential, approval_required, created_by,
                    ),
                )
        return self._tool(dict(row))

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
        existing = await self.get_tool(tool_id)
        if existing is None:
            raise ToolNotFoundError(f"工具不存在: {tool_id}")
        definition_changed = any(
            [
                existing.get("name") != name,
                existing.get("description") != description,
                existing.get("type") != type,
                (existing.get("config") or {}) != config,
                (existing.get("input_schema") or {}) != input_schema,
                existing.get("timeout_seconds") != timeout_seconds,
                (existing.get("retry") or None) != (retry or None),
                bool(existing.get("consequential")) != consequential,
                bool(existing.get("approval_required")) != approval_required,
            ]
        )
        async with self._db.connection() as conn:
            async with conn.transaction():
                if definition_changed:
                    cur = await conn.execute(
                        """
                        UPDATE tools
                           SET name=%s, description=%s, type=%s, config=%s, input_schema=%s,
                               timeout_seconds=%s, retry=%s, consequential=%s, approval_required=%s,
                               enabled=%s, version=version+1, updated_at=now()
                         WHERE tool_id=%s
                        RETURNING *
                        """,
                        (
                            name, description, type, Jsonb(config), Jsonb(input_schema), timeout_seconds,
                            Jsonb(retry) if retry is not None else None, consequential, approval_required, enabled, tool_id,
                        ),
                    )
                    row = await cur.fetchone()
                    if row is None:
                        raise ToolNotFoundError(f"工具不存在: {tool_id}")
                    await conn.execute(
                        """
                        INSERT INTO platform_tool_versions
                          (tool_id, version, name, description, type, config, input_schema, timeout_seconds, retry,
                           consequential, approval_required, created_by)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, '')
                        """,
                        (
                            tool_id, int(row["version"]), name, description, type, Jsonb(config), Jsonb(input_schema),
                            timeout_seconds, Jsonb(retry) if retry is not None else None, consequential, approval_required,
                        ),
                    )
                else:
                    cur = await conn.execute(
                        "UPDATE tools SET enabled=%s, updated_at=now() WHERE tool_id=%s RETURNING *",
                        (enabled, tool_id),
                    )
                    row = await cur.fetchone()
        if row is None:
            raise ToolNotFoundError(f"工具不存在: {tool_id}")
        return self._tool(dict(row))

    async def get_tool_version(self, tool_id: str, version: int | None = None) -> dict[str, Any] | None:
        if version is None:
            tool = await self.get_tool(tool_id)
            if tool is None:
                return None
            version = int(tool.get("version") or 1)
        row = await self._db.fetch_one(
            "SELECT * FROM platform_tool_versions WHERE tool_id=%s AND version=%s", (tool_id, version)
        )
        if row is None:
            return None
        return {
            "id": row["tool_id"],
            "tool_id": row["tool_id"],
            "version": int(row["version"]),
            "name": row.get("name") or "",
            "description": row.get("description") or "",
            "type": row.get("type") or "builtin",
            "config": row.get("config") or {},
            "input_schema": row.get("input_schema") or {},
            "timeout_seconds": row.get("timeout_seconds"),
            "retry": row.get("retry"),
            "consequential": bool(row.get("consequential")),
            "approval_required": bool(row.get("approval_required")),
            "created_by": row.get("created_by") or "",
            "created_at": to_iso(row.get("created_at")),
        }

    async def list_tool_versions(self, tool_id: str) -> list[dict[str, Any]]:
        rows = await self._db.fetch_all(
            "SELECT * FROM platform_tool_versions WHERE tool_id=%s ORDER BY version DESC LIMIT 100", (tool_id,)
        )
        out: list[dict[str, Any]] = []
        for r in rows:
            out.append(
                {
                    "tool_id": r["tool_id"],
                    "version": int(r["version"]),
                    "name": r.get("name") or "",
                    "description": r.get("description") or "",
                    "type": r.get("type") or "builtin",
                    "timeout_seconds": r.get("timeout_seconds"),
                    "consequential": bool(r.get("consequential")),
                    "approval_required": bool(r.get("approval_required")),
                    "created_by": r.get("created_by") or "",
                    "created_at": to_iso(r.get("created_at")),
                }
            )
        return out

    async def delete_tool(self, tool_id: str) -> bool:
        row = await self._db.fetch_one("DELETE FROM tools WHERE tool_id=%s RETURNING tool_id", (tool_id,))
        return row is not None


    # ---------------------------------------------------------------- knowledge
    @staticmethod
    def _collection(row: dict[str, Any]) -> dict[str, Any]:
        return {
            "collection_id": row["collection_id"],
            "name": row["name"],
            "description": row.get("description") or "",
            "metadata": row.get("metadata") or {},
            "created_at": to_iso(row.get("created_at")),
            "updated_at": to_iso(row.get("updated_at")),
        }

    @staticmethod
    def _document(row: dict[str, Any]) -> dict[str, Any]:
        return {
            "document_id": row["document_id"],
            "collection_id": row["collection_id"],
            "title": row.get("title") or "",
            "content": row.get("content") or "",
            "metadata": row.get("metadata") or {},
            "chunk_count": int(row.get("chunk_count") or 0),
            "created_at": to_iso(row.get("created_at")),
        }

    async def list_knowledge_collections(self) -> list[dict[str, Any]]:
        rows = await self._db.fetch_all(
            """
            SELECT c.*, (SELECT count(*) FROM knowledge_documents d WHERE d.collection_id=c.collection_id) AS doc_count
              FROM knowledge_collections c ORDER BY c.created_at DESC LIMIT 200
            """
        )
        out = []
        for r in rows:
            item = self._collection(r)
            item["document_count"] = int(r.get("doc_count") or 0)
            out.append(item)
        return out

    async def get_knowledge_collection(self, collection_id: str) -> dict[str, Any] | None:
        row = await self._db.fetch_one("SELECT * FROM knowledge_collections WHERE collection_id=%s", (collection_id,))
        return self._collection(row) if row else None

    async def create_knowledge_collection(
        self, *, collection_id: str, name: str, description: str, metadata: dict[str, Any]
    ) -> dict[str, Any]:
        row = await self._db.fetch_one(
            """
            INSERT INTO knowledge_collections(collection_id, name, description, metadata)
            VALUES (%s, %s, %s, %s) RETURNING *
            """,
            (collection_id, name, description, Jsonb(metadata)),
        )
        if row is None:
            raise KnowledgeNotFoundError(f"创建知识库集合失败: {collection_id}")
        return self._collection(row)

    async def delete_knowledge_collection(self, collection_id: str) -> bool:
        row = await self._db.fetch_one(
            "DELETE FROM knowledge_collections WHERE collection_id=%s RETURNING collection_id", (collection_id,)
        )
        return row is not None

    async def add_knowledge_document(
        self,
        *,
        document_id: str,
        collection_id: str,
        title: str,
        content: str,
        metadata: dict[str, Any],
        chunks: list[dict[str, Any]],
    ) -> dict[str, Any]:
        async with self._db.connection() as conn:
            async with conn.transaction():
                doc_row = await (
                    await conn.execute(
                        """
                        INSERT INTO knowledge_documents(document_id, collection_id, title, content, metadata)
                        VALUES (%s, %s, %s, %s, %s) RETURNING *
                        """,
                        (document_id, collection_id, title, content, Jsonb(metadata)),
                    )
                ).fetchone()
                for chunk in chunks:
                    await conn.execute(
                        """
                        INSERT INTO knowledge_chunks(chunk_id, document_id, collection_id, chunk_index, content, embedding, embedding_dims, metadata)
                        VALUES (%s, %s, %s, %s, %s, %s::vector, %s, %s)
                        """,
                        (
                            chunk["chunk_id"],
                            chunk["document_id"],
                            chunk["collection_id"],
                            chunk["chunk_index"],
                            chunk["content"],
                            chunk["embedding"],
                            int(chunk.get("embedding_dims") or 64),
                            Jsonb(chunk.get("metadata") or {}),
                        ),
                    )
        if doc_row is None:
            raise KnowledgeNotFoundError(f"写入知识文档失败: {document_id}")
        out = self._document(dict(doc_row))
        out["chunk_count"] = len(chunks)
        return out

    async def list_knowledge_documents(self, collection_id: str) -> list[dict[str, Any]]:
        rows = await self._db.fetch_all(
            """
            SELECT d.*, (SELECT count(*) FROM knowledge_chunks c WHERE c.document_id=d.document_id) AS chunk_count
              FROM knowledge_documents d WHERE d.collection_id=%s ORDER BY d.created_at DESC LIMIT 200
            """,
            (collection_id,),
        )
        return [self._document(r) for r in rows]

    async def get_knowledge_document(self, document_id: str) -> dict[str, Any] | None:
        row = await self._db.fetch_one("SELECT * FROM knowledge_documents WHERE document_id=%s", (document_id,))
        return self._document(row) if row else None

    async def list_knowledge_chunks(self, document_id: str) -> list[dict[str, Any]]:
        rows = await self._db.fetch_all(
            """
            SELECT chunk_id, document_id, collection_id, chunk_index, content, metadata, created_at
              FROM knowledge_chunks WHERE document_id=%s ORDER BY chunk_index ASC
            """,
            (document_id,),
        )
        return [
            {
                "chunk_id": r["chunk_id"],
                "document_id": r["document_id"],
                "collection_id": r["collection_id"],
                "chunk_index": int(r.get("chunk_index") or 0),
                "content": r.get("content") or "",
                "metadata": r.get("metadata") or {},
                "created_at": to_iso(r.get("created_at")),
            }
            for r in rows
        ]

    async def delete_knowledge_document(self, document_id: str) -> bool:
        row = await self._db.fetch_one(
            "DELETE FROM knowledge_documents WHERE document_id=%s RETURNING document_id", (document_id,)
        )
        return row is not None

    async def search_knowledge_chunks(
        self, *, collection_id: str, query_vector: str, embedding_dims: int, top_k: int, min_score: float
    ) -> list[dict[str, Any]]:
        rows = await self._db.fetch_all(
            """
            SELECT c.chunk_id, c.document_id, c.collection_id, c.content, c.metadata,
                   d.title AS document_title,
                   1 - (c.embedding <=> %s::vector) AS score
              FROM knowledge_chunks c
              JOIN knowledge_documents d ON d.document_id = c.document_id
             WHERE c.collection_id = %s AND c.embedding_dims = %s
               AND 1 - (c.embedding <=> %s::vector) >= %s
             ORDER BY c.embedding <=> %s::vector
             LIMIT %s
            """,
            (query_vector, collection_id, embedding_dims, query_vector, min_score, query_vector, top_k),
        )
        return [
            {
                "chunk_id": r["chunk_id"],
                "document_id": r["document_id"],
                "collection_id": r["collection_id"],
                "content": r.get("content") or "",
                "metadata": r.get("metadata") or {},
                "source": r.get("document_title") or r["document_id"],
                "score": round(float(r.get("score") or 0.0), 6),
            }
            for r in rows
        ]


    # ---------------------------------------------------------------- mcp servers
    @staticmethod
    def _mcp(row: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": row["server_id"],
            "server_id": row["server_id"],
            "name": row.get("name") or "",
            "description": row.get("description") or "",
            "transport": row.get("transport") or "http",
            "url": row.get("url") or "",
            "command": row.get("command") or "",
            "args": row.get("args") or [],
            "auth_ref": row.get("auth_ref") or "",
            "tools_allowlist": row.get("tools_allowlist") or [],
            "enabled": bool(row.get("enabled", True)),
            "version": int(row.get("version") or 1),
            "status": row.get("status") or "active",
            "created_by": row.get("created_by") or "",
            "created_at": to_iso(row.get("created_at")),
            "updated_at": to_iso(row.get("updated_at")),
        }

    async def list_mcp_servers(self, *, include_disabled: bool = False) -> list[dict[str, Any]]:
        sql = "SELECT * FROM mcp_servers"
        if not include_disabled:
            sql += " WHERE enabled = TRUE"
        sql += " ORDER BY server_id LIMIT 200"
        return [self._mcp(r) for r in await self._db.fetch_all(sql)]

    async def get_mcp_server(self, server_id: str) -> dict[str, Any] | None:
        row = await self._db.fetch_one("SELECT * FROM mcp_servers WHERE server_id=%s", (server_id,))
        return self._mcp(row) if row else None

    async def create_mcp_server(
        self, *, server_id: str, name: str, description: str, transport: str, url: str, command: str,
        args: list[str], auth_ref: str, tools_allowlist: list[str], enabled: bool, created_by: str,
    ) -> dict[str, Any] | None:
        row = await self._db.fetch_one(
            """
            INSERT INTO mcp_servers(server_id, name, description, transport, url, command, args, auth_ref, tools_allowlist, enabled, created_by)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (server_id) DO NOTHING RETURNING *
            """,
            (server_id, name, description, transport, url, command, Jsonb(args), auth_ref, Jsonb(tools_allowlist), enabled, created_by),
        )
        return self._mcp(row) if row else None

    async def update_mcp_server(
        self, server_id: str, *, name: str, description: str, transport: str, url: str, command: str,
        args: list[str], auth_ref: str, tools_allowlist: list[str], enabled: bool,
    ) -> dict[str, Any]:
        row = await self._db.fetch_one(
            """
            UPDATE mcp_servers SET name=%s, description=%s, transport=%s, url=%s, command=%s,
                   args=%s, auth_ref=%s, tools_allowlist=%s, enabled=%s, updated_at=now()
             WHERE server_id=%s RETURNING *
            """,
            (name, description, transport, url, command, Jsonb(args), auth_ref, Jsonb(tools_allowlist), enabled, server_id),
        )
        if row is None:
            raise ResourceNotFoundError(f"MCP 服务器不存在: {server_id}")
        return self._mcp(row)

    async def delete_mcp_server(self, server_id: str) -> bool:
        row = await self._db.fetch_one("DELETE FROM mcp_servers WHERE server_id=%s RETURNING server_id", (server_id,))
        return row is not None

    # ---------------------------------------------------------------- skills
    @staticmethod
    def _skill(row: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": row["skill_id"],
            "skill_id": row["skill_id"],
            "name": row.get("name") or "",
            "description": row.get("description") or "",
            "mode": row.get("mode") or "llm",
            "prompt": row.get("prompt") or "",
            "script": row.get("script") or "",
            "input_schema": row.get("input_schema") or {},
            "output_contract": row.get("output_contract") or {},
            "enabled": bool(row.get("enabled", True)),
            "version": int(row.get("version") or 1),
            "status": row.get("status") or "active",
            "created_by": row.get("created_by") or "",
            "created_at": to_iso(row.get("created_at")),
            "updated_at": to_iso(row.get("updated_at")),
        }

    async def list_skills(self, *, include_disabled: bool = False) -> list[dict[str, Any]]:
        sql = "SELECT * FROM skills"
        if not include_disabled:
            sql += " WHERE enabled = TRUE"
        sql += " ORDER BY skill_id LIMIT 200"
        return [self._skill(r) for r in await self._db.fetch_all(sql)]

    async def get_skill(self, skill_id: str) -> dict[str, Any] | None:
        row = await self._db.fetch_one("SELECT * FROM skills WHERE skill_id=%s", (skill_id,))
        return self._skill(row) if row else None

    async def create_skill(
        self, *, skill_id: str, name: str, description: str, mode: str, prompt: str, script: str,
        input_schema: dict[str, Any], output_contract: dict[str, Any], enabled: bool, created_by: str,
    ) -> dict[str, Any] | None:
        row = await self._db.fetch_one(
            """
            INSERT INTO skills(skill_id, name, description, mode, prompt, script, input_schema, output_contract, enabled, created_by)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (skill_id) DO NOTHING RETURNING *
            """,
            (skill_id, name, description, mode, prompt, script, Jsonb(input_schema), Jsonb(output_contract), enabled, created_by),
        )
        return self._skill(row) if row else None

    async def update_skill(
        self, skill_id: str, *, name: str, description: str, mode: str, prompt: str, script: str,
        input_schema: dict[str, Any], output_contract: dict[str, Any], enabled: bool,
    ) -> dict[str, Any]:
        row = await self._db.fetch_one(
            """
            UPDATE skills SET name=%s, description=%s, mode=%s, prompt=%s, script=%s,
                   input_schema=%s, output_contract=%s, enabled=%s, updated_at=now()
             WHERE skill_id=%s RETURNING *
            """,
            (name, description, mode, prompt, script, Jsonb(input_schema), Jsonb(output_contract), enabled, skill_id),
        )
        if row is None:
            raise ResourceNotFoundError(f"技能不存在: {skill_id}")
        return self._skill(row)

    async def delete_skill(self, skill_id: str) -> bool:
        row = await self._db.fetch_one("DELETE FROM skills WHERE skill_id=%s RETURNING skill_id", (skill_id,))
        return row is not None
