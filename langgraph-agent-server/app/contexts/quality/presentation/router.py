"""Quality（评测预留）API：datasets/items 可管理；experiments/evaluators 入口预留（阶段 5 runner）。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request

from app.contexts.quality.presentation.schemas import AddItemRequest, CreateDatasetRequest, CreateExperimentRequest
from app.shared.authz import AuthContext, require

router = APIRouter(prefix="/api/v1/eval", tags=["quality"])


def _svc(request: Request) -> Any:
    return request.app.state.container.eval_service


@router.get("/status")
async def eval_status(request: Request, _: AuthContext = Depends(require("eval:read"))) -> dict[str, Any]:
    return await _svc(request).status()


@router.get("/datasets")
async def list_datasets(
    request: Request, agent_id: str | None = Query(default=None), _: AuthContext = Depends(require("eval:read"))
) -> dict[str, Any]:
    return {"datasets": await _svc(request).list_datasets(agent_id)}


@router.post("/datasets", status_code=201)
async def create_dataset(
    body: CreateDatasetRequest, request: Request, auth: AuthContext = Depends(require("eval:write"))
) -> dict[str, Any]:
    return await _svc(request).create_dataset(
        agent_id=body.agent_id, name=body.name, description=body.description, schema=body.schema_, created_by=auth.user_id
    )


@router.get("/datasets/{dataset_id}")
async def get_dataset(dataset_id: str, request: Request, _: AuthContext = Depends(require("eval:read"))) -> dict[str, Any]:
    return await _svc(request).get_dataset(dataset_id)


@router.post("/datasets/{dataset_id}/items", status_code=201)
async def add_item(
    dataset_id: str, body: AddItemRequest, request: Request, _: AuthContext = Depends(require("eval:write"))
) -> dict[str, Any]:
    return await _svc(request).add_item(
        dataset_id,
        input=body.input,
        expected_output=body.expected_output,
        metadata=body.metadata,
        source_trace_id=body.source_trace_id,
    )


@router.get("/datasets/{dataset_id}/items")
async def list_items(dataset_id: str, request: Request, _: AuthContext = Depends(require("eval:read"))) -> dict[str, Any]:
    return {"dataset_id": dataset_id, "items": await _svc(request).list_items(dataset_id)}


@router.get("/evaluators")
async def list_evaluators(request: Request, _: AuthContext = Depends(require("eval:read"))) -> dict[str, Any]:
    return {"evaluators": await _svc(request).list_evaluators()}


@router.get("/experiments")
async def list_experiments(
    request: Request, agent_id: str | None = Query(default=None), _: AuthContext = Depends(require("eval:read"))
) -> dict[str, Any]:
    return {"experiments": await _svc(request).list_experiments(agent_id)}


@router.post("/experiments", status_code=201)
async def create_experiment(
    body: CreateExperimentRequest, request: Request, _: AuthContext = Depends(require("eval:write"))
) -> dict[str, Any]:
    return await _svc(request).create_experiment(**body.model_dump())
