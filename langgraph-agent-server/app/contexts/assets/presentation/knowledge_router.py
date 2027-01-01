"""Assets 知识库 API（/api/v1/knowledge）：集合/文档导入/检索。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request, Response

from app.contexts.assets.presentation.schemas import AddDocumentRequest, CreateCollectionRequest, SearchKnowledgeRequest
from app.shared.authz import AuthContext, require

router = APIRouter(prefix="/api/v1/knowledge", tags=["assets"])


def _svc(request: Request) -> Any:
    return request.app.state.container.knowledge


@router.get("/collections", summary="列出知识库集合")
async def list_collections(request: Request, _: AuthContext = Depends(require("tool:read"))) -> dict[str, Any]:
    return {"collections": await _svc(request).list_collections()}


@router.post("/collections", status_code=201, summary="创建知识库集合")
async def create_collection(
    body: CreateCollectionRequest, request: Request, response: Response, _: AuthContext = Depends(require("tool:manage"))
) -> dict[str, Any]:
    created = await _svc(request).create_collection(
        name=body.name,
        description=body.description,
        metadata=body.metadata,
        collection_id=body.collection_id,
    )
    response.headers["Location"] = f"/api/v1/knowledge/collections/{created['collection_id']}"
    return created


@router.get("/collections/{collection_id}", summary="查看知识库集合")
async def get_collection(
    collection_id: str, request: Request, _: AuthContext = Depends(require("tool:read"))
) -> dict[str, Any]:
    return await _svc(request).get_collection(collection_id)


@router.delete("/collections/{collection_id}", status_code=204, summary="删除知识库集合")
async def delete_collection(
    collection_id: str, request: Request, _: AuthContext = Depends(require("tool:manage"))
) -> Response:
    await _svc(request).delete_collection(collection_id)
    return Response(status_code=204)


@router.post("/collections/{collection_id}/documents", status_code=201, summary="导入知识文档（切片 + 嵌入）")
async def add_document(
    collection_id: str, body: AddDocumentRequest, request: Request, _: AuthContext = Depends(require("tool:manage"))
) -> dict[str, Any]:
    return await _svc(request).add_document(collection_id, title=body.title, content=body.content, metadata=body.metadata)


@router.get("/collections/{collection_id}/documents", summary="列出知识文档")
async def list_documents(
    collection_id: str, request: Request, _: AuthContext = Depends(require("tool:read"))
) -> dict[str, Any]:
    return {"documents": await _svc(request).list_documents(collection_id)}


@router.get("/documents/{document_id}/chunks", summary="查看知识文档切片")
async def list_document_chunks(
    document_id: str, request: Request, _: AuthContext = Depends(require("tool:read"))
) -> dict[str, Any]:
    chunks = await _svc(request).list_document_chunks(document_id)
    return {"document_id": document_id, "chunks": chunks, "total": len(chunks)}


@router.delete("/documents/{document_id}", status_code=204, summary="删除知识文档")
async def delete_document(
    document_id: str, request: Request, _: AuthContext = Depends(require("tool:manage"))
) -> Response:
    await _svc(request).delete_document(document_id)
    return Response(status_code=204)


@router.post("/collections/{collection_id}/search", summary="检索知识库切片")
async def search_collection(
    collection_id: str, body: SearchKnowledgeRequest, request: Request, _: AuthContext = Depends(require("tool:read"))
) -> dict[str, Any]:
    results = await _svc(request).search(collection_id, query=body.query, top_k=body.top_k, min_score=body.min_score)
    return {"results": results, "total": len(results)}
