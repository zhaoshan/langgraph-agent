# 阶段 1 · 编译器 + Runtime MVP 验证报告

> 日期：2026-12-30 ｜ 规格与 AC 映射：`docs/specs/phase1-compiler-runtime.md`

## 实现概览（DDD）

| Context | 层 | 内容 |
|---|---|---|
| **compilation** | domain | `spec.py`（AgentSpec Pydantic）、`validation.py`、`lint.py`、`expressions.py`（安全表达式求值）、`fingerprint.py`（spec_hash+compiler_version）、`findings.py` |
| | application | `use_cases.py`（Compile/Validate + 指纹/缓存）、`contracts.py`（跨 context 门面 CompileOutcome/CompileFailedError）、`ports.py` |
| | infrastructure | `compiler.py`（StateGraph 装配、state/context schema、条件边/Command、subgraph 递归）、`node_types/*`（agent/llm/router/condition/human/template/handoff/retrieval/tool/end）、`model_factory.py`（FakeChatModel / init_chat_model）、`middleware_factory.py`、`tools_factory.py`、`rendering.py` |
| | presentation | `/internal/v1/spec/{compile,validate}` |
| **execution** | domain | `entities.py`（GraphInstance/Thread/Run 状态机）、`events.py`（EngineEvent/RunEvent）、`errors.py` |
| | application | `use_cases/runtime_service.py`（编排）、`ports.py`、`run_locker.py`（同 thread 串行 enqueue）、`sse.py` |
| | infrastructure | `engine/langgraph_engine.py`（StreamPart→EngineEvent、get_state/history、update_state fork）、`engine/registry.py`（`{agent_id}@{version}`/`@draft`、single-flight、容量上限）、`engine/serialization.py`、`persistence/memory_repo.py`、`connectors.py` |
| | presentation | `/internal/v1/{agents,threads,runs,...}`、SSE |
| **observability** | application/infrastructure | `TraceSummary` + `RecordingTracer` / `LangfuseTracer`（CallbackHandler、langfuse_* metadata/tags） |

## 验证结果

| 验证 | 结果 |
|---|---|
| `FAKE_MODELS=true .venv/bin/pytest -q` | **15 passed**（compiler 4 + runtime API 8 + Langfuse mock 1 + phase0 2） |
| `.venv/bin/python scripts/e2e_phase1.py`（真实 uvicorn + HTTP/SSE） | **全部通过**（compile/load/stream/interrupt/resume/history/fork/draft/published/并发串行/auth） |
| `ruff check app tests scripts` | 通过 |
| `mypy app` | 通过（75 files） |
| `harness_gate.py full`（DDD import 检查 / SAST / AC 测试门禁） | 通过（仅 bandit LOW 告警） |

## 关键实测数据（E2E）

- 编译：`spec_hash=362529f24b2b…`（示例 Spec 9 节点），非法 Spec 返回 `EDGE_TARGET_NOT_FOUND`/`ENTRY_NOT_FOUND` 等 findings。
- SSE：`run.created → node.start → message.delta × N → state.update → node.end → … → interrupt.requested → run.status(interrupted)`；seq 严格单调（30 events）。
- interrupt/resume：`response_schema.properties.approved.type == boolean`；resume 后 `run.completed(success)`，`approval.approved == true`。
- time travel：history 6 checkpoints；fork（从 `intent_router` 前）→ `input=null` 重跑走 account 分支并停在审批 interrupt。
- draft/published：同 agent 两实例输出可区分（`gpt-4.1-mini` vs `gpt-4.1-mini-draft`）。
- 并发：同 thread 两个 run 串行（第二个 run 开始 >= 第一个结束）。
- trace summary：agent/version/mode/thread/run/node_path/token_usage/latency/empty_reply 齐全；Langfuse mock 收到 `POST /api/public/otel/v1/traces`。

## 已知边界（后续阶段）

1. thread/run 元数据为内存仓储（checkpoint/store 为 Postgres）→ 阶段 6 换 Postgres 仓储 + 多 pod。
2. `BasicToolRunner` / `EmptyRetriever` 为最小连接器 → 阶段 3 接 HTTP/MCP/Skill/pgvector 检索/证据融合。
3. 生产模型走 `LangChainModelFactory`（需 key）；`FAKE_MODELS=true` 仅本地/测试。
4. `deep_agent` 节点、中间件全量与 Memory 浏览器 → 阶段 3+。
5. Langfuse 云端真实上报需配置 `LANGFUSE_PUBLIC_KEY/SECRET_KEY`（mock 已验证链路）。
