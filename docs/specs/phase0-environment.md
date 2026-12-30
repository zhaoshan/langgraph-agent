# 阶段 0：环境搭建与选型验证 规格

## 1. 背景与范围
- 目标：搭好本地依赖栈（Postgres+pgvector / Redis / 可选 MinIO）、三应用骨架与 CI，验证 LangGraph OSS 核心原语、Langfuse 回调接入、React Flow 图编排可行性，并输出选型报告。
- 非目标：不实现阶段 1 的 GraphCompiler/运行时服务；不部署 LangSmith Agent Server。

## 2. 领域归属（DDD）
- runtime / server 仅建立 `app/config`、`app/shared`、`app/contexts` 骨架；contexts 在阶段 1/2 填充（runtime: compilation/execution/tools/observability/platform；server: identity/authoring/execution/assets/quality/channels/platform）。
- Spike 代码放 `langgraph-agent-runtime/spikes/`（不进入 app 层）。

## 3. 选型结论（本次确认）
- 存储：PostgreSQL（定义/台账/threads/runs/checkpoints/store）。
- 检索：**pgvector**（Postgres 扩展，不引入 Qdrant）。
- 观测/评测：Langfuse（`langfuse.langchain.CallbackHandler`，无需 LangSmith 账号）。
- 图编排 UI：**React Flow（@xyflow/react）**，前端自建画布，不沿用 parlant-agent 的旅程画布逻辑。
- 本地端口：Postgres 5433、MinIO 9002/9003（可选 profile）；Redis 复用现有 iam-redis（`REDIS_URL=redis://:iamredis123@127.0.0.1:6379/0`，key 前缀 `langgraph-agent:{runtime|server}`）；runtime 8010、server 8082、web 5174（避开本机已占用端口）。

## 4. 验收标准（EARS）

| AC | 句 式 | 验证方式 |
|---|---|---|
| AC-P0-01 | WHEN 执行 `docker compose -f deploy/docker-compose.yml up -d`，THE SYSTEM SHALL 启动 Postgres（含 vector 扩展）与 Redis 且健康检查通过 | `docker compose ps` + `psql -c "select extname from pg_extension"` |
| AC-P0-02 | WHEN 运行 spike 图并 `astream(stream_mode=[values,updates,messages,custom,tasks], version="v2")`，THE SYSTEM SHALL 产出全部五类 StreamPart | `spikes/spike_phase0.py` / `tests/test_phase0_spike.py` |
| AC-P0-03 | WHEN 节点调用 `interrupt(payload, response_schema=...)` 后以 `Command(resume=...)` 恢复，THE SYSTEM SHALL 暂停于 interrupt 并从中断点完成执行 | 同上 |
| AC-P0-04 | WHEN 读取 `aget_state_history` 并用 `aupdate_state` 从历史 checkpoint 分叉修改 state，THE SYSTEM SHALL 从该点重跑且不破坏原历史 | 同上 |
| AC-P0-05 | WHEN 向 Store 写入记忆并以 embedding 查询，THE SYSTEM SHALL 通过 pgvector 返回相似结果 | 同上（fake embedding，dim=8） |
| AC-P0-06 | WHEN 给定 AgentSpec.graph，THE SYSTEM SHALL 转换为 React Flow nodes/edges（含条件分支标签）并渲染画布 | `GraphCanvas.test.tsx` |
| AC-P0-07 | WHEN 节点配置 `RetryPolicy` 与 `create_agent` 配置内置 middleware，THE SYSTEM SHALL 重试失败节点并成功执行 Agent | `spikes/spike_phase0.py` |
| AC-P0-08 | WHEN 请求 runtime/server `/health`，THE SYSTEM SHALL 返回 200 与 service 标识 | `tests/test_health.py`（两侧） |
| AC-P0-09 | WHEN 在 LangGraph 运行 config 中传入 Langfuse CallbackHandler 与 langfuse_* metadata，THE SYSTEM SHALL 向 `LANGFUSE_HOST` 导出 OTLP trace | `spikes/spike_langfuse.py`（本地 mock 接收端） |
| AC-P0-10 | WHEN 查看选型验证报告，THE SYSTEM SHALL 包含自建 runtime vs LangSmith Agent Server 的评分矩阵与结论 | `docs/spikes/01-阶段0选型验证报告.md` |

## 5. 测试映射

| AC | 测试/验证 |
|---|---|
| AC-P0-01 | docker compose（手工/Session 验证，见报告 §1） |
| AC-P0-02/03/04/05/07 | `langgraph-agent-runtime/tests/test_phase0_spike.py::test_phase0_spike_end_to_end__AC_P0_02_03_04_05_07`（integration） |
| AC-P0-06 | `langgraph-agent-web/src/features/build/graph/GraphCanvas.test.tsx` |
| AC-P0-08 | `langgraph-agent-runtime/tests/test_health.py`、`langgraph-agent-server/tests/test_health.py` |
| AC-P0-09 | `langgraph-agent-runtime/spikes/spike_langfuse.py`（本地 mock；真实云验收待 Langfuse key） |
| AC-P0-10 | `docs/spikes/01-阶段0选型验证报告.md` |
