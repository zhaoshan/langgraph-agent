#!/usr/bin/env python3
"""为示例 Agent（examples/agent-spec.example.json）导入演示知识库。

幂等：创建固定 id 的 help_center 集合并导入 examples/demo-data/help_center/*.md；
已存在的集合/文档默认跳过。`--reset` 会删除并重建集合后重新向量化。

运行：
    cd langgraph-agent-server && .venv/bin/python scripts/seed_demo_resources.py [--reset]
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

SERVER_DIR = Path(__file__).resolve().parents[1]
ROOT = SERVER_DIR.parent
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

DOCS_DIR = ROOT / "examples" / "demo-data" / "help_center"
COLLECTION_ID = "help_center"
COLLECTION_NAME = "帮助中心知识库"
COLLECTION_DESC = "示例 Agent 演示知识库（提前结清、退款政策、账户订单、人工服务）"


def _title_of(path: Path) -> str:
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return path.stem


async def main(reset: bool = False) -> int:
    from app.config import get_settings
    from app.contexts.assets.application.knowledge_service import KnowledgeService
    from app.contexts.assets.infrastructure.embeddings import build_embedding_provider
    from app.contexts.assets.infrastructure.repository import AssetsRepository
    from app.contexts.platform.infrastructure.repository import PlatformRepository
    from app.databases.pg import PgDatabase

    settings = get_settings()
    db = PgDatabase(settings.database_url)
    await db.open()
    try:
        assets_repo = AssetsRepository(db)
        await assets_repo.ensure_schema()
        platform_repo = PlatformRepository(db)
        await platform_repo.ensure_schema()
        embedding_model = await platform_repo.get_embedding_model()
        embedding = build_embedding_provider(settings, embedding_model)
        knowledge = KnowledgeService(repo=assets_repo, embedding=embedding)

        existing = await assets_repo.get_knowledge_collection(COLLECTION_ID)
        if existing and reset:
            await knowledge.delete_collection(COLLECTION_ID)
            existing = None
        if not existing:
            await knowledge.create_collection(
                collection_id=COLLECTION_ID,
                name=COLLECTION_NAME,
                description=COLLECTION_DESC,
                metadata={"demo": True, "source": "examples/demo-data/help_center"},
            )
            print(f"created collection: {COLLECTION_ID}")

        docs = await knowledge.list_documents(COLLECTION_ID)
        existing_titles = {str(d.get("title") or "") for d in docs}
        added = 0
        for path in sorted(DOCS_DIR.glob("*.md")):
            title = _title_of(path)
            if title in existing_titles:
                continue
            content = path.read_text(encoding="utf-8")
            doc = await knowledge.add_document(COLLECTION_ID, title=title, content=content, metadata={"source": path.name})
            added += 1
            print(f"  + {title} (chunks={doc.get('chunk_count', '?')})")
        total = len(await knowledge.list_documents(COLLECTION_ID))
        print(f"done: collection={COLLECTION_ID} added={added} total_docs={total} embedding_dims={getattr(embedding, 'dims', '?')}")
        return 0
    finally:
        await db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="删除并重建 help_center 集合后重新导入")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(main(reset=args.reset)))
