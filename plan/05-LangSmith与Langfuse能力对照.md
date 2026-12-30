# 05 · LangSmith 能力能否用 Langfuse 替代（对照与落地方案）

> 日期：2026-12-30
> 背景：[02 LangGraph 能力全景](./02-LangGraph能力全景.md) 中「LangSmith 平台能力」包含 Observability / Evaluation / Annotation / Prompt & Context Hub / Engine / Fleet / Gateway / Sandboxes / Studio / Agent Server。问题：这些能否用 **Langfuse**（团队已用，parlant-agent 已接入 Langfuse Cloud JP）替代？
> 核对来源：Langfuse 官方文档（langfuse.com/docs，2026-12-30 抓取）：Observability（trace/sessions/users/agent graphs/dashboards/alerts）、Prompt & Skill Management、Evaluation（scores/evaluators/datasets/experiments/annotation queues/online）、AI Gateway；Langfuse × LangGraph 集成文档（`langfuse.langchain.CallbackHandler`，**无需 LangSmith 账号或 LangSmith tracing**）。

---

## 0. 一句话结论

**能替代（且推荐）**：LangSmith 的 **可观测 + 评测 + 人工标注 + 提示词管理 + 在线评测/看板告警** 这些「质量与观测」能力，Langfuse 都有对应产品能力，并且 LangGraph 原生支持用 Langfuse 的 LangChain CallbackHandler 打 trace（不需要 LangSmith）。
**不能替代（需自建/仍用 LangGraph OSS）**：**Agent Server（运行/部署时）**、**Studio（图调试/时间旅行 UI）**、**Fleet（无代码构建器）**、**Engine（自动失败→根因→PR）**、**Sandboxes / Tool Gateway**；但这些本来就不是我们计划依赖的——运行时自建在 OSS LangGraph 上，Studio 用自建 Web 工作台 + 本地 `langgraph dev` 调试，Copilot/诊断自建。**结论：把 Langfuse 作为本项目观测/评测主平台，LangSmith 仅保留可选适配器接口（Phase 0 验证）。**

---

## 1. 逐项能力对照

| LangSmith 能力 | Langfuse 对应 | 可替代性 | 本项目落点 |
|---|---|---|---|
| **Tracing / Runs / Spans**（LLM、工具、检索、自定义） | Traces / Observations（generation/span/event；OTel/SDK/LangChain callback 接入） | ✅ 完全 | `observability` context；LangGraph callbacks → Langfuse trace |
| **Threads 视图**（多轮会话） | **Sessions**（多 trace 按 session 聚合，含用户/消息顺序） | ✅ 完全 | `thread_id` → `session_id`；前端观测页深链 |
| 用户/成本视图 | Users + 成本/Token 用量、模型维度分析 | ✅ 完全 | 设置 `user_id`/metadata（tenant/channel/agent/version） |
| 图执行可视化 | **Agent Graphs**（Tree / Timeline / Graph 三视图，聚合/展开） | ✅ 基本满足 | 观测页保留自有 run 时间线（更多业务字段） |
| Dashboards / Monitoring | 自定义 Dashboards（成本/延迟/分数/用量） | ✅ 完全 | 阶段 6 与 Prometheus 看板并行 |
| Alerts | Alerts（阈值触发，Slack/GitHub Actions/Webhook） | ✅ 完全 | 告警通道按团队栈 |
| **Datasets**（examples/版本） | Datasets（含 JSON Schema、版本、从 trace 加入） | ✅ 完全 | 评测 `dataset` 可落在 Langfuse；也保留自有表做业务字段 |
| **Experiments**（离线运行/对比/重复/并发/缓存） | Experiments via UI / SDK / OTel；实验对比；CI/CD 实验 | ✅ 完全（多轮轨迹由我们的 runner 组织） | 我们的 server `quality` 做 runner（调用 runtime），结果写 Langfuse scores |
| **Evaluators**：Code（确定性规则） | Code Evaluators（Python/TS，标准库、无网络、2s、5.5MB 限制；自托管需 dispatcher） | ✅ 常规规则可替代；**复杂轨迹判定放我们 server** | 简单规则进 Langfuse code evaluator；复杂（node path/tool/state）在 server 计算后写 score |
| **Evaluators**：LLM-as-a-judge | LLM-as-a-Judge / decision-model evaluators；在线评测（采样/过滤） | ✅ 完全（需校准） | 校准集 + 多采样；judge 模型与被测模型分离 |
| **Evaluators**：Pairwise | 实验对比视图（side-by-side） | 🟡 部分（无独立 pairwise evaluator API，按对比实验实现） | 对比实验 + 人工标注队列 |
| **Human / Annotation Queues / Feedback / Corrections** | Annotation Queues、Scores via UI/API、Score Configs、User Feedback、Text scores | ✅ 基本完全 | 标注队列/用户反馈/评分配置 |
| **Online Evaluation**（生产 trace 自动评测） | Online evaluation（LLM-as-judge / code / 采样 / 过滤器） | ✅ 完全 | 线上抽样评分 + 告警 |
| **Prompt Hub / Prompt Management** | Prompt Management（版本、labels、环境、Playground、metrics、trace 关联、缓存） | ✅ 完全 | 见 §3「SSOT 约定」 |
| **Context Hub**（skills/agents bundle 版本化、环境晋级） | Prompt Management + **Skill Management（beta）** | 🟡 部分 | 我们的 skills 市场（MinIO+DB）为主；Langfuse 可做实验性托管 |
| **Engine**（生产失败检测→根因→修复建议/PR） | 无直接对应（可用 dashboards/alerts/score analytics 人工分析） | ❌ 不可替代 | 自建 `quality` 诊断 + Copilot（我们计划本来就有） |
| **Fleet**（无代码 agent builder） | 无 | ❌ 不可替代 | 我们的 Agent Studio（Web 工作台） |
| **Studio**（图可视化/时间旅行/prompt 迭代/1-click deploy） | 无（Prompt Playground 只能覆盖 prompt 迭代） | ❌ 不可替代 | 自建 Web Playground（状态检查/时间旅行/fork）+ 本地 `langgraph dev` + Studio（开发调试，免费） |
| **Agent Server / LangGraph Platform**（assistants/threads/runs/cron/webhooks/auth/MCP/A2A/队列/部署） | 无（Langfuse 是观测/评测平台，不是 agent runtime） | ❌ 不可替代 | 自建 OSS LangGraph runtime（API 形状对齐） |
| **LLM Gateway**（统一入口/花费/模型审批/护栏） | **Langfuse AI Gateway**（统一模型入口、花费控制、模型白名单、护栏/回退、网关 key、完整 trace） | ✅ 基本可替代 | 可选采用；否则用 LiteLLM/自建代理 |
| **Tool Gateway** | 无（工具授权/管理网关） | ❌ 不可替代 | 自建 tools 注册表/执行器 + 审批（已有计划） |
| **Sandboxes**（隔离执行/浏览器/文件系统） | 无 | ❌ 不可替代 | 阶段 6 自建/接入沙箱（子进程/容器/E2B 等） |
| **Frontend SDK**（useStream/生成式 UI/HITL UI） | 无（前端与观测无关） | ❌ 不可替代 | 自建 React + SSE（`shared/api/sse.ts`） |
| **LangGraph 集成** | CallbackHandler（`langfuse.langchain`）+ OTel；**无需 LangSmith 账号** | ✅ | runtime `observability/infrastructure/langfuse_tracer.py` |

图例：✅ 完全/可用；🟡 部分（需配合自建或约束）；❌ 不可替代（本项目已有替代计划）。

---

## 2. 接入方式（LangGraph → Langfuse）

1. **LangChain CallbackHandler（首选）**：`from langfuse.langchain import CallbackHandler`，把 handler 放进 LangGraph 运行 config 的 `callbacks`（`graph.astream(..., config={"callbacks": [handler], "configurable": {...}})`），每个 graph invocation 自动生成 trace；可加 `run_name`、`tags`、`metadata`、`session_id`、`user_id`。官方 LangGraph cookbook 明确：**works without a LangSmith account or LangSmith tracing**。
2. **OTel（可选/补充）**：通过 `OTEL_EXPORTER_OTLP_ENDPOINT` 指向 Langfuse OTLP（或先到 OTel Collector）；用于服务级 span（HTTP/FastAPI/DB）与 LangGraph callback 的 trace 通过 `trace_id` 关联。
3. **Scores**：server `quality` 算完的确定性/LLM 评分用 Langfuse SDK/API 回写（`trace_id` 来自 runtime 事件 `run.completed` 的 `trace_id`）；人工标注在 Langfuse Annotation Queue。
4. **Datasets/Experiments**：数据集/评分器/实验可放 Langfuse；执行器仍在我们的 server（需要驱动 runtime 多轮 thread/run），结果作为 score/experiment 回写。
5. **Prompt Management**：可选同步 Spec 中的 prompt 版本到 Langfuse 供 Playground/实验对比。
6. **告警/看板**：Langfuse Alerts + Dashboards；同时阶段 6 仍做 Prometheus（服务级 RED）与 Langfuse 互补。

**trace 命名与字段约定（与 parlant-agent 对齐）**：
- trace name：`run:{agent_id}:{node_path?}` 或 `agent:{agent_id}`；`session_id = thread_id`；`user_id = user_id/tenant`；
- tags：`agent:<id>`、`version:<v>`、`mode:draft|published`、`channel:<c>`、`source:simulate|auto_sim|online|eval`；
- metadata：`run_id`、`thread_id`、`request_id`、`definition_hash/spec_hash`、`tenant_id`；
- 根 span 终态摘要：`node_path`、`tools:[{name,ok,error}]`、`interrupts`、`model_calls`、`token_usage`、`latency_ms`、`degraded`、`empty_reply`。

---

## 3. SSOT 与注意事项

1. **Prompt 的单一事实源**：**AgentSpec 里的 prompt 才是运行期 SSOT**（编译/执行确定性，不能运行时热拉外部 prompt 导致行为不可复现）。Langfuse Prompt Management 用于：实验/对比/Playground；如要发布到生产，必须走「同步回 AgentSpec 草稿 → 发布版本」流程（导出/导入），禁止运行时直接按 label 拉取（除非显式开启且记录 prompt 版本到 trace）。
2. **上下文/技能托管**：Langfuse Skill Management（beta）可评估；我们的 `assets` 技能市场（MinIO + PG + 沙箱）仍是 SSOT。
3. **多轮评测**：Langfuse 的 experiment 粒度是 dataset item；多轮对话/轨迹评测由我们 server 的 `quality` runner 组织（一轮/会话映射 trace），把结果回写 score——与 parlant-agent doc18 结论一致。
4. **Code evaluator 限制**：Python/TS、仅标准库、无网络、2 秒、5.5MB payload；复杂判定（图节点路径、工具序列、state 断言）在 server 计算。
5. **Score Config 不可变**：先探索（TEXT）后冻结枚举，改口径走 `_v2` 名称（langfuse 实践）。
6. **LLM judge 运行位置**：Langfuse worker 用项目配置的 LLM connection（Cloud 需公网 https base URL 或可用适配器）；有重试/限流退避；注意 judge 与被测模型同源偏置；需要校准集。
7. **数据合规**：生产文本进 Cloud（团队用 JP 区域）需脱敏/PII masking；标注/数据集扩大人工访问面 → 权限与保留期约定；自托管（OSS）可选但需维护 ClickHouse/Postgres/Redis/S3 等组件。
8. **版本/许可**：Langfuse OSS 开源（自托管核心能力可用；部分企业特性如细粒度 RBAC/审计/长期保留属 EE/Cloud）；Cloud 按用量/席位。团队已有 Cloud JP 账号，成本/合规按现状评估。
9. **可移植性**：runtime 只依赖 `TracerPort` 接口，Langfuse 适配器与 LangSmith 适配器可并存（langsmith 可选），避免锁定；trace 字段/tag 约定保持中立。

---

## 4. 对原计划的调整（已同步到文档）

| 文档 | 调整 |
|---|---|
| 02 能力全景 §5/§6 | 明确「Langfuse = 观测/评测/标注/提示词管理主平台；LangSmith = 可选适配」；新增本对照文档链接 |
| 03 架构 §11 | 观测/评测以 Langfuse 为主；LangSmith 兼容仅保留 `TracerPort` 适配说明 |
| 04 阶段 0/5 | 阶段 0 Spike 增加「Langfuse LangChain CallbackHandler + LangGraph 多轮/session 验证」；阶段 5 评测中心按 Langfuse 能力落（dataset/evaluator/experiment/annotation） |
| plan/README、README、CLAUDE.md | 文档索引加入 05；架构图/技术栈标注 Langfuse 主 |

---

## 5. 建议的最终选型

- **观测/评测/标注/提示词实验**：**Langfuse**（Cloud JP 或自托管）为唯一主平台；评测 runner 在 server `quality`，评分回写 Langfuse；保留 `TracerPort` 以便未来接 LangSmith（不默认启用）。
- **Agent 运行时/部署**：自建 OSS LangGraph runtime（不依赖 LangSmith Agent Server）。
- **开发调试**：本地 `langgraph dev` + LangSmith Studio（免费本地模式，可选；不产生生产依赖）；产品内调试用自建 Web Playground（状态检查/时间旅行/fork）。
- **LLM Gateway**：可选 Langfuse AI Gateway 或 LiteLLM；**Sandboxes/Tool Gateway/Fleet/Engine** 由我们的 `tools`/`quality`/Studio 自建覆盖。

---

## 6. 来源

- Langfuse Docs Overview：https://langfuse.com/docs
- Langfuse Observability：https://langfuse.com/docs/observability/overview
- Langfuse Evaluation：https://langfuse.com/docs/evaluation/overview
- Langfuse Prompt Management：https://langfuse.com/docs/prompt-management/overview
- Langfuse × LangGraph 集成（CallbackHandler，无需 LangSmith）：https://langfuse.com/integrations/frameworks/langgraph
- LangSmith Evaluation / Studio / Agent Server（对照基准）：https://docs.langchain.com/langsmith/evaluation · https://docs.langchain.com/langsmith/studio · https://docs.langchain.com/langsmith/agent-server
