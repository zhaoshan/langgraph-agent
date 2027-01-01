"""AgentSpec（`agent-spec.json`，schema_version=1.0）领域模型。

设计原则：
- 全字段可选/有默认值、`extra="allow"`（向后兼容新字段与未消费字段）。
- 只做结构校验；图结构/引用/表达式校验在 validation.py（返回结构化 findings）。
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class _Base(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)


class AgentInfo(_Base):
    id: str
    name: str = ""
    description: str = ""
    tags: list[str] = Field(default_factory=list)
    default_language: str = "zh-CN"


class ModelConfig(_Base):
    provider: str = "openai"
    name: str = "gpt-4.1-mini"
    temperature: float = 0.2
    max_tokens: int | None = 2048
    base_url: str = ""
    secret_ref: str = ""
    fallbacks: list[dict[str, Any]] = Field(default_factory=list)


class PromptDef(_Base):
    id: str | None = None
    name: str = ""
    template: str = ""
    variables: list[str] = Field(default_factory=list)
    version: str | None = None
    notes: str = ""


class ChannelDef(_Base):
    name: str
    type: str = "string"
    reducer: str = ""
    default: Any = None
    description: str = ""


class ContextFieldDef(_Base):
    name: str
    type: str = "string"
    default: Any = None


class ContextSchemaDef(_Base):
    fields: list[ContextFieldDef] = Field(default_factory=list)


class StateDef(_Base):
    channels: list[ChannelDef] = Field(default_factory=list)
    context_schema: ContextSchemaDef = Field(default_factory=ContextSchemaDef)
    input_schema: dict[str, Any] = Field(default_factory=dict)
    output_schema: dict[str, Any] = Field(default_factory=dict)


class BranchDef(_Base):
    when: str = ""
    to: str = ""
    priority: int = 0


class EdgeDef(_Base):
    from_: str = Field(alias="from")
    to: str | list[BranchDef] | None = None
    when: str = ""
    default: str | None = None


class NodeDef(_Base):
    id: str
    type: str
    title: str = ""
    description: str = ""
    model: str | None = None
    prompt: str | None = None
    tools: list[str] = Field(default_factory=list)
    middleware: list[str] = Field(default_factory=list)
    rules: list[BranchDef] = Field(default_factory=list)
    default: str | None = None
    mode: str | None = None
    kind: str = "approve"
    prompt_template: str = ""
    payload_from: str = ""
    response_schema: dict[str, Any] | None = None
    timeout_seconds: float | None = None
    on_timeout: str | None = None
    template: str = ""
    ref: str | None = None
    state_mode: str = "shared"
    max_iterations: int | None = None
    cases: list[BranchDef] = Field(default_factory=list)
    expr: str = ""
    queue: str = "default"
    reason: str = ""
    message: str = ""
    retrievers: list[str] = Field(default_factory=list)
    query_from: str = "last_user_message"
    top_k: int | None = None
    min_score: float | None = None
    retry_policy: dict[str, Any] | None = None
    timeout: float | None = None
    cache_policy: dict[str, Any] | None = None
    result_channel: str | None = None
    tags: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    # Deep Agent 节点配置（阶段 3D；全部可选，默认安全）
    subagents: list[dict[str, Any]] = Field(default_factory=list)
    backend: Any = "state"
    permissions: list[dict[str, Any]] = Field(default_factory=list)
    skills: list[Any] = Field(default_factory=list)
    memory: list[Any] = Field(default_factory=list)
    planning: Any = True
    interrupt_on: Any = Field(default_factory=dict)
    rubric: dict[str, Any] | None = None


class GraphDef(_Base):
    entry: str = ""
    recursion_limit: int | None = None
    nodes: list[NodeDef] = Field(default_factory=list)
    edges: list[EdgeDef] = Field(default_factory=list)


class SubgraphDef(_Base):
    id: str
    graph: GraphDef


class ToolDef(_Base):
    id: str
    name: str = ""
    description: str = ""
    type: str = "builtin"
    config: dict[str, Any] = Field(default_factory=dict)
    input_schema: dict[str, Any] = Field(default_factory=dict)
    input_fields: list[dict[str, Any]] = Field(default_factory=list)
    timeout_seconds: float | None = None
    retry: dict[str, Any] | None = None
    consequential: bool = False
    approval_required: bool = False


class RetrieverDef(_Base):
    id: str
    name: str = ""
    title: str = ""
    description: str = ""
    type: str = "vector"
    config: dict[str, Any] = Field(default_factory=dict)
    top_k: int = 5
    min_score: float = 0.0
    rerank: bool = False
    global_: bool = Field(default=False, alias="global")
    status: str = "active"


class MiddlewareDef(_Base):
    type: str
    enabled: bool = True
    model: str | None = None


class MemoryDef(_Base):
    checkpointer: dict[str, Any] = Field(default_factory=dict)
    store: dict[str, Any] = Field(default_factory=dict)
    long_term: list[dict[str, Any]] = Field(default_factory=list)
    ttl_days: int | None = None


class InterruptsDef(_Base):
    default_timeout_seconds: float | None = None
    on_timeout: str | None = None


class RuntimeDef(_Base):
    durability: str = "async"
    recursion_limit: int | None = None
    run_timeout_seconds: float = 120.0
    max_concurrency: int = 4
    tags: list[str] = Field(default_factory=list)


class EvaluationDef(_Base):
    dataset_ids: list[str] = Field(default_factory=list)
    gate: dict[str, Any] = Field(default_factory=dict)


class AgentSpec(_Base):
    schema_version: str = "1.0"
    agent: AgentInfo
    models: dict[str, ModelConfig] = Field(default_factory=dict)
    prompts: dict[str, PromptDef] = Field(default_factory=dict)
    state: StateDef = Field(default_factory=StateDef)
    graph: GraphDef = Field(default_factory=GraphDef)
    tools: list[ToolDef] = Field(default_factory=list)
    mcp_servers: list[dict[str, Any]] = Field(default_factory=list)
    retrievers: list[RetrieverDef] = Field(default_factory=list)
    middleware: list[MiddlewareDef] = Field(default_factory=list)
    memory: MemoryDef = Field(default_factory=MemoryDef)
    interrupts: InterruptsDef = Field(default_factory=InterruptsDef)
    guardrails: dict[str, Any] = Field(default_factory=dict)
    subgraphs: list[SubgraphDef] = Field(default_factory=list)
    runtime: RuntimeDef = Field(default_factory=RuntimeDef)
    evaluation: EvaluationDef = Field(default_factory=EvaluationDef)
    deployment: dict[str, Any] = Field(default_factory=dict)
    metadata: dict[str, Any] = Field(default_factory=dict)

    def effective_recursion_limit(self) -> int | None:
        return self.graph.recursion_limit or self.runtime.recursion_limit or None

    def tool_map(self) -> dict[str, ToolDef]:
        return {t.id: t for t in self.tools}

    def retriever_map(self) -> dict[str, RetrieverDef]:
        return {r.id: r for r in self.retrievers}

    def subgraph_map(self) -> dict[str, SubgraphDef]:
        return {s.id: s for s in self.subgraphs}

    def node_map(self) -> dict[str, NodeDef]:
        return {n.id: n for n in self.graph.nodes}
