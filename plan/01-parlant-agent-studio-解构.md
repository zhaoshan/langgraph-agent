# 01 · parlant-agent Agent Studio 解构

> 阅读对象：`/Users/zhaoshan/workspace/parlant-agent`（CLAUDE.md、README、docs/、design/agentstudio/、plan/、三应用源码）
> 目的：抽清「Agent Studio」的产品形态、分层边界、核心设计模式，以及哪些是 Parlant 引擎特定项（不能平移）。

---

## 1. 系统定位与三应用架构

围绕 **Parlant v3.3.1** 搭建的「可配置、可调度、可观测」生产级客服 Agent 系统。
**`agent-definition.json` 是 Agent 配置的单一事实源**（schema：`parlant-agent-runtime/app/models/definition.py`）。

```
parlant-agent-web ──REST/SSE──> parlant-agent-server :8081 ──HTTP/SSE──> parlant-agent-runtime :8000
                                   │ 定义层（Mongo，server 独占写）+ 技能/诊断/仿真/平台配置（MySQL + MinIO）
                                   └─ 台账（MySQL：user_sessions / session_messages 等）
```

| 应用 | 定位 | 端口 | 关键点 |
|---|---|---|---|
| **parlant-agent-web** | 统一前端：Agent 首页 + 侧栏工作台（构建/技能市场/渠道部署/模拟对话/自动仿真/追踪与观测/系统设置）+ `/console` 坐席台 | 5173 | Vite + React 19 + TS + Tailwind v4 + zustand + router 7 |
| **parlant-agent-server** | BFF/元数据服务：定义层**独占写** + 发布编排 + 会话代理 + SSE 透传；前端唯一入口 | 8081 | FastAPI 独立进程；JWT/IAM 鉴权、CORS、内部 token |
| **parlant-agent-runtime** | 执行引擎：`p.Server()` 加载 Agent，调度引擎（问答/旅程/工具）；不直接面向前端 | 8000 + 8818（工具） | FastAPI 包装；AgentLoader/Registry；多 pod worker |

**关键设计决策**
1. **执行与元数据分离**：runtime 只装载定义 → 执行；定义层 Mongo 由 server 独占写；发布时 server 推 runtime 热加载；runtime 启动时反向拉 published。
2. **问答全链路经 server 代理**：web 不直连 runtime；SSE 透传；鉴权/CORS/内部 token 集中在 server。
3. **配置与运行分离**：定义层 Source of Truth → runtime 加载器转换为 Parlant 实体（Agent/Guideline/Journey/Variable/Glossary/CannedResponse/Tool/Retriever）。
4. **版本化实例**：`{agent_id}@{version}` 与 `@draft` 隔离；发布即切指针，不做全量 fan-out；热加载后台补评估。
5. **会话/客户/变量 store 共享 Mongo**；台账在 MySQL；技能/artifact 在 MinIO。

---

## 2. Agent Studio 前端能力地图

### 2.1 页面（`parlant-agent-web/src/pages`）

| 页面 | 能力 |
|---|---|
| Home | Agent 列表/创建（描述生成/导入 JSON/模板）、标签与搜索 |
| **Build** | 11 模块构建工作台（见 2.2）；顶部 ctxbar：未发布徽标、版本、导出 JSON、试跑、保存草稿、发布 |
| Versions | 版本列表、发布、回滚、删除、差异对比（DiffList） |
| Simulate | 模拟对话（draft/published 切换、变量覆盖、SSE 流式、trace 跳转） |
| AutoSim | 自动仿真（客户模拟器脚本 CRUD、多次执行、逐轮历史、trace 跳转） |
| Deploy | Web Widget 部署实例（key/域名白名单/外观/嵌入代码/预览/会话统计） |
| Skills | 技能市场（预置/手动/zip 导入、输出契约、预检、试运行） |
| Observability | 按轮查看 trace、链路跳转 Langfuse、artifact 查看/下载、会话诊断 |
| Console | 人工坐席台（handoff 队列、认领/交还/接管） |
| Settings | 平台配置、Authz/IAM 相关 |

### 2.2 构建工作台 11 模块（`design/agentstudio/02-build-modules-design.md`）

统一骨架：**comp-nav（196px）｜ list-pane ｜ inspector（400px，随选中变化）**，编辑即草稿。
- 三分组：**Agent 定义**（基础信息 / 边界与开场白）、**上下文工程组件**（指南 / 旅程 / 变量 / 术语表 / 预设话术 / 工具 / 检索器）、**高级**（关系 / 观察）。
- 复杂实体用 **列表 + 检查器**（指南/旅程）；简单实体倾向 **表格 + 行内编辑**（变量/术语/话术/工具/检索器/关系）。
- 旅程有**画布**（节点色编码 chat=靛蓝 · tool=绿 · fork=琥珀 · 终态=深灰；点阵网格 + 条件转移线 + 校验条 + 布局持久化 `journey_layout`）。
- 字段级审计结论：区分「**生效**」与「**schema-only（v3.3.1 引擎未消费）**」字段（如 journey business_goal、state retrievers、transition response_mode 等）。

---

## 3. Agent 定义模型（定义层）

`agent-definition.json` / `AgentDefinition`（`runtime/app/models/definition.py`，全字段可选、`extra="ignore"`、值语义校验）：

| 组件 | 模型 | 关键字段 |
|---|---|---|
| Agent | `AgentDef` + `Boundary` + `Utterances` | id/name/description/composition_mode(fluid/strict/loose)/default_language/boundary(allowed/prohibited/emergency_action)/utterances(greeting/preamble/fallbacks) |
| 指南 | `GuidelineDef` | condition / action / criticality(low/medium/high) / priority / enabled / track / composition_mode / journey_ids / canned_responses / tools / **retrievers** / variable_conditions / variable_updates_on_match / labels |
| 旅程 | `JourneyDef` / `StateDef` / `TransitionDef` | entry_node / triggers / priority / states[]（type=chat/tool/fork、chat_state、tool_instruction、tool_state、transitions、variable_updates_on_enter/exit、canned_responses、retrievers） |
| 变量 | `VariableDef` | name / type / default_value / allowed_values / freshness_rules / tool / bound_to |
| 术语表 | `TermDef` | name / synonyms / description / bound_to |
| 预设话术 | `CannedResponseDef` | template / title / signals / usage_context / field_dependencies |
| 工具 | `Tools` | id/name/description/source(builtin/remote)/type/url/input_schema/input_fields/timeout_seconds/retry/consequential |
| 检索器 | `Retrievers` | initialized / context_min_score_default / retrievers[]（type=ragflow_http、endpoint、api_key、dataset_ids、top_k、min_score、fetch_limit、min_query_length、timeout_seconds、global、status） |
| 关系 | `relationships[]` | source / kind（entailment/priority/dependency/disambiguation）/ target |
| 观察 | `observations[]` | 与指南同构（观察性） |
| 证据融合 | `EvidenceFusionConfig` | enabled/min_final_score/top_k/weights(alpha/beta/gamma/delta)/use_embedding/use_llm_judge/use_llm_rerank/conflict_tolerance/max_items/max_item_chars/max_prompt_chars/... |

### 3.1 执行语义（`docs/04-execution-chain/01-业务执行链路总览.md`）

```
用户消息 → 创建事件(鉴权/审核) → Session.process()
  → 准备循环（可迭代多轮）：
      ① 指南/旅程匹配（LLM 分批评估 condition）
      ② 关系解析（蕴含/优先级/依赖/消歧）
      ③ 工具调用 + 检索器（结果可能触发下一轮迭代）
      ④ 判定 prepared_to_respond
  → 组装最终 Prompt（identity/guidelines/变量/术语/工具结果/shots/history）
  → LLM 生成（含 revision 自我修订）
  → 事件发射（status/message/tool，带 trace_id）→ SSE
```

- **指南匹配**：LLM 按 batch 评估 condition（generic 批次 + journey 专属批次），单轮 23~28 次 LLM 调用、prompt ~30K 字符（`docs/dev-process/08`）。
- **旅程**：状态持久化在 session（`journey_paths`）；fork 分支依赖 `reachable_follow_ups`（SDK 启动评估产出，热加载需后台补评估，缓存 `parlant-data/evaluation_cache.json`，实测可达 8 分钟）。
- **变量**：工具写变量后由 `extensions/variable_refresh.py` 在下轮迭代前刷新快照；客户级变量覆盖（共享 Mongo `ContextVariableStore`）。
- **证据融合**：仅检索器 / `tavily_search` / `evidence_fusion=true` 的 `invoke_skill` 参与；归一化/去重/embedding 打分/阈值/LLM 冲突判定/预算截断。
- **工具**：内置（journey_node_counter / variable_update / tavily_search）+ remote HTTP 工具（按实例命名空间隔离）+ `invoke_skill`（script/LLM 两种模式）。
- **人工转交**：`transfer_to_human` 工具把 session mode 改为 manual，引擎停止自动回复；handoff API 认领/交还/队列 + `/console`。

### 3.2 版本与草稿

- 草稿槽 / 版本向前发布 / 回滚 / 删除 / 差异对比；`@draft` 独立实例隔离试跑 + 指纹变更自动重载；
- 发布门禁 `load(wait_eval=true)`（评估 failed/blocked 不切指针）；每 agent 发布锁（Redis 409/503）；
- 共享评估缓存（发布版 → MinIO 内容寻址快照；草稿 → Redis 短 TTL + fingerprint 隔离）；
- 发布时复用草稿评估结果的优化尚未做（publish 需重评 ~4min）。

---

## 4. Server BFF 能力清单（`parlant-agent-server/app`）

| 域 | 路由/服务 | 能力 |
|---|---|---|
| 定义与版本 | `routers/agents.py` + `services/agents.py` | 列表/创建/详情/删除；草稿保存；版本列表；发布/回滚/删版本；静态审计 `POST /{id}/audit`；eval-status；journey layout 读写；严格 ID 冲突校验 |
| 配置 Copilot | `routers/agent_config.py` + `services/agent_config_copilot.py` | create（描述→完整定义）/ repair（会话证据→最小变更）；proposal 持久化；对话/确认状态机；`base_definition_hash` 并发保护；只写草稿 |
| 会话与台账 | `routers/sessions.py` + `services/sessions.py` | 客户 CRUD；会话创建/列表/关闭/删除；事件发送；消息列表；SSE 透传；handoff claim/return/queue；台账落库与有效性判定 |
| 仿真 | `routers/simulations.py` + `services/simulation.py` | sim_config CRUD；sim_run 后台执行（客户模拟器 LLM 严格 JSON）；stop；恢复中断任务 |
| 技能 | `routers/skills.py` + `services/skills.py`/`skill_contract.py` | 技能市场 CRUD/zip 导入/预检/试运行/文件/下载；输出契约；系统技能（`scope=system`，如 `agent_config_architect`、诊断 SOP） |
| 诊断 | `routers/diagnosis.py` + `services/diagnosis.py` | 异步会话诊断（逐轮问题与证据、误报过滤） |
| 观测 | `routers/traces.py` + `services/trace_artifacts.py` | trace 详情、artifact 列表/读取（MinIO + MySQL TTL） |
| 渠道 | `routers/widget.py` | widget_admin（CRUD）+ widget_public（init/events/messages/stream，key + 域名白名单 + HMAC） |
| 设置/鉴权 | `routers/settings.py`、`authz/` | 平台配置；Provider（dev/gateway）+ 权限点 + 中间件；JWT/SSO hub/静默刷新；token-version |
| 内部 | `routers/internal/*` | agents/sessions/skills/artifacts/settings/eval_cache（runtime ↔ server，X-Internal-Token） |

**服务侧基础设施**：`publish_lock`（Redis）、`task_lease`（多副本后台任务租约）、`eval_cache`（MinIO 快照）、`agent_config_validation`、`definition_audit`（确定性规则）、`instance_ids`（`@` 后缀隔离）。
**数据**：Mongo `agent_definitions`；MySQL `user_sessions`/`session_messages`/`skills`/`session_diagnoses`/`sim_configs`/`sim_runs`/`agent_config_proposals`/`platform_settings`/`trace_artifacts`；MinIO 技能包/artifact/eval-cache。

---

## 5. Runtime 能力清单（`parlant-agent-runtime/app`）

| 域 | 模块 | 能力 |
|---|---|---|
| 加载/构建 | `core/loader.py`、`core/builder.py`、`core/unloader.py` | `agent-definition.json` → Parlant 实体；显式传 id（`jny_*`/`sta_*`，带 `@` 后缀实例隔离）；tool 节点补建 REEVALUATION 关系 |
| 注册/调度 | `services/agent_registry.py`、`engine_runtime.py` | `{agent_id}@{version}` / `@draft` 实例；按需加载（single-flight + 容量上限）；健康探活 |
| 会话执行 | `services/session_worker.py`、`session_state.py`、`turn_ledger.py`、`reconciler` | Redis Streams + consumer group + XAUTOCLAIM + DLQ；会话租约 + fencing（Mongo `processing_epoch`）；权威游标 `processed_offset`；同会话 FIFO + turn 边界；跨 pod 计数（Redis INCR）；turn ledger 幂等落库 |
| 评估缓存 | `services/eval_cache_sync.py`、`eval_status.py`、`patches/eval_cache_namespace.py` 等 | MinIO/Redis 共享评估缓存；热点指纹隔离 |
| 扩展 | `extensions/retrieval.py`、`evidence_fusion.py`、`variable_refresh.py`、`observability/*` | 非 global 检索器按指南/旅程状态命中触发；证据融合（服务层 `services/evidence_fusion.py` 等）；变量刷新；EngineHooks/turn_meta |
| 补丁层 | `patches/*`（`patch_guard.py` 锚点校验） | litellm 惰性导入、OTel console 开关、next_step、do_generate、tool/span enrichment、tool payload 限制、on-demand loading、session_runtime、atomic json、deterministic variables、journey hash、eval model split 等 |
| 工具 | `services/builtin_tools.py`、`http_tools.py`、`skill_runner.py` | 内置/remote HTTP/技能执行（script/LLM 模式、输出截断、结构化错误码） |
| 检索 | `services/ragflow_retriever.py`、`evidence_normalize.py`、`evidence_judge.py` | RAGFlow HTTP 检索；证据归一化/冲突判定 |
| 控制面 | `routers/engine_control.py`、`routers/app_setup.py`、`services/runtime_health.py` | `/internal/*` load/unload/list/health；启动拉取 published；降级示例 |

**观测**：Langfuse OTLP（每轮一根 `process` 根 span；root metadata 含 matched/resolved guideline ids、journey_paths、tool_calls、degraded、latency、empty_reply、iteration_count）；tool/retriever/skill/evidence_fusion span；artifact 原始结果归档。

---

## 6. 质量与治理闭环

```
定义静态审计(确定性规则) ─┐
模拟对话 / 自动仿真(客户模拟器) ─┼─> 会话诊断(异步, 逐轮证据) ─> Copilot repair 提案(diff) ─> 人工确认 ─> 草稿 ─> 发布门禁
观测(trace/artifact/Langfuse) ─┘                                                          │
                                                                                  评测/数据集/实验（doc18 方案，未全落地）
```

- 规格与 AC：`docs/specs/*.md`（evidence-fusion / auto-simulation / session-diagnosis / variable-refresh / definition-static-audit / agent-config-copilot / runtime-multi-pod / skill-invoke-execution / web-widget-origin-whitelist 等）。
- 工程化 Harness：`.claude/rules/`（testing/engineering-standards/architecture-*/api-contracts/observability-release）+ `.claude/hooks/`（pre-bash-guard / post-edit-check / stop-delivery-gate / session-start）+ `.claude/commands/`（feature-spec / acceptance-review / quality-gate / security-scan / deploy-check）。
- 待完善（doc 13）：输入审核、限流/配额、业务审计、多 pod/HA 收尾、Prometheus/告警；版本×渠道矩阵、钉钉/飞书、IAM 激活与租户；平台级技能、自动仿真回归、技能治理、前端体验。

---

## 7. 值得复用的设计模式（保留）

1. **定义单一事实源 + 草稿/版本/发布/回滚/差异**：配置即数据，发布即指针切换，可回滚、可审计。
2. **配置与执行分离 + 版本化实例**：runtime 按 `{agent_id}@{version}` / `@draft` 编译加载；热加载/按需加载；草稿试跑不污染线上。
3. **三应用分层 + 前端唯一入口**：web → BFF → runtime；SSE 透传 + 旁路落台账；鉴权/CORS 集中。
4. **上下文工程组件化 + 可解释**：每轮 trace 的终态摘要（命中规则/路径/工具/耗时/降级）、artifact 原始结果。
5. **质量闭环**：静态审计 → 模拟 → 自动仿真 → 诊断 → Copilot 提案 → 人工确认 → 发布门禁。
6. **扩展点**：系统技能（Copilot/诊断 SOP）+ 技能市场 `invoke_skill` + 证据融合 + 观测 hooks。
7. **人工协同**：转人工/坐席台/队列/认领交还。
8. **渠道与部署**：Widget 渠道（key/白名单/外观/统计）；版本×渠道矩阵（规划）。
9. **生产化底座**：Redis Streams + 租约 + fencing + 权威游标 + DLQ + reconciler；发布锁；共享存储；按需加载容量上限；多副本任务租约。
10. **工程化 Harness**：EARS AC + AC→可执行测试 + 质量门禁 + 升级平移 SOP（`patch_guard` 锚点校验）。

---

## 8. Parlant 引擎特定、不能平移的项（替换/丢弃）

| # | Parlant 实现 | 为什么不能平移 | LangGraph 版替代 |
|---|---|---|---|
| 1 | **Guideline LLM 批量匹配**（condition/action 语义评估、23~28 次 LLM/轮、30K prompt、优先级/严重级别） | LangGraph 无内置语义规则匹配；运行时成本高、非确定 | **决策节点（router）**：把 NL 规则编译为结构化输出路由（一次 LLM 调用选分支）；简单规则用 `condition`（确定性表达式）；安全/合规规则用 middleware/guardrail |
| 2 | **Journey 状态机 + fork 评估**（`reachable_follow_ups`、后台补评估、`evaluation_cache` 8min、REEVALUATION 关系） | Parlant 特有：运行时 LLM 评估分叉可达性 | **显式图**：节点/条件边/Command；编译期校验可达性/入口/死边；无运行时评估、无评估缓存 |
| 3 | **SDK patches 层**（litellm/opentelemetry/next_step/do_generate/journey_hash/on_demand_loading… 锚点守卫） | 针对 Parlant 源码的 hack，升级即碎 | **一等 API**：middleware、custom node、callbacks、`context_schema`、stream modes、error_handler；无需补丁 |
| 4 | **EngineHooks / span_enrichment / span 插桩** | Parlant 引擎内部插桩 | LangGraph callbacks / OTel / Langfuse-LangChain 集成 + 自定义 middleware 埋点 |
| 5 | **Variable 工具写入 + variable_refresh 快照** | Parlant 变量上下文刷新机制 | **State channels（typed + reducer）** 显式传递；长期记忆用 **Store**；runtime context 传请求级参数 |
| 6 | **证据融合**（归一化/embedding 打分/LLM 冲突判定/预算截断） | 实现绑定 Parlant 检索器/工具事件 | **检索节点 + grading/rerank**（agentic RAG 模式）+ 可复用的 fusion 节点/函数；保留同样的权重/阈值/预算配置语义 |
| 7 | **Relationships / Observations**（蕴含/优先级/依赖/消歧；观察性指南） | Parlant 关系解析器语义 | 优先级用路由顺序/条件边/Command；观察性规则用 guardrail middleware 或观测节点 |
| 8 | **Glossary / Canned Responses** | 绑定 Parlant 消息组装与组合模式 | 术语表 → 系统提示模板片段/变量；预设话术 → 模板节点或提示模板库 |
| 9 | **Parlant 实体存储陷阱**（transient core store、先建 customer 再建 session、事件 DTO 结构、热加载评估阻塞） | Parlant 内部约束 | LangGraph **checkpointer/store 原生持久化**；thread_id 显式；事件模型自定义统一 |
| 10 | **自建 session worker 全套**（Redis Streams/租约/fencing/Mongo 游标/DLQ） | 作为参考可借鉴，但不是必须照搬 | 可复用其模式；或采用 LangSmith Agent Server 任务队列（Postgres+Redis）；自建时保留相同的租约/幂等/恢复设计 |
| 11 | **Agent 配置 Copilot 的 Parlant 约束矩阵** | 约束矩阵是 Parlant 组件字段/生效性 | 换成 LangGraph 组件约束矩阵（节点类型/字段/编译规则/中间件/lint 规则） |
| 12 | **journey_node_counter / variable_update 等内置工具** | Parlant 引擎内置 | 用 state/reducer 直接表达；需要计数时用状态 + 自定义节点 |

---

## 9. 结论：Agent Studio 的可迁移骨架

把 Agent Studio 抽象成五层，**只有第 2 层是 Parlant 特定**：

| 层 | 内容 | 是否可迁移 |
|---|---|---|
| 1 体验层（Web） | 首页 / 构建工作台 / 版本 / 试跑 / 仿真 / 部署 / 观测 / 坐席台 / 设置 | ✅ 形态复用，模块语义改 LangGraph |
| 2 上下文语义层（定义模型） | Guidelines / Journeys / Variables / Glossary / Canned / Relationships / Observations | ❌ 重写为 LangGraph AgentSpec（图/状态/提示词/工具/中间件/记忆/HITL） |
| 3 执行层（Runtime） | 加载/注册/会话/流式/持久化/多 pod | 🔁 用 LangGraph OSS 原生原语重写；保留版本化实例与按需加载模式 |
| 4 质量与观测层 | 审计/仿真/诊断/Copilot/评测/追踪/artifact | ✅ 形态复用，评测对接 LangSmith/Langfuse 生态 |
| 5 治理层 | 版本/发布门禁/Authz/审计/限流/多租户/渠道 | ✅ 复用设计与接口风格 |

→ 进入 [02 LangGraph 能力全景](./02-LangGraph能力全景.md)，确认 LangGraph 生态在每个层能提供什么、缺什么、需要自建什么。
