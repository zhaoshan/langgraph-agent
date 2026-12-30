# 阶段 1：Spec→Graph 编译器 + Runtime MVP 规格与实现记录

> 状态：**已完成（2026-12-30）**；对应 `plan/04-分阶段实施计划.md` 阶段 1。
> 实现：`langgraph-agent-runtime/app/contexts/{compilation,execution,observability}`；验证：`tests/test_phase1_*.py` + `scripts/e2e_phase1.py`。

## 1. 范围

- **compilation context**：AgentSpec Pydantic 模型（schema_version=1.0）、规范化指纹（spec_hash + compiler_version）、硬校验（findings）、lint、LangGraph 编译器（节点类型注册表）、编译缓存、Mermaid 图。
- **execution context**：GraphRegistry（`{agent_id}@{version}` / `@draft`、single-flight、容量上限）、thread/run/interrupt 生命周期、SSE 事件协议、interrupt + `Command(resume)`、state/history/fork、同 thread 串行（enqueue）。
- **observability context**：`TracerPort` + `RecordingTracer` / `LangfuseTracer`（CallbackHandler + langfuse_* metadata/tags）、根 span 终态摘要（TraceSummary）。
- **runtime API**：`/internal/v1/*`（X-Internal-Token 鉴权、problem+json 错误）。
- **示例**：`examples/agent-spec.example.json` 可编译/运行（多步流程 + human 审批 + interrupt/resume）。

## 2. 节点类型（阶段 1 实现）

`agent`、`llm`、`router`（llm_rules/keyword/expr，无 LLM 时关键词降级）、`condition`（安全表达式）、`human`（interrupt + response_schema）、`template`、`handoff`、`retrieval`（连接器空实现，阶段 3 接 pgvector）、`tool`（经 ToolRunnerPort，阶段 1 最小执行器）、`subgraph`（共享 state 嵌套编译）、`end`。`deep_agent` 计划阶段 3（当前编译返回 `NODE_TYPE_UNSUPPORTED`）。

## 3. 验收标准（EARS）与测试映射

| AC | 句式 | 测试 / 验证 |
|---|---|---|
| AC-P1-01 | WHEN 提交合法 AgentSpec，THE SYSTEM SHALL 编译为 CompiledStateGraph 并返回 spec_hash 与 Mermaid 图 | `tests/test_phase1_compiler.py::test_compile_valid_spec_returns_hash_and_mermaid__AC_P1_01`、`test_phase1_runtime_api.py::test_compile_validate_and_load_endpoints__AC_P1_01` |
| AC-P1-02 | IF AgentSpec 存在未定义节点引用/无 entry/无 end 路径/循环缺 recursion_limit，THEN 编译 SHALL 失败并返回结构化 findings | `tests/test_phase1_compiler.py::test_invalid_spec_findings__AC_P1_02` |
| AC-P1-03 | WHEN POST /internal/v1/threads/{id}/runs 以流式运行，THE SYSTEM SHALL 产出 run.created/node.start/message.delta/state.update/run.completed 有序事件（seq 单调） | `tests/test_phase1_runtime_api.py::test_stream_events_protocol__AC_P1_03` + `scripts/e2e_phase1.py` §4 |
| AC-P1-04 | WHEN 同一 thread 并发提交第二个 run，THE SYSTEM SHALL 按 double-texting 策略（默认 enqueue）串行执行 | `tests/test_phase1_runtime_api.py::test_concurrent_runs_same_thread_serialized__AC_P1_04` + e2e §8 |
| AC-P1-05 | WHEN run 命中 human 节点，THE SYSTEM SHALL 返回 interrupt.requested（含 payload/response_schema）且 run=interrupted；resume 后从 checkpoint 继续 | `tests/test_phase1_runtime_api.py::test_interrupt_and_resume__AC_P1_05` + e2e §5 |
| AC-P1-06 | WHEN 读取 thread state/history，THE SYSTEM SHALL 返回 checkpoint 列表；fork 后可重跑并生成新 trace | `tests/test_phase1_runtime_api.py::test_state_history_and_fork__AC_P1_06` + e2e §6 |
| AC-P1-07 | WHEN 加载同一 agent 的 @draft 与 @1.0.0，THE SYSTEM SHALL 分别编译并按实例键隔离执行 | `tests/test_phase1_runtime_api.py::test_draft_and_published_instance_isolation__AC_P1_07` + e2e §3/§7 |
| AC-P1-08 | WHEN run 结束，THE SYSTEM SHALL 在 Langfuse 产生一根带 agent/version/thread/run/token/latency/node 路径的 trace | `tests/test_phase1_runtime_api.py::test_trace_summary_recorded__AC_P1_08`（RecordingTracer）+ `tests/test_phase1_langfuse.py::test_langfuse_callback_trace__AC_P1_08`（mock OTLP 接收端） |
| 其它 | 内部鉴权 401 problem+json | `test_internal_token_required` + e2e §9 |

## 4. Runtime 内部 API（阶段 1）

```
POST   /internal/v1/spec/compile
POST   /internal/v1/spec/validate
POST   /internal/v1/agents/{agent_id}/{version}/load   {spec, mode?}
DELETE /internal/v1/agents/{agent_id}/{version}
GET    /internal/v1/agents
POST   /internal/v1/threads                            {agent_id, version?, mode, user_id, tenant_id, channel, metadata}
GET    /internal/v1/threads
GET    /internal/v1/threads/{thread_id}
POST   /internal/v1/threads/{thread_id}/runs           {input, stream?, context?}  → SSE 或 JSON
GET    /internal/v1/threads/{thread_id}/runs
GET    /internal/v1/runs/{run_id}
POST   /internal/v1/runs/{run_id}/resume               {resume, stream?, context?} → SSE 或 JSON
POST   /internal/v1/runs/{run_id}/cancel
GET    /internal/v1/threads/{thread_id}/state
GET    /internal/v1/threads/{thread_id}/history?limit=
POST   /internal/v1/threads/{thread_id}/fork           {checkpoint_id, update, as_node?}
```

SSE 事件：`run.created`、`run.status`、`node.start/node.end`、`state.update`、`message.delta`、`custom`、`interrupt.requested`、`run.completed`、`run.cancelled`、`run.error`（统一信封 `{seq, ts, run_id, thread_id, type, data}`，`id=seq`、`event=type`、单行 JSON `data`）。

## 5. 已知边界 / 阶段 2+ 待办

- thread/run 元数据仓储为**内存实现**（`InMemoryRuntimeRepository`）；checkpointer/store 已用 Postgres。多 pod/重启恢复在阶段 6 替换为 Postgres 仓储。
- 工具执行器 `BasicToolRunner` 与检索 `EmptyRetriever` 为阶段 1 最小实现；HTTP/MCP/技能/pgvector 检索在阶段 3。
- 模型工厂：`FAKE_MODELS=true` 使用确定性 `FakeChatModel`；生产用 `LangChainModelFactory`（需模型 key）。
- `deep_agent` 节点、证据融合、Memory 浏览器、评测/仿真等在后续阶段。
- Langfuse 真实云端上报需配置 `LANGFUSE_PUBLIC_KEY/SECRET_KEY`（已用 mock OTLP 验证 CallbackHandler 链路；当前 `LangfuseTracer` 负责 set 环境变量与 trace metadata/tags）。

## 6. 复现命令

```bash
docker compose -f deploy/docker-compose.yml up -d
cd langgraph-agent-runtime && uv sync
FAKE_MODELS=true .venv/bin/pytest -q          # 15 passed（含 integration）
.venv/bin/python scripts/e2e_phase1.py        # 真实 uvicorn + HTTP/SSE 端到端
```
