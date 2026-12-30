# 基于 LangGraph 的 Agent Studio · 构建计划（总纲）

> 日期：2026-12-30
> 输入依据：`/Users/zhaoshan/workspace/parlant-agent`（parlant-agent-web / server / runtime / docs / design / plan）
> 与 LangChain / LangGraph 官方文档（2026-12 核对，见 [02-LangGraph能力全景](./02-LangGraph能力全景.md) 文末来源）
> 配套文档：[01 parlant-agent Agent Studio 解构](./01-parlant-agent-studio-解构.md) · [02 LangGraph 能力全景](./02-LangGraph能力全景.md) · [03 架构与核心设计](./03-架构与核心设计.md) · [04 分阶段实施计划](./04-分阶段实施计划.md)

---

## 0. 一句话结论

**复刻 parlant-agent「Agent Studio」的产品形态与工程标准，把内核换成 LangGraph-native 体系**：
以 **`agent-spec.json`（单一事实源）→ 编译器 → LangGraph `CompiledStateGraph`** 为核心，
用 **Postgres Checkpointer/Store + Redis 队列 + SSE** 提供持久化、流式、中断（HITL）、时间旅行与长期记忆，
用 **BFF + Web 工作台 + 观测/评测/仿真/诊断/Copilot** 提供与 parlant-agent 对等的「可配置、可调度、可观测」能力。

不是把 Parlant 的 11 个模块逐项翻译——Parlant 的「指南语义匹配 / 旅程分叉评估 / SDK 补丁」没有 LangGraph 对应物，应**丢弃并改用 LangGraph 一等原语**（显式图控制流、条件边、Command/Send、interrupt、middleware、checkpointer/store、stream modes）。保留的是**形态**（定义层 → 版本/发布 → 执行层 → 观测/质量层 → 渠道/治理），重写的是**内核**。

---

## 1. 目标与边界

### 1.1 目标

1. **Agent Studio（Web）**：可视化 + 配置化构建 LangGraph Agent —— 图编辑（节点/边/状态通道）、提示词、工具/MCP/技能、检索、记忆、中间件/护栏、人工审批（interrupt）、子 Agent/子图、版本发布与差异、试跑/状态检查/时间旅行、自动仿真、评测、观测、渠道部署、审批/坐席台。
2. **BFF（server）**：定义层唯一写方（草稿/版本/发布/回滚/静态审计/Copilot 提案）、会话与运行代理（REST + SSE 透传）、台账、仿真/评测/技能/诊断/渠道/设置/Authz。
3. **执行层（runtime）**：LangGraph 图注册与按需编译（`{agent_id}@{version}` / `@draft` 隔离）、thread/run 生命周期、checkpointer/store、流式、interrupt 恢复、时间旅行、故障容错、多 pod 执行。
4. **质量与观测**：Langfuse/LangSmith 双兼容的 trace（每 run 一根 span + 节点/工具/模型 span + 终态摘要）、artifact 归档、静态审计、自动仿真、会话诊断、评测（数据集/评分器/实验/回归门禁）、配置 Copilot（create/repair）。
5. **工程标准**：沿用 parlant-agent 的 EARS AC + AC→测试映射 + `/quality-gate` 门禁 + 三应用分包与「执行/元数据/展示」分层。

### 1.2 非目标（首期）

- 不 1:1 复刻 Parlant 的 Guideline/Journey/Relationship/Observation 语义与运行时匹配（详见 [01 §8](./01-parlant-agent-studio-解构.md)）。
- 不试图替代 LangSmith / LangSmith Studio / Agent Server 的商业能力；**自建 OSS 核心**，API 形状与 Agent Server 对齐（assistants/threads/runs/crons/store），后续可平滑切换（见 [03 §4](./03-架构与核心设计.md)）。
- 不开放任意用户代码在 runtime 内无隔离执行（代码节点/技能脚本走沙箱，见 [03 §17](./03-架构与核心设计.md)）。
- 不做自动发布（Copilot 只写草稿/提案，人工确认，与 parlant-agent 一致）。

---

## 2. parlant-agent Agent Studio 复盘（摘要）

| 层 | 关键资产 | 对 LangGraph 版的意义 |
|---|---|---|
| **定义层** | `agent-definition.json` 单一事实源；草稿槽/版本/发布/回滚/差异；`@draft` 实例隔离；静态审计 | **原样保留方法论**，Schema 换成 `agent-spec.json`（图 + 提示词 + 工具 + 中间件 + 记忆 + HITL） |
| **BFF** | 定义 CRUD/发布编排；会话代理 + SSE 透传；台账；仿真；诊断；技能；Widget；Copilot 提案（确认后写草稿）；发布锁/任务租约 | **保留分层与接口风格**，把 Parlant 专有接口换成 LangGraph 的 threads/runs/interrupts/checkpoints |
| **Runtime** | 定义 → Parlant 实体加载；`AgentRegistry` 按需加载；Mongo/Redis 多 pod 会话 worker（租约+fencing+Streams+DLQ）；patches/extensions；Langfuse 观测 | **重写**：LangGraph 编译/执行；checkpointer/store 原生持久化；middleware 取代 patches；interrupt 取代人工转交 hack |
| **Web** | Agent 首页、11 模块构建工作台（指南/旅程画布/变量/术语/话术/工具/检索器/关系/观察）、版本、模拟对话、自动仿真、部署、技能市场、观测、坐席台、设置 | **保留页面骨架与设计语言**，构建工作台模块改为 LangGraph 语义（Graph 画布 / State / Rules / Tools / Memory / Middleware / HITL / Subagents） |
| **质量闭环** | 静态审计 → 模拟对话 → 自动仿真 → 会话诊断 → Copilot 修复 → 发布门禁 | **保留闭环**，评测器/数据集/实验与 LangSmith/Langfuse 能力对齐 |
| **工程化** | EARS AC、AC→测试、`.claude` rules/hooks/commands、specs 文档惯例 | **直接沿用** |

**Parlant 引擎特定、需替换/丢弃的项**（详见 [01 §8](./01-parlant-agent-studio-解构.md)）：
Guideline LLM 批量匹配（单轮 23~28 次 LLM 调用）、Journey fork 运行时评估与 `evaluation_cache`（可达 8 分钟后台补评估）、SDK 补丁层（litellm/opentelemetry/next_step/do_generate…）、variable_refresh 快照、证据融合实现、relationships/observations 语义。

---

## 3. LangGraph 能力全景（摘要）

> 完整清单见 [02-LangGraph能力全景](./02-LangGraph能力全景.md)。

| 层 | 核心能力（2026-12） |
|---|---|
| **LangGraph OSS（编排运行时）** | Graph API（StateGraph / state channels+reducers / nodes / edges / conditional edges / **Command** / **Send** / START-END）；**Functional API**（@entrypoint/@task）；**Persistence**（checkpointer：thread state、durability modes、time travel replay/fork、checkpoint_ns）；**Store**（长期记忆、命名空间、语义搜索）；**Streaming**（values/updates/messages/custom/checkpoints/tasks/debug、subgraphs、v2 StreamPart）；**Interrupts**（`interrupt()` + `Command(resume=…)` + `response_schema`）；**Fault tolerance**（RetryPolicy、timeout/TimeoutPolicy、error_handler、graceful drain）；**Subgraphs**；Runtime context/`context_schema`；node cache/retry/timeout/error_handler defaults；图可视化；graph migrations/backward compatibility |
| **LangChain 1.x（Agent 框架）** | `create_agent`（model/tools/prompt/middleware/structured output）；**22 个内置 middleware**（tool error/retry、model retry/fallback/refusal、summarization、HITL、model/tool call limit、PII、todo、tool selector、model router、auto mode、tool search、shell、filesystem、subagent、rubric grading、file search、context editing、tool emulator）；多 Agent 模式（subagents/handoffs/router/skills/custom workflow）；内置 MCP；RAG 全栈（loader/splitter/embedding/vector store/retriever/rerank） |
| **Deep Agents（Agent Harness）** | 规划、子 Agent（同步/异步/动态）、文件系统后端与权限、Skills、Memory、上下文工程、Sandboxes、Browser、Interpreters、Rubric、AG-UI/ACP 协议 → **正式纳入**：`deep_agent` 节点类型（阶段 3 v1：同步子 Agent/state·store·受限 filesystem backend/permissions/skills/HITL/rubric；阶段 6 沙箱；阶段 7 异步子 Agent/Browser/Interpreters/AG-UI·ACP） |
| **LangSmith Agent Server（原 LangGraph Platform）** | Assistants（可版本化配置）、Threads、Runs（后台/流式/取消/加入）、Cron jobs、Webhooks、Double-texting（enqueue/reject/interrupt/rollback）、Store API、Auth & access control、自定义路由/store/checkpointer/中间件/lifespan/加密、TTL、semantic search、**MCP 端点、A2A 端点**、任务队列（Postgres+Redis）、部署模式（单机 / API+队列拆分 / 分布式）、部署选项（Cloud / Hybrid / 自托管 / Standalone）、LangGraph CLI（dev/build/up/deploy）与 `langgraph.json` |
| **LangSmith Studio / 平台** | Studio（图可视化、graph/chat 模式、assistants/threads、time travel、prompt 迭代、数据集实验、1-click deploy、no-code agent）；Observability（trace/thread/monitor/insights）；Evaluation（dataset / code & LLM-as-judge & pairwise / experiment / 离线+在线评测 / 采样）；Annotation Queues & Feedback；Prompt Hub & Context Hub；Engine（生产失败检测→根因→修复 PR）；Fleet；LLM/Tool Gateway；Sandboxes |
| **前端** | `useStream`、生成式 UI、branching chat、time travel、HITL UI、消息队列、流 join/rejoin、AG-UI |

**许可/部署注意**：LangGraph OSS 开源；本地 `langgraph dev` + Studio 可免费用于开发调试；LangSmith Cloud 部署需 Plus/Enterprise；Standalone Agent Server 需自带 Postgres/Redis 与 LangSmith license。→ **我们的核心运行时自建在 OSS LangGraph 上**（见 [03 §4](./03-架构与核心设计.md)）。

---

## 4. 适合用 LangGraph 构建 Agent 的场景

### 4.1 高契合场景（Studio 首批模板/能力重点覆盖）

| # | 场景 | 为什么适合 LangGraph | Studio 对应能力 |
|---|---|---|---|
| S1 | **多步骤业务流程 / 状态机**（开户核验、理赔、预约、工单处理、退换货） | 显式节点/条件边/状态通道；checkpoint 让长流程可中断续跑；条件路由确定、可测 | Graph 画布、State 通道、condition/Command 边、subgraph 步骤复用 |
| S2 | **高风险写操作 + 人工审批**（转账、退款、权限变更、内容发布、外发消息） | `interrupt()` + `Command(resume=…)` 原生暂停/恢复；`response_schema` 让前端渲染审批表单；checkpointer 保证不丢 | HITL 节点、审批中心（Console）、工具级 interrupt 中间件、超时策略 |
| S3 | **长时/后台任务**（线索跟进、巡检、日报、监控、研究任务） | 持久化 checkpoint 断点续跑；cron/定时运行；webhook 回调；durability modes | Cron 调度、后台 Run、Webhook、Run 列表/恢复 |
| S4 | **多智能体协作**（专家路由、并行检索/研究、主+子 Agent、map-reduce 批处理） | supervisor/subagents 拓扑；`Send` 动态 fan-out；子图隔离状态；handoff | 路由/决策节点、Subagent 节点、Subgraph、Send 扇出、共享 state |
| S5 | **Agentic RAG 客服 / 知识助手**（检索-评估-重查、引用、证据融合） | 检索可作为节点/工具；循环+条件边实现 grading/rewrite；streaming 展示中间步骤 | 检索节点、grading/rerank 配置、引用/artifact、证据融合节点 |
| S6 | **重型工具 Agent**（数据分析、代码、浏览器、文件系统、MCP 工具） | `create_agent` 工具循环 + 22 个内置中间件（重试/回退/限额/摘要/上下文编辑）；Deep Agents harness（沙箱/文件系统/子 Agent） | 工具注册（HTTP/内置/MCP/Skill）、中间件配置、沙箱开关、限额 |
| S7 | **需要调试/回溯/分支对比的 Agent 研发** | time travel（replay/fork）、checkpoint history、state 检查、stream updates/tasks/debug | 试跑 Playground（状态检查器 + 时间旅行 + fork）、观测详情页 |
| S8 | **长期记忆 / 个性化助手** | Store 命名空间化（user/agent/tenant）+ 语义搜索；short-term=checkpointer；summarization/context editing | Memory 模块（namespace 设计、TTL、向量检索）、Memory 浏览器 |
| S9 | **评测 / 仿真 / Judge Agent**（客户模拟器、打分器、批量回归） | 多 Agent 对练天然图化；实验/数据集/评分器生态 | 自动仿真、评测中心、数据集/评分器/实验 |

### 4.2 低契合场景（不建议用 Studio 的复杂编排去承载）

- **单轮 FAQ / 简单问答**：直接 `create_agent` 或单次模型调用即可；可以放进 Studio 做托管，但不需要多层图与审批。
- **极低延迟（<1s）实时对话 / 无状态网关**：图编排 + 多节点 LLM 调用开销不划算。
- **完全由非工程人员用自然语言维护规则、且明确要求「零流程设计」**：LangGraph 没有 Parlant 的语义指南匹配引擎；只能用「决策节点 NL 规则 → 结构化输出路由」近似，需明示能力边界。
- **纯开放创作、无需可追溯/可控流程**：直接 prompt/简单 agent 更经济。

---

## 5. 目标架构与核心设计（摘要）

> 详细设计见 [03 架构与核心设计](./03-架构与核心设计.md)。

```mermaid
flowchart TB
    WEB[langgraph-agent-web<br/>React 19 + Vite + TS + Tailwind + React Flow<br/>:5173]
    SERVER[langgraph-agent-server（BFF）<br/>定义层独占写 / 版本发布 / 会话与 Run 代理<br/>SSE 透传 / 仿真 / 评测 / 诊断 / 技能 / 渠道 / Authz<br/>:8081]
    RUNTIME[langgraph-agent-runtime<br/>FastAPI + LangGraph OSS<br/>GraphCompiler + GraphRegistry<br/>Thread/Run/Stream/Interrupt/TimeTravel<br/>Checkpointer + Store + Worker<br/>:8000]
    PG[(PostgreSQL<br/>定义/版本/台账/checkpoints/store/评测)]
    REDIS[(Redis<br/>队列/Streams/租约/发布锁)]
    MINIO[(MinIO<br/>技能包/artifact)]
    VDB[(pgvector<br/>知识库·Postgres 扩展)]
    OBS[(Langfuse / LangSmith<br/>trace / dataset / experiment)]
    WEB -->|REST/SSE /api| SERVER
    SERVER -->|internal HTTP + SSE| RUNTIME
    SERVER --> PG
    SERVER --> MINIO
    RUNTIME --> PG
    RUNTIME --> REDIS
    RUNTIME --> VDB
    RUNTIME -.OTel.-> OBS
    SERVER -.元数据.-> OBS
```

**核心决策（10 条，详见 [03 §4](./03-架构与核心设计.md)）**

1. **Spec-as-Source-of-Truth**：`agent-spec.json` 是唯一事实源；`build_graph(spec) -> CompiledStateGraph` 确定性编译；无运行时 LLM 评估。
2. **LangGraph-native**：不写 SDK 补丁；用 middleware / custom node / interrupt / checkpointer / store / stream modes / callbacks 等一等 API。
3. **版本化实例与草稿隔离**：`{agent_id}@{version}`、`@draft`；thread 绑定版本；发布只切指针。
4. **Runtime 自建在 OSS LangGraph 上，API 形状对齐 Agent Server**（assistants/threads/runs/crons/store），后续可切换 LangSmith Agent Server，且开发期可用 `langgraph dev` + Studio 调试导出包。
5. **持久化**：Postgres 为权威（checkpoints/store/定义/台账）；Redis 做队列/Streams/租约/发布锁；MinIO 存 artifact/技能包；pgvector（Postgres 扩展）做检索。
6. **BFF 独占写定义层**：web 不直连 runtime；SSE 透传回前端的同一事件同时旁路落台账。
7. **HITL 一等公民**：interrupt 审批/编辑/补输入 + 审批中心 Console + 超时/取消 + 工具级审批中间件。
8. **可观测与质量闭环**：每 Run 一根 trace + 节点/模型/工具/检索 span + 终态摘要；静态审计、自动仿真、诊断、评测门禁、Copilot 提案（确认后写草稿）。
9. **多 Agent 与子图组合**：subgraph/subagent/router/Send；「决策节点」把自然语言规则编译成结构化输出路由（承接 Parlant Guidelines 的易用性）。
10. **安全治理**：PII/审核/注入防护中间件、工具审批、沙箱、Authz/多租户、审计日志、限流、密钥引用不入定义。
11. **Deep Agents harness 一等支持**：`deep_agent` 节点（`create_deep_agent`）——subagents / backend（state/store/filesystem[/sandbox]）/ permissions（read·write allow·deny·interrupt）/ skills / memory / interrupt_on / rubric / planning；**默认 state backend、无宿主 FS/shell**，沙箱与异步子 Agent 分阶段演进（详见 [03 §5.6](./03-架构与核心设计.md)）。

---

## 6. 阶段路线（摘要）

> 详细任务、交付物与 AC 见 [04 分阶段实施计划](./04-分阶段实施计划.md)。

```mermaid
flowchart LR
    P0["阶段0<br/>环境与选型验证"] --> P1["阶段1<br/>Spec→Graph 编译器<br/>+ Runtime MVP"]
    P1 --> P2["阶段2<br/>BFF + Web 工作台<br/>版本/试跑/画布"]
    P2 --> P3["阶段3<br/>工具·技能·MCP·检索·记忆<br/>Deep Agent v1"]
    P2 --> P4["阶段4<br/>HITL·多Agent·渠道"]
    P3 --> P5["阶段5<br/>质量工程<br/>观测/仿真/评测/Copilot"]
    P4 --> P5
    P5 --> P6["阶段6<br/>生产化<br/>多pod/HA/治理"]
    P6 --> P7["阶段7<br/>平台化<br/>模板/渠道矩阵/市场"]
```

| 阶段 | 主题 | 周期（估） | 关键交付 |
|---|---|---|---|
| 0 | 环境与选型验证 | 1 周 | compose 栈、LangGraph spike（checkpointer/interrupt/stream/time-travel）、Studio 兼容性验证、项目骨架/CI |
| 1 | 编译器 + Runtime MVP | 2~3 周 | `agent-spec` schema、节点/边编译器、校验/lint、GraphRegistry、thread/run/SSE、Postgres checkpointer、trace |
| 2 | BFF + Web 工作台 | 3 周 | 定义/版本/发布/回滚/差异、Graph 画布、State/Rules/Tools 模块、试跑 Playground（状态检查/中断响应/时间旅行） |
| 3 | 工具·技能·MCP·检索·记忆 + **Deep Agent v1** | 3~4 周 | 工具注册（HTTP/内置/MCP/Skill）、检索节点+rerank/融合、Store 记忆与浏览器、中间件配置、`deep_agent` 节点最小集（同步子 Agent/backend/permissions/skills/HITL/rubric） |
| 4 | HITL·多Agent·渠道 | 3 周 | 审批中心/人工转接、子 Agent/子图/决策节点、Cron/Webhook/Widget、MCP/A2A 端点（可选） |
| 5 | 质量工程 | 3 周 | 观测页、artifact、静态审计、自动仿真 v1、会话诊断、评测中心、Copilot（create/repair） |
| 6 | 生产化 | 3~4 周 | 多 pod worker（租约/fencing/Streams/DLQ）、按需加载、发布/评测门禁、限流/审计/租户、指标告警、压测、**Deep Agent 沙箱** |
| 7 | 平台化 | 持续 | 模板库、版本×渠道矩阵、渠道适配（钉钉/飞书）、技能治理、沙箱增强、**Deep Agents 高级能力（异步子 Agent/Browser/Interpreters/AG-UI·ACP）** |

**首个可演示闭环（阶段 0~2，约 5~6 周）**：描述/导入 → 生成 Spec → 图工作台编辑 → 校验 → 试跑（流式 + 状态检查 + interrupt 审批 + 时间旅行）→ 发布版本 → 通过 BFF SSE 问答 → Langfuse 链路可见。

---

## 7. 关键风险与应对（摘要）

| 风险 | 应对 |
|---|---|
| LangGraph 版本迭代快（1.x 仍在演进，如 node timeout/error_handler/response_schema 依赖 1.2+） | 锁定版本 + 编译器适配层 + 升级回归套件（借鉴 parlant-agent 升级平移 SOP 与锚点校验） |
| 自建 runtime 与 Agent Server 能力重复/漂移 | API 形状对齐；能力矩阵对照表；阶段 0 做「自建 vs Agent Server」评估打分 |
| 图编译器表达能力不足 / 需要自定义节点 | 节点类型注册表 + `function`/`custom` 转义节点（沙箱）；版本化 compiler_version |
| 草稿/版本导致的 checkpointer 状态不兼容 | thread 绑定 agent_version；发布/回滚不影响进行中 thread；`graph migrations` 指南 |
| 多 pod 一致性与重复执行 | 借鉴 parlant-agent：Redis Streams + 租约 + fencing + 权威游标 + DLQ + reconciler；worker 内 LangGraph checkpoint 幂等（注意 side-effect 幂等键） |
| 评测/仿真成本与校准 | 确定性 grader 优先；LLM judge 需人工校准集；抽样/在线评测预算控制 |
| 安全：工具/脚本/注入 | 工具审批（HITL）、PII/审核中间件、沙箱、权限点/Authz、密钥引用、审计日志 |

---

## 8. 文档索引

| 文档 | 内容 |
|---|---|
| [01-parlant-agent-studio-解构.md](./01-parlant-agent-studio-解构.md) | parlant-agent 三应用与 Agent Studio 能力地图、定义模型、核心设计模式、Parlant 特定项替换清单 |
| [02-LangGraph能力全景.md](./02-LangGraph能力全景.md) | LangGraph/LangChain/Deep Agents/Agent Server/LangSmith/Studio 全量功能模块与能力，及对 Studio 的可用性 |
| [03-架构与核心设计.md](./03-架构与核心设计.md) | 目标架构、技术选型、10 条设计决策、Agent Spec Schema、编译器、Runtime、数据模型、API、Web 模块、概念对照、安全与风险 |
| [04-分阶段实施计划.md](./04-分阶段实施计划.md) | 阶段 0~7 任务/交付物/验收标准（EARS AC）/估算/里程碑/复用清单 |
| [05-LangSmith与Langfuse能力对照.md](./05-LangSmith与Langfuse能力对照.md) | LangSmith 能力逐项对照 Langfuse（可替代/部分/不可替代）与接入方式、SSOT 约定 |
| [../examples/agent-spec.example.json](../examples/agent-spec.example.json) | 示例 Agent Spec（含节点/边/状态/工具/中间件/记忆/HITL/检索） |
