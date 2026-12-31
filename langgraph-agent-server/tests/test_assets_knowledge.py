"""Assets 知识库 API 测试（真实 Postgres + pgvector）。"""

from __future__ import annotations

import httpx

from tests.conftest import requires_postgres

pytestmark = requires_postgres


async def test_knowledge_collection_document_search__AC_P3B_01(api_client: httpx.AsyncClient) -> None:
    created = await api_client.post(
        "/api/v1/knowledge/collections",
        json={"name": "帮助中心测试", "description": "phase3b verify", "metadata": {"env": "test"}},
    )
    assert created.status_code == 201, created.text
    col = created.json()
    cid = col["collection_id"]
    assert cid.startswith("kcol_")
    assert created.headers.get("location") == f"/api/v1/knowledge/collections/{cid}"
    try:
        # 空集合检索 -> []
        empty = await api_client.post(f"/api/v1/knowledge/collections/{cid}/search", json={"query": "提前结清"})
        assert empty.status_code == 200 and empty.json()["results"] == []

        doc = await api_client.post(
            f"/api/v1/knowledge/collections/{cid}/documents",
            json={
                "title": "提前结清指南",
                "content": "提前结清办理流程：请在官方 APP 提交提前结清申请，并以系统显示的结清金额为准。",
                "metadata": {"source": "unit-test"},
            },
        )
        assert doc.status_code == 201, doc.text
        doc_body = doc.json()
        assert doc_body["document_id"].startswith("kdoc_")
        assert doc_body["chunk_count"] >= 1

        docs = (await api_client.get(f"/api/v1/knowledge/collections/{cid}/documents")).json()["documents"]
        assert len(docs) == 1 and docs[0]["title"] == "提前结清指南"

        res = await api_client.post(
            f"/api/v1/knowledge/collections/{cid}/search",
            json={"query": "提前结清怎么办理", "top_k": 3, "min_score": 0.05},
        )
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["total"] >= 1
        top = body["results"][0]
        assert "提前结清" in top["content"]
        assert top["source"] == "提前结清指南"
        assert top["score"] > 0
        assert "keyword_score" in top

        # 不存在的集合/文档 & 校验错误
        missing = await api_client.post("/api/v1/knowledge/collections/kcol_missing/search", json={"query": "x"})
        assert missing.status_code == 404 and missing.json()["code"] == "KNOWLEDGE_NOT_FOUND"
        missing_col = await api_client.get("/api/v1/knowledge/collections/kcol_missing")
        assert missing_col.status_code == 404
        empty_doc = await api_client.post(f"/api/v1/knowledge/collections/{cid}/documents", json={"title": "empty", "content": ""})
        assert empty_doc.status_code == 422

        # 删除文档/集合
        d = await api_client.delete(f"/api/v1/knowledge/documents/{doc_body['document_id']}")
        assert d.status_code == 204
        assert (await api_client.delete(f"/api/v1/knowledge/documents/{doc_body['document_id']}")).status_code == 404
        await api_client.delete(f"/api/v1/knowledge/collections/{cid}")
        assert (await api_client.get(f"/api/v1/knowledge/collections/{cid}")).status_code == 404
    finally:
        await api_client.delete(f"/api/v1/knowledge/collections/{cid}")
