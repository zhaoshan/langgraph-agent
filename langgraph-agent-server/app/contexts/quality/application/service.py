"""Quality 应用服务（阶段 2 预留：数据集/条目可管理；实验 runner/评分器在阶段 5 实现）。"""

from __future__ import annotations

from typing import Any

from app.contexts.quality.domain.errors import DatasetNotFoundError, EvalNotAvailableError
from app.shared.clock import utc_now_iso
from app.shared.ids import new_id


class EvalService:
    def __init__(self, *, repo: Any) -> None:
        self._repo = repo

    async def list_datasets(self, agent_id: str | None = None) -> list[dict[str, Any]]:
        return await self._repo.list_datasets(agent_id)

    async def create_dataset(
        self, *, agent_id: str = "", name: str, description: str = "", schema: dict[str, Any] | None = None, created_by: str = ""
    ) -> dict[str, Any]:
        ds = await self._repo.create_dataset(
            dataset_id=new_id("dset"), agent_id=agent_id, name=name, description=description, schema=schema or {}, created_by=created_by
        )
        return ds

    async def get_dataset(self, dataset_id: str) -> dict[str, Any]:
        ds = await self._repo.get_dataset(dataset_id)
        if ds is None:
            raise DatasetNotFoundError(f"数据集不存在: {dataset_id}")
        return ds

    async def add_item(
        self,
        dataset_id: str,
        *,
        input: Any,
        expected_output: Any = None,
        metadata: dict[str, Any] | None = None,
        source_trace_id: str = "",
    ) -> dict[str, Any]:
        await self.get_dataset(dataset_id)
        return await self._repo.add_item(
            item_id=new_id("item"),
            dataset_id=dataset_id,
            input=input,
            expected_output=expected_output,
            metadata=metadata or {},
            source_trace_id=source_trace_id,
        )

    async def list_items(self, dataset_id: str) -> list[dict[str, Any]]:
        await self.get_dataset(dataset_id)
        return await self._repo.list_items(dataset_id)

    async def list_evaluators(self) -> list[dict[str, Any]]:
        return await self._repo.list_evaluators()

    async def list_experiments(self, agent_id: str | None = None) -> list[dict[str, Any]]:
        return await self._repo.list_experiments(agent_id)

    async def create_experiment(self, **_: Any) -> dict[str, Any]:
        raise EvalNotAvailableError("评测实验 runner/评分器在阶段 5 实现（当前仅预留数据模型与入口）")

    async def status(self) -> dict[str, Any]:
        return {
            "reserved": True,
            "phase": 5,
            "runner_available": False,
            "datasets": len(await self._repo.list_datasets(None)),
            "experiments": len(await self._repo.list_experiments(None)),
            "isolation": {"source": "eval", "channel": "eval"},
            "generated_at": utc_now_iso(),
        }
