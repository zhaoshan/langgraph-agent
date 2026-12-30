# langgraph-agent · 基于 LangGraph 的 Agent Studio

> 状态：**阶段 0/1/2 已完成**（2026-12-30）——本地依赖栈、编译器 + Runtime MVP、BFF（定义层/发布/回滚/差异/会话代理/SSE 台账）+ Web 工作台（构建画布/Playground/版本/评测预留）已落地并端到端通过。详见 [docs/specs/phase2-bff-web.md](docs/specs/phase2-bff-web.md)。阶段 3 待开始。

对照 `../parlant-agent` 的 Agent Studio 实现，基于 **LangGraph** 设计一套同类体系：可配置、可调度、可观测、可评测的 Agent Studio。
核心思路：**`agent-spec.json`（单一事实源）→ 编译器 → LangGraph `CompiledStateGraph`**，配合版本/发布、图工作台、SSE 流式、interrupt（HITL）、checkpointer/store、时间旅行、观测/评测/仿真/诊断/Copilot。

## 文档

| 文档 | 内容 |
|---|---|
| [plan/README.md](plan/README.md) | **总纲**：结论、目标、场景选择、架构摘要、阶段路线、风险 |
| [plan/01-parlant-agent-studio-解构.md](plan/01-parlant-agent-studio-解构.md) | parlant-agent Agent Studio 能力地图、设计模式、不可平移项 |
| [plan/02-LangGraph能力全景.md](plan/02-LangGraph能力全景.md) | LangGraph / LangChain / Deep Agents / Agent Server / LangSmith 全量能力 |
| [plan/03-架构与核心设计.md](plan/03-架构与核心设计.md) | 目标架构、Agent Spec Schema、编译器、Runtime、数据模型、API、Web 模块 |
| [plan/04-分阶段实施计划.md](plan/04-分阶段实施计划.md) | 阶段 0~7 任务、交付物、EARS 验收标准、估算 |
| [plan/05-LangSmith与Langfuse能力对照.md](plan/05-LangSmith与Langfuse能力对照.md) | LangSmith 能力能否用 Langfuse 替代：逐项对照、接入与 SSOT 约定 |
| [examples/agent-spec.example.json](examples/agent-spec.example.json) | 示例 Agent Spec |

## 官方文档中文整理（docs/）

`plan/02` 第 1 节「LangGraph OSS：编排运行时原语」对应的官方文档已下载并翻译整理到 `docs/`（目录结构同 parlant-agent）：

| 目录 | 内容 |
|---|---|
| `docs/01-quickstart/` | LangGraph 概览与安装、计算器 Agent 快速入门、图 API 设计思路与构建清单 |
| `docs/02-concepts/` | 图 API、状态与 Reducer、控制流、Send/Command、节点配置、子图、持久化/Checkpointer、Store、Streaming、Interrupts、时间旅行、容错、记忆、工作流模式、函数式 API |
| `docs/03-production/` | 本地服务与测试、应用结构与部署、向后兼容与图迁移、图可视化、可观测性 |
| `docs/04-execution-chain/` | Pregel 执行模型、流式与检查点内部机制 |
| `docs/dev-process/` | 研发 Harness 与工程规范（DDD / API 规范） |
| `docs/specs/` | 规格与 EARS AC 模板 |

索引见 [docs/README.md](docs/README.md)。

## 适合用 LangGraph 的场景（摘要）

- **强流程/状态机**：开户核验、理赔、预约、工单处理等明确步骤的业务流程
- **人工审批 / 高风险写操作**：转账、退款、权限变更、内容发布（`interrupt` + `Command(resume)`）
- **长时/后台任务**：定时巡检、线索跟进、研究任务（checkpoint 断点续跑 + cron/webhook）
- **多 Agent 协作**：supervisor/router/specials、并行扇出（`Send`）、子图
- **Agentic RAG**：检索 → 评估 → 重查循环 + 证据融合
- **需要调试/回溯/分支对比**的 Agent 研发（time travel / fork / state 检查）

不适合：单轮 FAQ、极低延迟无状态对话、完全由非工程人员零流程配置的规则引擎（详见总纲 §4）。

## 目标架构（概要）

```
langgraph-agent-web (:5173) ──/api──> langgraph-agent-server (:8081, BFF) ──internal──> langgraph-agent-runtime (:8000)
                                         定义层/版本发布/会话代理/仿真/评测/Copilot        LangGraph OSS 执行/checkpointer/store/SSE/worker
PostgreSQL（定义/台账/checkpoint/store）· Redis（队列/租约/锁）· MinIO（artifact/技能）· pgvector（检索，Postgres 扩展）· Langfuse/LangSmith（观测）
```

## 研发 Harness 与规范

- 项目入口与约定：[CLAUDE.md](CLAUDE.md)
- Harness 说明：[docs/dev-process/01-研发Harness与工程规范.md](docs/dev-process/01-研发Harness与工程规范.md)
- 规则（强制）：`.claude/rules/`（testing / engineering-standards / ddd-architecture / architecture-{server,runtime,web} / api-contracts / observability-release）
- 命令：`/feature-spec`、`/acceptance-review`、`/quality-gate`、`/security-scan`、`/deploy-check`
- 规格模板：[docs/specs/README.md](docs/specs/README.md)

## 快速开始（阶段 0）

```bash
docker compose -f deploy/docker-compose.yml up -d    # Postgres(pgvector) :5433（Redis 复用现有 iam-redis :6379）

cd langgraph-agent-runtime && uv sync && .venv/bin/python -m app.main     # :8010
cd langgraph-agent-server  && uv sync && .venv/bin/python -m app.main     # :8082
cd langgraph-agent-web     && npm install && npm run dev                  # :5174

make spike              # LangGraph 核心原语 spike（Postgres checkpointer/store）
make spike-langfuse     # Langfuse CallbackHandler 接入验证（本地 mock OTLP）
make test               # pytest + vitest
```

> 端口：宿主 Postgres 5433（避开本机已占用端口）；Redis 复用现有 iam-redis（`REDIS_URL=redis://:iamredis123@127.0.0.1:6379/0`，key 前缀 `langgraph-agent:{runtime|server}`）；MinIO 通过 `--profile storage` 可选启用。配置见 `.env.example` 与各子项目 `.env.example`。
