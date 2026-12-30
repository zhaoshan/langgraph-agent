# 02 · LangGraph 能力全景（2026-12 核对）

> 来源：LangChain / LangGraph 官方文档（docs.langchain.com，2026-12-30 通过本机代理抓取核对）：LangGraph overview/persistence/checkpointers/streaming/interrupts/fault-tolerance/stores/use-time-travel/graph-api*/functional-api；LangChain middleware（built-in）、agents、multi-agent、MCP、RAG、Deep Agents；LangSmith Agent Server/Assistants/Threads/Runs/Cron jobs/Webhooks/Double-texting/Auth/MCP/A2A/CLI/Application structure/deploy-overview；LangSmith Studio/Observability/Evaluation/Prompt & Context Hub/Engine/Fleet。完整链接见 §8。

LangChain 官方把开源栈分成四层，这是理解「LangGraph 能做什么」的地图：

```
┌──────────────────────────────────────────────────────────────────────────┐
│ LangSmith（平台）: Observability · Evaluation · Annotation · Prompt/Context│
│                   Hub · Engine · Fleet · Gateway · Sandboxes             │
├──────────────────────────────────────────────────────────────────────────┤
│ LangSmith Agent Server（原 LangGraph Platform/Server）: Assistants ·      │
│ Threads · Runs · Cron · Webhooks · Store · Auth · MCP/A2A · Studio       │
├──────────────────────────────────────────────────────────────────────────┤
│ Deep Agents（Agent Harness）: planning · subagents · filesystem · skills  │
│                memory · sandbox · permissions · rubric                    │
│ LangChain 1.x（Agent 框架）: create_agent · models · tools · middleware  │
├──────────────────────────────────────────────────────────────────────────┤
│ LangGraph（编排运行时）: Graph/Functional API · Persistence · Store ·     │
│ Streaming · Interrupts · Fault tolerance · Subgraphs                     │
└──────────────────────────────────────────────────────────────────────────┘
```

---

## 1. LangGraph OSS：编排运行时原语

> 本节对应的官方文档已中文化并整理到 `docs/`（目录同 parlant-agent：01-quickstart / 02-concepts / 03-production / 04-execution-chain）；索引见 [docs/README.md](../docs/README.md)。以下各小节标题下给出对应中文文档链接。

### 1.1 Graph API（`StateGraph`）

> 中文文档：[01-quickstart/01-LangGraph概览与安装](../docs/01-quickstart/01-LangGraph概览与安装.md) · [01-quickstart/02-快速入门-计算器Agent](../docs/01-quickstart/02-快速入门-计算器Agent.md) · [01-quickstart/03-图API设计思路与构建清单](../docs/01-quickstart/03-图API设计思路与构建清单.md) · [02-concepts/01-图API总览](../docs/02-concepts/01-图API总览.md) · [02-状态与Reducer](../docs/02-concepts/02-状态与Reducer.md) · [03-控制流](../docs/02-concepts/03-控制流-序列分支并行循环.md) · [04-Send与Command](../docs/02-concepts/04-Send与Command.md) · [05-节点配置](../docs/02-concepts/05-节点配置-重试超时缓存.md) · [06-子图Subgraphs](../docs/02-concepts/06-子图Subgraphs.md) · [15-函数式API](../docs/02-concepts/15-函数式API.md)

| 能力 | 说明 | 对 Agent Studio 的用途 |
|---|---|---|
| **State schema + reducers** | TypedDict/dataclass/Pydantic；字段可带 reducer（`Annotated[list, add_messages]` / operator.add / 自定义）；支持 `MessagesState`、private state、input/output schema | 「变量/状态」模块的底层：typed channels + reducer |
| **Nodes** | 普通函数 / async 函数；可返回 `Command`；可挂 `retry_policy` / `timeout` / `error_handler` / `cache_policy`；`set_node_defaults` 图级默认 | 节点类型注册表的执行基础 |
| **Edges** | 普通边、**条件边**（router 函数返回分支名/映射）、入口 `START`、出口 `END`、条件入口 | 画布连线 / 分支 / 循环 |
| **`Send`** | 动态 fan-out（map-reduce）：按 state 列表把同一节点分发多份输入 | 并行检索/批处理/多子任务 |
| **`Command`** | 一个返回值里同时更新 state 并 `goto` 目标节点；工具可返回 Command | 路由、handoff、节点动态跳转 |
| **Subgraphs** | 编译后的子图作为节点；共享 state 或独立 schema；checkpointer 自动传播；支持嵌套中断/流式 | 子流程/子 Agent 复用 |
| **Runtime context** | `context_schema` + `Runtime[Ctx]`：调用时注入模型/提示词/用户等非持久化上下文；`runtime.execution_info`（thread/run/checkpoint/retry） | 运行时配置（租户/渠道/模型选择）不污染 state |
| **Recursion limit** | 防死循环；`runtime.context` 可覆盖 | 单轮预算护栏 |
| **Node caching** | `cache_policy` 缓存节点结果 | 昂贵节点/检索缓存 |
| **Graph migrations** | 图结构变更后的 checkpoint 兼容策略 | 版本发布/回滚的 thread 兼容 |
| **Visualize** | `graph.get_graph().draw_mermaid()` / draw_png | 工作台画布预览、文档 |
| **Functional API** | `@entrypoint` / `@task`：用普通函数组合工作流，同样支持 checkpoint、`interrupt`、Command、`entrypoint` 的 durability；便于封装非 LangGraph 框架 | 导入/包装已有函数式流程 |

### 1.2 Persistence（checkpointer）

> 中文文档：[02-concepts/07-持久化与Checkpointer](../docs/02-concepts/07-持久化与Checkpointer.md) · [11-时间旅行TimeTravel](../docs/02-concepts/11-时间旅行TimeTravel.md) · [04-execution-chain/02-流式与检查点内部机制](../docs/04-execution-chain/02-流式与检查点内部机制.md)

| 能力 | 说明 | 对 Studio 的用途 |
|---|---|---|
| **Checkpointer** | 每个 super-step 保存 state 快照；`thread_id` 为持久游标；`InMemorySaver`（开发）/`PostgresSaver`（生产）；集成 MongoDB / Redis 等 | thread 状态、断点续跑、多轮记忆 |
| **Durability modes** | `async`（默认，每步异步写）/ `sync` / `exit`（仅结束时写） | 质量-性能权衡配置 |
| **`get_state` / `get_state_history` / `update_state`** | 读取当前/历史 checkpoint、`next`、tasks、interrupts；更新 state | 状态检查器、时间旅行、fork |
| **Time travel** | 从任意 checkpoint **replay** 或 **fork**（改 state 后从该点重跑）；支持 interrupt 点分叉 | Playground 的「回溯/改参重跑」 |
| **Subgraph checkpointing** | 父图带 checkpointer 自动传播；`checkpoint_ns` 区分命名空间 | 子图独立历史 |
| **Checkpoint TTL/清理** | 文档建议定时清理旧 checkpoint；Agent Server 支持配置 TTL | 存储治理 |
| **Persistence API** | `checkpointer` + `store` 两套互补持久化 | 短记忆/长记忆分离 |

### 1.3 Store（长期记忆）

> 中文文档：[02-concepts/08-长期记忆Store](../docs/02-concepts/08-长期记忆Store.md) · [13-记忆Memory](../docs/02-concepts/13-记忆Memory.md)

| 能力 | 说明 |
|---|---|
| 命名空间层级 KV | `(namespace...)` 任意长度；`put/get/delete/search/list_namespaces` |
| **语义搜索** | Store 内置向量检索（可指定嵌入字段）；支持自定义 store 后端 |
| 用法 | 跨 thread 记忆（用户偏好、画像、历史事实）；按 user/agent/tenant 命名空间隔离 |
| 在图中使用 | `compile(checkpointer=..., store=...)`；节点内读写；Agent Server 提供 Store API |

### 1.4 Streaming

> 中文文档：[02-concepts/09-流式Streaming](../docs/02-concepts/09-流式Streaming.md)

| Stream mode | 内容 |
|---|---|
| `values` | 每步后的完整 state 快照（含 `interrupts`） |
| `updates` | 每个节点后的 state 增量（含节点名） |
| `messages` | LLM token + 元数据（node/tags/metadata） |
| `custom` | 节点内 `get_stream_writer()` 写出的自定义事件 |
| `checkpoints` | checkpoint 事件（可跟踪/恢复） |
| `tasks` | 任务（节点/子图/Pregel task）开始/结束、错误 |
| `debug` | 最详细调试事件 |

- `stream_mode=[...]` 多模式并行；`subgraphs=True` 透出子图事件；`version="v2"` 统一 `StreamPart`（`type`/`ns`/`data`）；
- 前端：`useStream`、custom stream channels、join/rejoin、生成式 UI、branching chat、time travel UI、消息队列。

### 1.5 Interrupts / Human-in-the-loop

> 中文文档：[02-concepts/10-中断与人工介入Interrupts](../docs/02-concepts/10-中断与人工介入Interrupts.md)

| 能力 | 说明 |
|---|---|
| `interrupt(value, response_schema=...)` | 节点内任意位置暂停；state 持久化；`value` 为 JSON 任意 payload；`response_schema`（Pydantic/TypedDict/dataclass）校验 resume 值并给前端渲染表单（langgraph>=1.2.12） |
| `Command(resume=...)` | 恢复执行，返回值成为 `interrupt()` 的返回值；同一 `thread_id`；节点从头重跑（interrupt 之前的代码会重执行，注意副作用幂等） |
| 多中断 | `Interrupt.id` 配对多个 resume 值 |
| 常见模式 | 审批 approve/reject；review & edit state；interrupt 工具调用；校验人工输入；stream + HITL 循环 |
| 依赖 | 必须配置 checkpointer；interrupt 是**动态**的（对比静态 breakpoint） |

### 1.6 Fault tolerance / 容错

> 中文文档：[02-concepts/12-容错FaultTolerance](../docs/02-concepts/12-容错FaultTolerance.md) · [05-节点配置-重试超时缓存](../docs/02-concepts/05-节点配置-重试超时缓存.md)

| 能力 | 说明 |
|---|---|
| `RetryPolicy` | `max_attempts`/`retry_on`/backoff/jitter；默认可重试分类；按节点配置或 `set_node_defaults` |
| `TimeoutPolicy` | 节点 run_timeout / idle_timeout（`runtime.heartbeat()` 续期）；`NodeTimeoutError`（langgraph>=1.2） |
| `error_handler` | 节点重试耗尽后的处理函数，可返回 `Command` 走补偿/恢复分支（langgraph>=1.2） |
| 幂等 | 文档强调重试边界与副作用：**幂等键**、未确认视为未知 |
| Graceful shutdown | `control.request_drain(...)` 排空；`SIGTERM` hook；drain 后恢复 |
| Subgraph/LLM failures | 恢复策略分类（LLM 可恢复 vs 未预期错误） |

### 1.7 其他

> 中文文档：[01-quickstart/03-图API设计思路与构建清单](../docs/01-quickstart/03-图API设计思路与构建清单.md) · [02-concepts/14-工作流与智能体模式](../docs/02-concepts/14-工作流与智能体模式.md) · [04-execution-chain/01-执行模型Pregel](../docs/04-execution-chain/01-执行模型Pregel.md) · [03-production/03-向后兼容与图迁移](../docs/03-production/03-向后兼容与图迁移.md) · [03-production/01-本地服务与测试](../docs/03-production/01-本地服务与测试.md) · [02-应用结构与部署](../docs/03-production/02-应用结构与部署.md) · [04-图可视化](../docs/03-production/04-图可视化.md) · [05-可观测性](../docs/03-production/05-可观测性.md)

- **Graph API 构建清单**：设计 state、控制流（Send/Command）、节点选项的决策清单。
- **Functional API**：checkpointing、resume 规则、常见陷阱（适合包其它框架）。
- **Backward compatibility**：生产更新图代码而不破坏 in-flight runs。
- **LangGraph runtime（Pregel）**：BSP/super-step 执行模型、并发节点执行、任务队列与 checkpoint 交互。

---

## 2. LangChain 1.x：Agent 框架与中间件

### 2.1 核心组件

- **`create_agent(model, tools, system_prompt/prompt, middleware, response_format, state_schema, context_schema, ...)`**：模型-工具循环 Agent（ReAct 型）的可配置 harness；可定制 state/context。
- **Models**：`init_chat_model` 统一多家 provider（OpenAI/Anthropic/Google/AWS/NVIDIA/HF/Ollama/Groq/Fireworks/…）；工具调用、结构化输出、多模态、reasoning。
- **Tools**：`@tool` 函数、HTTP/集成工具、内置工具目录、工具错误/重试/选择器/搜索、工具调用限额；**MCP**（`langchain.mcp`：tools/connections/auth，支持 bearer/OAuth 2.1/按用户凭据）。
- **Messages / Structured output / Streaming / Short-term memory / Runtime / Guardrails / HITL / Long-term memory / Context engineering**。
- **多 Agent 模式**：subagents（子 Agent 作为工具）、handoffs、router、skills、custom workflow；migrate 自 `langgraph-supervisor` → subagents 模式。

### 2.2 内置 Middleware（22 个，`langchain.agents.middleware`）

| 类别 | Middleware |
|---|---|
| 弹性/错误 | Tool error、Tool retry、Model retry、Model fallback、Model refusal |
| 上下文/记忆 | Summarization（超 token 自动摘要）、Context editing（裁剪/清理工具调用）、Filesystem（长期记忆/文件）、File search（Glob/Grep） |
| 预算/治理 | Model call limit、Tool call limit、PII detection、Auto mode（决策模型拦截高风险工具调用）、Model router（按 run 选模型） |
| 工具治理 | LLM tool selector（先选工具再调主模型）、Tool search（按需发现延迟工具）、LLM tool emulator（测试用） |
| 任务/协作 | To-do list（规划跟踪）、Subagent（spawn 子 Agent）、Rubric grading（LLM-as-judge 自评迭代） |
| 人工/执行 | Human-in-the-loop（工具调用审批）、Shell tool（持久 shell 会话） |

- 自定义 middleware：`before_model` / `after_model` / `wrap_model_call` / `wrap_tool_call` 等生命周期 hook；是 1.x 最主要的扩展点。
- 版本注意：`ToolErrorMiddleware` 需 langchain>=1.3.14；默认重试分类在 1.3.16 调整。

### 2.3 RAG 栈

Document loaders · Text splitters（递归/token/结构感知/语义/小到大）· Embeddings · Vector stores · Retrievers · 检索优化（metadata 过滤、query transform、hybrid、MMR、rerank）· LangGraph agentic RAG 教程（自定义检索 Agent：决定何时搜/直接答）。

### 2.4 Deep Agents（`create_deep_agent`）

Agent harness：规划/任务清单、**Subagents**（同步/异步后台/动态）、**Filesystem backends**（虚拟/路由/策略）、**Skills**、**Memory**、Context engineering、**Sandboxes**（隔离代码执行）、**Browser use**、Interpreters（轻代码/工具编排）、**Permissions**（声明式文件权限规则）、Multimodal、Rubric grading、HITL、Streaming、Fault tolerance（rate limit/retry/fallback）、交付协议 **AG-UI / ACP**、前端模式（subagent streaming/todo list/sandbox UI）。

> **本项目落点（正式纳入规划）**：作为 `deep_agent` 节点类型接入（`deepagents` OSS SDK，`create_deep_agent`）——阶段 3 v1（同步子 Agent/state·store·受限 filesystem backend/permissions/skills/memory/HITL/rubric/流式），阶段 6 沙箱，阶段 7 异步子 Agent/Browser/Interpreters/AG-UI·ACP。设计契约见 `plan/03-架构与核心设计.md` §5.6 / §9.1，中文文档见 `docs/02-concepts/16-DeepAgents.md`。

---

## 3. LangSmith Agent Server（原 LangGraph Platform / LangGraph Server）

### 3.1 应用形态与 CLI

- **`langgraph.json`**：`dependencies` / `graphs`（一个部署可挂多个图，graph id 即默认 assistant id）/ `env` / `python_version` / `node_version` / `dockerfile_lines` / `http`（自定义路由 app）/ `auth`（认证回调）/ store/checkpointer 配置等。
- **LangGraph CLI**：`langgraph dev`（本地服务 + Studio 连接）、`build`、`up`（本地容器栈）、`deploy`、`dockerfile`。
- **图加载**：导出已编译 `CompiledGraph`（推荐，启动一次、复用）或工厂函数（按 assistant 配置每次构建）；**checkpointer/store 由服务器注入**，图代码不要自配。
- **框架无关**：任何框架可用 Functional API 或 `deployments-wrap-sdk` 包装部署。

### 3.2 运行时概念

| 概念 | 能力 |
|---|---|
| **Assistants** | 图的配置实例（instructions/model/tools/配置），**可版本化**；一个 graph 可有多个 assistant；按 assistant_id 选择 |
| **Threads** | 持久对话/状态（checkpointer 支撑）；创建/列出/检查/批量读 state、history；`thread_id` 即 LangGraph thread |
| **Runs** | 在 thread 上执行 assistant：创建（输入/assistant/config/context）、后台执行、轮询、流式 `/stream`、取消、加入（join）、状态（pending/running/success/error/interrupted/timeout） |
| **Cron jobs** | 定时触发 assistant（stateless 或 on-thread）；线程清理策略；cron API |
| **Webhooks** | run 完成等事件回调；payload 状态值；签名安全；自定义 headers；目标限制；禁用开关 |
| **Double-texting** | 同一 thread 并发新输入策略：`enqueue`（默认）/`reject`/`interrupt`/`rollback` |
| **Store API** | 长期记忆的 HTTP/SDK 访问（namespaces、语义搜索） |
| **Streaming** | SSE；stream modes（values/updates/messages/custom/…）；`/stream` 连接转发 pubsub 事件 |
| **MCP endpoint** | 把 Agent 作为 MCP 工具暴露（输入/输出 schema、用户级 MCP 工具、认证、session 行为） |
| **A2A endpoint** | Agent-to-Agent 协议（agent card discovery、任务历史、interrupts、分布式 tracing、A2UI v0.9、文件 parts） |

### 3.3 服务端能力与定制

- **Auth & access control**：认证（Agent authentication / MCP / OAuth2 IdP）+ 授权（`@auth.on` 资源级 handler，支持 thread/run/assistant/store/cron 等资源与 action 过滤；单属主/权限模型）。
- **Server customization**：缓存、自定义 store / checkpointer（如 MongoDB）、lifespan hooks、middleware、自定义路由、加密（encryption）、可配置 headers/logs。
- **TTL**：threads / checkpoints / store items 过期。
- **Semantic search**：store 语义检索配置。
- **数据层**：Postgres（核心资源：assistants/threads/runs/crons + checkpoints + store）+ Redis（队列信号/取消/流式 pubsub，仅短暂数据）；**任务队列**：API server 入队 → queue worker 租约执行 → 写 checkpoint → 发布事件。
- **部署形态**：single host（API 自带队列）/ split API & queue（`queue.enabled: true`，独立扩缩）/ distributed runtime（编排与执行分离）；每 worker 并发 `N_JOBS_PER_WORKER`（默认 10）；同 thread 串行（最多 1 run）。
- **部署选项**：LangSmith Cloud（全托管，Plus/Enterprise）、Hybrid（LangChain 管控制面，数据面在自己 VPC）、self-hosted with control plane（Enterprise，K8s）、**Standalone Agent Server**（仅运行时，Docker/Compose/K8s，自备 Postgres/Redis 与 LangSmith license，无控制面）。
- **Studio**：图可视化、运行/交互（graph 模式、chat 模式）、assistants/threads 管理、prompt 迭代、数据集实验、**time travel 调试**、1-click deploy、**no-code agent 构建**（描述 → Engine 起草配置）。
- **RemoteGraph / SDK**：`langgraph-sdk`（Python/JS）客户端；RemoteGraph 把已部署图当本地图调用。

---

## 4. LangSmith 平台能力

| 域 | 能力 |
|---|---|
| **Observability** | trace/run/thread 视图、过滤/搜索、监控看板、insights、规则告警；跨框架 |
| **Evaluation** | 离线：Datasets（examples）/ Evaluators（human / code / LLM-as-judge / pairwise）/ Experiments（repetitions、concurrency、caching）/ 对比分析；在线：在线评测器（LLM judge/规则，可按 run 或 thread、采样/过滤）、监控告警；反馈闭环（失败 trace → dataset） |
| **Annotation** | Annotation Queues（人工标注）、Score Configs、Feedback/Corrections |
| **Prompt & Context Hub** | Prompts（版本化模板、tags/commit、webhook、Prompt Hub、Playground）；Contexts（instructions + tools 的版本化 bundle，环境晋级，skills/agents，SDK 管理，commit webhooks） |
| **Engine** | 生产 trace 中检测反复失败 → 诊断根因 → 给修复建议（可开 PR）；recommendation 生命周期、成本控制、分析级别 |
| **Fleet** | 无代码 Agent 构建器（模板/集成/例行自动化） |
| **Gateway / Sandbox** | LLM Gateway、Tool Gateway、Sandboxes（隔离执行/浏览器/文件系统/卷/网络日志，供 Agent 使用） |
| **前端 SDK** | `useStream`、生成式 UI（controlled/declarative/open-ended）、branching chat、time travel、HITL UI、message queues、join/rejoin streams、AI Elements/CopilotKit/assistant-ui 集成 |

---

## 5. 能力 → Agent Studio 的「用/建」决策

| 能力域 | LangGraph 生态提供 | Studio 决策 |
|---|---|---|
| 图编排/状态/分支/循环/子图 | ✅ OSS | **直接用** |
| Checkpoint/thread/时间旅行 | ✅ OSS + 多种后端 | **直接用**（Postgres） |
| Store 长期记忆 + 语义搜索 | ✅ OSS | **直接用**（Postgres/pgvector） |
| Streaming（7 种 mode） | ✅ OSS | **直接用**，自定义 SSE 协议层 |
| Interrupt / HITL | ✅ OSS | **直接用**，外加审批中心 UI |
| 重试/超时/错误处理/幂等/graceful drain | ✅ OSS | **直接用** |
| Middleware / 护栏 / 摘要 / PII / 限额 | ✅ LangChain | **直接用 + 配置化 UI** |
| MCP / RAG / 工具 | ✅ LangChain | **直接用 + 注册表/市场** |
| Assistants/Threads/Runs/Cron/Webhooks/Auth/MCP/A2A | ✅ Agent Server（需许可/部署） | **API 形状对齐**；首期自建 OSS runtime；可评估切换 |
| Studio 调试 | ✅ LangSmith Studio | 用 `langgraph dev` 本地调试；自建 Web 工作台为产品形态 |
| Trace/Eval/Dataset/Annotation/Prompt Hub | ✅ LangSmith（Cloud/自托管） | **Langfuse 替代为主**（团队已用；trace/session/dataset/experiment/evaluator/annotation/prompt 全对应）→ 见 [05 对照文档](./05-LangSmith与Langfuse能力对照.md)；评测 runner 自建并回写 Langfuse score |
| Agent Specification / 编译器 / 画布 | ❌ 无（LangGraph 是代码优先） | **自建**（本项目核心价值） |
| 定义层版本/发布/回滚/差异/草稿隔离 | ❌ 无（Assistants 仅部分） | **自建**（参照 parlant-agent） |
| 静态审计 / Copilot / 诊断 / 自动仿真 | ❌ 无 | **自建**（参照 parlant-agent） |
| Widget/渠道/BFF/台账/Authz/多租户 | ❌ 无（Agent Server 有 auth 但不是业务 BFF） | **自建**（参照 parlant-agent） |

---

## 6. 版本与许可注意（影响架构选型）

- **LangGraph 1.0**（2025-10）与 LangChain 1.0 同步发布：1.0 主打稳定与无破坏性变更；1.x 持续新增（如 langgraph>=1.2 的 node timeout/error_handler、>=1.2.12 的 interrupt `response_schema`）→ **锁版本 + 适配层 + 回归**。
- **LangSmith Agent Server 商业边界**：Cloud 部署需 Plus/Enterprise；self-hosted with control plane 需 Enterprise；Standalone 需自带 Postgres/Redis + LangSmith license。
- **OSS 路线**：`langgraph`（开源）+ `langchain`（开源）+ 常用 checkpointer/store 包均为开源；`langgraph dev` + Studio 本地调试免费；生产自建 FastAPI runtime 无 license 依赖。
- **推荐**：核心自建在 OSS LangGraph 上；**观测/评测/标注/提示词管理用 Langfuse 为主平台**（LangGraph 通过 `langfuse.langchain.CallbackHandler` 打 trace，不需要 LangSmith 账号）；**LangSmith 仅保留可选适配**（`TracerPort`，不默认启用）。LangSmith 的 **Agent Server / Studio / Fleet / Engine / Sandboxes** 无 Langfuse 对应物，但本项目已计划自建替代（runtime、Web 工作台、Copilot/诊断）——详见 [05 LangSmith 与 Langfuse 能力对照](./05-LangSmith与Langfuse能力对照.md)。

---

## 7. 对 Studio 最有价值的 10 个原语（落地优先级）

1. `StateGraph` + typed state/reducers + 条件边 → 图工作台内核
2. `Command` / `Send` → 路由与并行扇出
3. Checkpointer（`thread_id` / `get_state_history` / `update_state`）→ 会话与状态检查
4. `interrupt()` + `Command(resume=…)` + `response_schema` → 审批/人工协同
5. `astream(stream_mode=[...], subgraphs=True, version="v2")` → SSE 协议
6. `create_agent` + middleware（summarization/hitl/retry/fallback/call limit/PII/context editing）→ 可配置护栏/弹性
7. `Store`（namespaces + 语义搜索）→ 长期记忆
8. RetryPolicy / TimeoutPolicy / error_handler / `cache_policy` → 生产可靠性
9. Subgraphs + subagent 模式 → 多 Agent 组合
10. OTel/callbacks（LangSmith 或 Langfuse）→ 每 run trace

---

## 8. 来源（2026-12-30 抓取）

- LangGraph overview：https://docs.langchain.com/oss/python/langgraph/overview
- Persistence / Checkpointers：https://docs.langchain.com/oss/python/langgraph/persistence · https://docs.langchain.com/oss/python/langgraph/checkpointers
- Stores：https://docs.langchain.com/oss/python/langgraph/stores
- Streaming：https://docs.langchain.com/oss/python/langgraph/streaming
- Interrupts：https://docs.langchain.com/oss/python/langgraph/interrupts
- Time travel：https://docs.langchain.com/oss/python/langgraph/use-time-travel
- Fault tolerance：https://docs.langchain.com/oss/python/langgraph/fault-tolerance
- Graph API：https://docs.langchain.com/oss/python/langgraph/graph-api · graph-api-state · graph-api-control-flow · graph-api-send-command · graph-api-nodes · graph-api-visualize
- Functional API：https://docs.langchain.com/oss/python/langgraph/functional-api
- Subgraphs：https://docs.langchain.com/oss/python/langgraph/use-subgraphs
- LangChain middleware（built-in）：https://docs.langchain.com/oss/python/langchain/middleware/built-in
- LangChain agents / multi-agent / MCP / RAG：https://docs.langchain.com/oss/python/langchain/agents · /multi-agent/index · /mcp/index · /knowledge-base
- Deep Agents：https://docs.langchain.com/oss/python/deepagents/overview
- Agent Server：https://docs.langchain.com/langsmith/agent-server
- Assistants/Threads/Runs/Cron/Webhooks/Double-texting/Auth/MCP/A2A：https://docs.langchain.com/langsmith/assistants · /use-threads · /runs · /cron-jobs · /use-webhooks · /double-texting · /auth · /server-mcp · /server-a2a
- Application structure / CLI / Deploy：https://docs.langchain.com/langsmith/application-structure · /cli · /deploy-overview
- Studio：https://docs.langchain.com/langsmith/studio
- Observability / Evaluation / Prompt & Context Hub / Engine / Fleet：https://docs.langchain.com/langsmith/observability · /evaluation · /prompt-context-hub · /engine · /fleet/index
