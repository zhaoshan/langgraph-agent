"""Compilation 应用层端口（Protocol）：domain/application 不依赖框架。"""

from __future__ import annotations

from typing import Any, Protocol

from app.contexts.compilation.application.dto import GraphBuildResult
from app.contexts.compilation.domain.spec import AgentSpec, ModelConfig, RetrieverDef, ToolDef


class ModelFactoryPort(Protocol):
    def create(self, model_name: str, cfg: ModelConfig) -> Any: ...


class ToolRunnerPort(Protocol):
    async def invoke(self, tool: ToolDef, args: dict[str, Any], *, state: dict[str, Any]) -> Any: ...


class RetrieverPort(Protocol):
    async def search(
        self, retriever: RetrieverDef, query: str, *, fusion: dict[str, Any] | None = None
    ) -> list[dict[str, Any]]: ...


class SpecGraphBuilderPort(Protocol):
    def build(
        self,
        spec: AgentSpec,
        *,
        model_factory: ModelFactoryPort,
        tool_runner: ToolRunnerPort,
        retriever_port: RetrieverPort,
        checkpointer: Any = None,
        store: Any = None,
    ) -> GraphBuildResult: ...
