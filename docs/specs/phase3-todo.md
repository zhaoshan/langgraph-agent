# 阶段 3 后续待办（Checkpointer / 大数据 / 能力补齐）

> 创建时间：2026-12-31。汇总阶段 3 完成后的已知限制、缺口与建议处理方式，作为后续 3F / 阶段 6 / 阶段 7 的输入。
> 相关规格：`docs/specs/phase3a-tools.md`、`phase3b-retrieval-memory.md`、`phase3c-mcp-skills.md`、`phase3d-deep-agent.md`、`phase3e-web.md`。

## 1. Checkpointer 写入与大数据量治理

### 1.1 现状（写入链路）

- runtime `bootstrap.py` 在 `CHECKPOINTER_SCHEMA`（默认 `lg_checkpoints`）创建 `AsyncPostgresSaver` 并 `setup()`；Store 使用独立 schema `lg_store`。
- `GraphRegistry` → 编译器 `builder.compile(checkpointer=saver, store=store)`。
- run/resume 通过 `LangGraphEngine.astream_run()` 以 `config={"configurable":{"thread_id":...}}` 调用 `graph.astream`，由 LangGraph 在每个 super-step **自动写 checkpoint**（未手工 `saver.aput`）；fork 通过 `graph.aupdate_state` 生成分支 checkpoint。
- SSE/API 输出层 `serialization.py` 的 8000 字符截断仅影响响应展示，**不减少 checkpointer 存储**。

### 1.2 已有限制

| 项 | 现状 |
|---|---|
| 单次工具结果 | `ToolExecutionService` 默认 `MAX_RESULT_CHARS=8000` 截断并标 `truncated=true`；HTTP `max_response_chars` 可配 64~200000 |
| 运行步数 | `recursion_limit` 默认 25；`run_timeout_seconds` 默认 120 |
| 调用次数 | Spec 可配 `model_call_limit` / `tool_call_limit` middleware |
| 上下文压缩 | Spec 可配 `summarization` / `context_editing` middleware（示例 Agent 的 `knowledge_agent` 已配置；非系统预设；空白 Agent 无默认） |
| 消息/结果容器 | `messages` 为 `add_messages` 无窗口裁剪；`tool_results` 为 `append` 无上限 |
| Checkpoint 生命周期 | 每个 super-step 产生 checkpoint，**无 TTL / 保留策略 / 配额 / 清理任务** |
| 大结果卸载 | 尚无 MinIO artifact 归档与 `artifact_ref` 引用机制 |
| durability | Spec `runtime.durability` 已定义字段，但尚未接入 `astream_run` 的 LangGraph durability 参数 |
| Store TTL | `memory.ttl_days` 已声明字段，尚未实现清理任务 |
| 存储监控 | 尚未监控 `lg_checkpoints` / `lg_store` 表体积与增长 |

### 1.3 风险

大量工具调用、长对话、大检索结果或 Deep Agent 文件状态会导致 checkpoint 随「步数 × 状态大小」线性增长，推高 PostgreSQL 存储与 checkpoint 读写耗时；无清理策略时只能人工介入。

### 1.4 建议处理方式（待办）

| 优先级 | 待办 | 建议方案 | 建议阶段 |
|---|---|---|---|
| P0 | 大工具结果 offload | 工具结果超限时只保留预览 + `artifact_ref`；原文归档 MinIO/PG artifact（带 TTL），state 中存引用与摘要 | 阶段 6 / 3F |
| P0 | Checkpoint 保留策略 | 按 thread/agent 配置保留最近 N 个 checkpoint + TTL；清理 `checkpoints/checkpoint_blobs/checkpoint_writes`；保留 fork/时间旅行需要的 checkpoint | 阶段 6 |
| P0 | 状态大小治理 | 为 `messages` 提供可选窗口 reducer / `RemoveMessage` 裁剪；`tool_results` 限制长度；中间件 summarization/context_editing 配置化并在 UI 暴露 | 阶段 6 |
| P1 | durability 接线 | 将 `runtime.durability`（async/sync/exit）传入 LangGraph 运行配置，按场景降低写放大 | 阶段 6 |
| P1 | Store TTL 清理 | 定时任务按 `memory.ttl_days` 清理长期记忆，并支持 Memory 浏览器手动清理 | 阶段 6 |
| P1 | 存储监控与告警 | 指标/告警覆盖 `lg_checkpoints`/`lg_store` 体积增长、单 thread checkpoint 数、超大步数 | 阶段 6 |
| P2 | 负载压测 | 多 thread 并发 + 大量工具调用压测，验证 checkpoint 延迟与 DB 压力并回归门槛 | 阶段 6 |

## 2. 阶段 3 其他已知缺口与待办

| 优先级 | 待办 | 说明 |
|---|---|---|
| P1 | MinIO artifact 归档 | 工具/检索原文、Deep Agent 文件工作区产物归档 + TTL；当前只做截断预览 |
| P1 | 技能市场完整化 | 已支持 `skills` CRUD 与内置 `skill_call` 的 llm 模式执行；缺少 zip 导入/输出契约预检/试运行、script 模式沙箱执行（阶段 6）、系统技能目录 |
| P1 | MCP 完整化 | 当前支持 streamable HTTP 执行器与注册表；缺 stdio 传输、连接缓存/工具发现、真实远端 MCP e2e |
| P1 | 外部检索器 | 当前只装配 `PgVectorRetriever`；`retriever.type` 未分发，后续支持 Ragflow/HTTP 等外部 retriever 与降级 |
| P1 | Memory 语义检索 | `memory_search` 目前优先 Store asearch，无向量索引时退化为枚举 + 关键词打分；需配置 Store 向量索引/embedding |
| P1 | `memory.long_term` 自动绑定 | 当前仅声明字段；长期记忆写入依赖显式调用 `store_memory` 工具 |
| P1 | Deep Agent 流式事件 | `subagent.start/delta/end` 需 runtime 开启 `stream_subgraphs` 与事件映射；当前已透出 `todo.updated`（结果含 todos 时），UI 已兼容协议 |
| P1 | Deep Agent 技能/记忆加载 | `skills`/`memory` 路径加载未做端到端验证（依赖 MinIO/文件后端与 skills 能力） |
| P1 | 平台工具引用打通（已完成 3F） | 平台工具版本化 + Agent 引用快照（见 `docs/specs/platform-tools-references.md`）；后续可补平台工具详情 diff UI 与批量升级 |
| P2 | 高级中间件补齐 | Web 已新增「中间件」配置模块（`MiddlewareModule`）；后端已映射 summarization/tool_error/tool_retry/model_retry/model_fallback/model_call_limit/tool_call_limit/pii/context_editing/human_in_the_loop；缺少 tool_selector/tool_search/model_router 等高级 middleware 映射，human_in_the_loop interrupt payload 尚未与 Playground 表单适配 |
| P2 | 平台历史限制 | runtime thread/run 元数据内存仓储（阶段 6 换 Postgres）；SSE 回放缓冲在进程内存；Authz 为 dev provider |
| P2 | Embedding 运维 | 已接入 OpenRouter `nvidia/nemotron-3.5-embed-1b`（2048 维）；需补 embedding 限流/重试/缓存与真实语义质量评估 |

## 3. 配置来源备忘

- `knowledge_agent.summarization` 来自 **导入的 AgentSpec**（`examples/agent-spec.example.json`）：
  - 节点：`graph.nodes[knowledge_agent].middleware = ["summarization", "tool_error", "tool_retry", "model_fallback"]`
  - 参数：顶层 `middleware` 中 `{"type":"summarization","max_tokens_before_summary":6000,"messages_to_keep":12}`
  - 编译：`compilation/infrastructure/middleware_factory.py` 解析 `node.middleware` 名称 → 匹配 `spec.middleware` 配置 → 创建 `SummarizationMiddleware(model=node.model/默认, trigger=("tokens",6000), keep=("messages",12))`
  - 不是系统预设：空白创建 Agent 的 `_minimal_spec` 不含 `middleware`；Web 暂无中间件模块，需通过导入/编辑 Spec JSON 修改。


## 5. 示例 Agent 端到端能力（已完成）

- 2026-12-31：完成 `webfetch`→Tavily 内置搜索、`retriever_search` 内置检索、真实 `help_center` 知识库 seed、`agent-mock-service`（账户/退款/幂等）、示例 Spec 路由/模型/审批修复；详见 `docs/specs/example-agent-e2e.md`。
