---
paths:
  - "langgraph-agent-runtime/**"
---
# langgraph-agent-runtime 架构与约束（执行引擎，:8000）

> 通用 DDD 依赖规则见 `ddd-architecture.md`；API 规范见 `api-contracts.md`。本文件定义 **runtime 的 bounded contexts、LangGraph 适配边界与落位**。

## 1. Bounded Contexts

| Context | 职责 | 拥有/产出 | 说明 |
|---|---|---|---|
| **compilation** | AgentSpec 模型与 `schema_version`、图编译（node type 注册表）、校验与 lint、指纹（spec_hash/compiler_version）、Mermaid 可视化 | `CompiledGraph`、`ValidationReport`、`SpecFingerprint` | **纯函数、确定性、无 LLM、无网络**；spec → graph 的领域规则在此 |
| **execution** | GraphRegistry（`{agent_id}@{version}`/`@draft` 按需加载）、Thread/Run 生命周期、流式事件、Interrupts、时间旅行/fork、checkpoint/store 访问、worker/租约/恢复 | `Thread`、`Run`、`Interrupt`、`CheckpointRef`、`RunEvent` | 编排 LangGraph 执行；状态机合法性在 domain |
| **tools** | 工具执行（builtin/http/mcp/skill）、参数校验、超时/重试/幂等键、结果截断、artifact 归档、检索/rerank/证据融合节点实现 | `ToolResult`、`Evidence`、`Artifact` | 外部适配器在此层；结果契约统一 |
| **observability** | trace/span（Langfuse/LangSmith 兼容）、根 span 终态摘要、run/node/tool/model 指标、结构化日志上下文 | `RunTraceSummary`、`SpanHandle` | 观测失败只降级不阻断主链路 |
| **platform** | `/internal/v1/*` 鉴权（X-Internal-Token）、health、settings、metrics、worker 生命周期 | — | 不承载业务 |

- `execution` 依赖 `compilation` 的公开契约（编译出的图描述/工厂）；`tools` 通过 `ToolExecutorPort` 被 `execution` 调用；`observability` 通过 `TracerPort` 被所有层使用。

## 2. 目录结构

```
langgraph-agent-runtime/app/
├── main.py                      # bootstrap + 注册 router/异常处理/lifespan
├── bootstrap.py                 # composition root：Settings、engine/checkpointer/store/tool 适配器、UseCase 装配
├── config/settings.py
├── shared/                      # errors、ids、clock、events、logging、tracing 协议等 kernel
├── contexts/
│   ├── compilation/
│   │   ├── domain/              # spec.py（AgentSpec Pydantic 模型）、nodes.py（节点类型枚举/端口语义）、value_objects.py（SpecHash, CompilerVersion）、errors.py
│   │   ├── application/         # compile_agent_spec.py、validate_agent_spec.py、lint_agent_spec.py、ports.py（NodeCompilerPort）
│   │   ├── infrastructure/      # compiler.py（spec → StateGraph 装配）、node_types/*（每类节点编译实现）、mermaid.py
│   │   └── presentation/        # internal router（/compile, /validate, /lint）
│   ├── execution/
│   │   ├── domain/              # entities.py（Thread, Run, Interrupt 状态机）、value_objects.py（RunId/ThreadId/ThreadStatus…）、events.py、repositories.py（协议）、errors.py
│   │   ├── application/         # use_cases/（start_run, stream_run, resume_run, cancel_run, get_state, fork_thread, load_agent…）、ports.py（GraphEnginePort, CheckpointerPort, StorePort, WorkerLeasePort）、dto.py
│   │   ├── infrastructure/      # engine/langgraph_engine.py（唯一 import langgraph）、engine/registry.py、persistence/（checkpoint/store factories、thread/run 元数据仓储）、worker/（streams + lease + fencing + reconciler）、streaming/sse.py
│   │   └── presentation/        # internal router（threads/runs/stream/resume/state/history/fork）
│   ├── tools/
│   │   ├── domain/              # ToolResult, ToolCallSpec, Evidence, Artifact, errors
│   │   ├── application/         # execute_tool.py、search_retriever.py、fuse_evidence.py、ports.py
│   │   ├── infrastructure/      # http_tool.py、builtin_tools.py、mcp_client.py、skill_runner.py、retrieval_ragflow.py、fusion.py、artifacts.py、sandbox/（阶段 6：SandboxPort 实现）
│   │   └── presentation/        # 如需内部端点（工具目录/健康）
│   ├── observability/
│   │   ├── domain/ application/ # RunTraceSummary, SpanPort
│   │   └── infrastructure/      # langfuse_tracer.py、callbacks.py、turn_summary.py、artifacts index
│   └── platform/
│       └── presentation/ infrastructure/  # health、metrics、internal auth、worker control
├── api/router.py                # /internal/v1 汇总
└── tests/
```

## 3. LangGraph 边界（关键）

- **只有 `contexts/execution/infrastructure/engine/**` 与 `contexts/compilation/infrastructure/**` 可以 import `langgraph`/`langchain`/`deepagents`**；domain/application 只依赖 `GraphEnginePort`/`NodeCompilerPort`/`DeepAgentPort` 等 Protocol。
- **Deep Agents（`deep_agent` 节点，见 plan/03 §5.6/§9.1）**：编译在 `compilation/infrastructure/node_types/deep_agent.py` → `create_deep_agent(...)`；subagents/backend/permissions/skills/memory/interrupt_on/rubric/planning 由 Spec 驱动；**默认 `state` backend（无宿主 FS / 无 shell·execute）**；`filesystem` backend 必须 `root_dir` 白名单（workspace）；`sandbox` backend 仅在阶段 6（隔离+资源/网络/超时限额，记 `sandbox_sessions`）；`execute`/shell 必须审批（`interrupt_on`）× 沙箱；子 Agent 继承父权限，不得放宽；`permissions.mode=interrupt` 与 `interrupt_on` 复用统一 interrupt/审批中心；`stream_subgraphs=True` 子 Agent 事件映射为 SSE `subagent.start/delta/end`（带 `parent_node/subagent/ns`），`todo.updated`/`rubric.iteration` 走 custom 事件。
- `GraphEnginePort` 最小契约（示意）：`compile(spec) -> CompiledGraph|SpecFingerprint`、`stream(thread_id, input, config) -> AsyncIterator[RunEvent]`、`resume(thread_id, interrupt_id?, value)`、`get_state(thread_id)`、`state_history(thread_id)`、`update_state/fork(thread_id, checkpoint_id, update)`、`cancel(run_id)`。
- 适配器负责：LangGraph config 组装（`thread_id` = 内部 thread id；`checkpoint_ns` 隔离）、stream mode 聚合（`values/updates/messages/custom/tasks/checkpoints`，`subgraphs=True`，`version="v2"`）、`Command(resume=...)`、`get_state_history`、错误类型转换（`NodeTimeoutError`/`GraphRecursionError` → 领域错误码）。
- **版本隔离**：编译结果按 `(spec_hash, compiler_version)` 缓存；实例键 `{agent_id}@{version}` / `@draft`；thread 绑定 `agent_version`（不允许静默换图）；不同实例 thread 命名空间隔离。
- **禁止**在 LangGraph 节点里直连 DB/HTTP 而不经 tools 端口；禁止把 LangGraph 对象/State 原样返回给 server（必须转 DTO/事件）。

## 4. 分层与边界（runtime 特有）

- GraphRegistry：按需加载（single-flight 去重）、容量上限（超限拒绝并返回可读 code）、卸载；加载失败返回结构化 findings；不阻塞事件循环（编译放线程池/异步）。
- Run 生命周期：`pending → running → success | error | interrupted | timeout | cancelled`；同一 thread 最多 1 个 active run（double-texting 策略：enqueue 默认 / reject / interrupt / rollback）；取消保留已完成 checkpoint。
- 持久化：checkpointer（Postgres `AsyncPostgresSaver`）+ store（Postgres/pgvector）；thread/run/interrupt 元数据表由 execution 仓储管理；**正确性不依赖进程内存**。
- Worker（阶段 6）：API 与 queue worker 角色分离；Redis Streams + consumer group + XAUTOCLAIM + 重试上限 + DLQ；thread 租约 + fencing（epoch 单调，过期写拒绝）；Postgres 权威状态 + reconciler；`N_JOBS_PER_WORKER`；graceful drain。
- 工具：所有工具先校验 `input_schema`；外部调用必须 timeout + 有界重试；`consequential=true` 的写操作支持 `approval_required` 与幂等键；结果统一 `ToolResult(data=..., error=..., truncated=...)`（错误不抛未捕获异常，LLM 可见）；artifact 原文截断后归档（MinIO + 元数据 TTL）。
- 检索/融合：query rewrite → retriever → 归一化/去重 → rerank/grade → fusion（权重/阈值/预算/可选 LLM 冲突判定，超时降级）→ 写 state + 证据引用；失败降级不中断主链路并标记 `degraded`。
- 观测：每个 run 一根 trace（根 span metadata：agent_id/version/mode/thread_id/run_id/channel/tenant + 终态摘要 node_path/tools/interrupts/model_calls/token_usage/latency_ms/degraded/empty_reply）；node/model/tool/retrieval span；观测异常捕获降级。

## 5. 契约

- 工具结果 `ToolResult`；检索结果 `{results:[{content, source, score}], total}`；事件信封 `{seq, ts, run_id, thread_id, type, data}`（见 `api-contracts.md` §9）。
- 错误码稳定（`SPEC_COMPILE_FAILED`、`AGENT_INSTANCE_NOT_FOUND`、`AGENT_INSTANCE_CAPACITY`、`RUN_ALREADY_ACTIVE`、`INTERRUPT_NOT_PENDING`、`RUN_CANCELLED`、`RUN_TIMEOUT`、`TOOL_TIMEOUT`、`TOOL_APPROVAL_REQUIRED`、`RECURSION_LIMIT`）。
- `AgentSpec` 新字段必须 optional + 默认值；与 server 校验器、web 类型同步。

## 6. 日志规范（强制）

- 统一 `shared/logging.py` 输出：`时间戳 [level] [business] [trace_id] 内容`；business 小写 kebab-case 或 `模块:子类型`（`compiler`、`registry`、`run-worker`、`tool:http`、`retrieval`、`evidence-fusion`、`skill-runner:<name>`）。
- 每个 run/关键操作记录 `trace_id`、`run_id`、`thread_id`、`agent_id`、耗时 `*_ms`、结果/错误码；失败必须 WARNING/ERROR 可定位，禁止静默吞错。
- 禁止记录密钥、完整 prompt/工具输出、PII；需要详情用白名单摘要 + 截断（`preview ≤ 50`），原文走 artifact 引用。

## 7. 禁止规则

- 禁止 domain/application import langgraph/langchain/fastapi/sqlalchemy/httpx/redis（harness 检查）。
- 禁止硬编码密钥/URL/端口/模型名；走 Settings 或 Spec。
- 禁止 async 路径阻塞（同步网络/大文件 IO/阻塞 subprocess），外部调用必须 timeout。
- 禁止无界 `asyncio.create_task`、静默 `except: pass`、`trust_env=True` 访问本机。
- 禁止绕过 `GraphEnginePort` 直接操作 LangGraph checkpointer/store；禁止跨实例共享 thread 命名空间。
- 禁止把调试 print 留在主链路。
