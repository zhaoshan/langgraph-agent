---
paths:
  - "langgraph-agent-server/**"
---
# langgraph-agent-server 架构与约束（BFF/元数据服务，:8081）

> 通用 DDD 依赖规则见 `ddd-architecture.md`；API 规范见 `api-contracts.md`。本文件定义 **server 的 bounded contexts 与落位**。

## 1. Bounded Contexts（新增能力必须落位到其中之一）

| Context | 职责（Ubiquitous Language） | 拥有数据 | 对外契约 |
|---|---|---|---|
| **identity** | 认证、鉴权上下文、租户、用户、权限点、Token/Membership | users/tenants/memberships（或外部 IAM 适配） | `AuthContext`、`PermissionChecker` |
| **authoring** | Agent 生命周期：agent、agent spec 草稿槽、版本、发布/回滚/差异、图布局、静态审计、配置 Copilot 提案/对话 | `agents`、`agent_specs`、`published_pointers`、`graph_layouts`、`agent_audits`、`config_proposals/conversations/messages` | `AgentPublished` 等事件；runtime 网关端口 |
| **execution** | Thread/Run 代理与台账、消息历史、Interrupt 列表与解决、人工协同（handoff/console）、SSE 透传 | `threads`、`runs`、`thread_messages`、`interrupts`、`handoff_*` | `ThreadCreated`、`RunFinished`、`InterruptRequested` 事件 |
| **assets** | 工具注册表、技能市场（含 Deep Agent 的 `skills[]` 目录，SKILL.md）、MCP 服务器、检索器、知识库集合/文档、沙箱会话记录（阶段 6） | `tools`、`skills`、`skill_runs`、`mcp_servers`、`retrievers`、`knowledge_*`、`sandbox_sessions` | `ToolCatalog` 契约；`SkillsPort` |
| **quality** | 自动仿真、会话诊断、评测（dataset/evaluator/experiment/result）、用户反馈 | `sim_configs`、`sim_runs`、`diagnoses`、`eval_*`、`feedback` | `QualityEvidence` 契约（供 authoring Copilot 读取） |
| **channels** | Widget、Cron、Webhook、部署（version×channel） | `widget_deployments`、`cron_jobs`、`webhooks`、`deployments` | 公共 widget API、渠道事件 |
| **platform** | 平台设置、密钥引用解析（含 `sandbox` provider 配置/凭据引用）、审计日志、任务租约、发布锁、限流 | `platform_settings`、`audit_log`、`task_leases`、`idempotency_keys` | `SettingsPort`、`AuditPort`、`LockPort` |

- 跨 context 依赖示例：`authoring` 发布前需要 `quality` 的评测门禁结果 → 通过 `quality.application.contracts` 的只读 Query 契约，**不直接读 `quality` 表/仓储**；`execution` 需要 agent 版本信息 → 通过 `authoring` 公开契约。
- 禁止把「所有 service 放一个 services/」；每个 context 自己维护 `use_cases/`。

## 2. 目录结构

```
langgraph-agent-server/app/
├── main.py                      # 仅：bootstrap + 注册 middleware/router/exception handler/lifespan
├── bootstrap.py                 # composition root：Settings/连接池/仓储/UoW/适配器/UseCase 装配到 app.state.container
├── config/settings.py           # 所有 env 集中（含 .env load_dotenv），禁止硬编码
├── shared/                      # kernel：errors、ids、clock、pagination、authz、api/problem.py、events、unit_of_work
├── contexts/
│   ├── identity/               {domain,application,infrastructure,presentation}
│   ├── authoring/              {domain,application,infrastructure,presentation}
│   ├── execution/              {domain,application,infrastructure,presentation}
│   ├── assets/                 {domain,application,infrastructure,presentation}
│   ├── quality/                {domain,application,infrastructure,presentation}
│   ├── channels/               {domain,application,infrastructure,presentation}
│   └── platform/               {domain,application,infrastructure,presentation}
├── api/router.py               # 汇总各 context presentation.router → /api/v1；/internal/v1
├── middleware/                 # CORS、请求 ID/trace、鉴权中间件（薄）
├── migrations/                 # Alembic（或 ensure_schema 幂等迁移）
└── workers/                    # 后台任务入口（simulation/diagnosis/eval/copilot/outbox relay），进程内任务必须走 TaskLease
```

每个 context 内（示例 authoring）：
```
authoring/
├── domain/
│   ├── entities.py        # Agent, AgentSpec, Version, Proposal ...
│   ├── value_objects.py   # AgentId, SpecHash, VersionNumber ...
│   ├── repositories.py    # Protocol（领域对象进出）
│   ├── services.py        # 领域规则（版本递增/差异/发布策略）
│   ├── events.py          # AgentPublished, DraftSaved ...
│   └── errors.py
├── application/
│   ├── use_cases/         # save_draft.py, validate_agent.py, publish_agent.py, rollback_agent.py, diff_versions.py ...
│   ├── dto.py             # Command/Query/Result DTO（冻结）
│   ├── ports.py           # RuntimeGatewayPort, CompilerPort, TracerPort, IdGeneratorPort, ClockPort
│   └── contracts.py       # 对其他 context 公开的 DTO/Query 接口
├── infrastructure/
│   ├── persistence/{models.py,mappers.py,repositories.py,unit_of_work.py}
│   ├── runtime_client.py  # http 调用 runtime internal API（trust_env=False + timeout）
│   └── ...
└── presentation/
    ├── router.py
    ├── schemas.py
    └── dependencies.py
```

## 3. 分层与边界（server 特有）

- **定义层独占写**：`agent_specs` / `published_pointers` 只能由 `authoring` 的用例写；其它 context 只读契约或事件。
- **发布编排（authoring 用例）**：校验 → 编译校验（runtime 编译端口）→ 静态审计 → 可选评测门禁 → 获取发布锁 → 切指针 → 失效缓存/通知；任一步失败不切指针；全程写 `audit_log`。`publish` 成功才切换 published，版本永远向前，草稿固定 draft 槽。
- **runtime 代理（execution 用例）**：线程/运行/SSE/中断都经 `RuntimeGatewayPort`；SSE 透传时旁路落 `thread_messages`（幂等 upsert，按 `(thread_id, seq/offset)` 唯一）；前端必须始终开流（断线用 `Last-Event-ID` 续传）。
- **后台任务**：仿真、诊断、评测、Copilot、outbox relay 用 `TaskLease`（多副本只执行一个）；状态全落 DB 不依赖进程内存；`stop`/取消标记在轮次边界生效。
- **外部调用**：`httpx.AsyncClient(timeout=..., trust_env=False)` 直连；同步 SDK（MinIO/boto3）必须 `asyncio.to_thread`；禁止在 async 路由内同步阻塞。
- **配置/密钥**：所有 URL/端口/密钥/开关来自 `Settings`；密钥通过 `SecretRef` 解析，不落 spec/日志/响应；`.env` 不入库。

## 4. 契约（必须同步）

- **时间**：DB 一律 naive UTC（`datetime.now(timezone.utc).replace(tzinfo=None)`）；API 输出 ISO 8601 UTC `Z`。
- **ID 前缀**：`agt_`（agent）、`ver_`（version）、`thr_`（thread）、`run_`、`int_`（interrupt）、`tool_`、`skl_`、`mcp_`、`rtr_`、`simcfg_`、`simrun_`、`evd_`（dataset）、`evo_`（evaluator）、`evx_`（experiment）、`prop_`（proposal）、`wdg_`、`cron_`、`whk_`、`dep_`；未知一律 opaque string（不解析）。
- **Spec 契约**：`agent-spec.json` schema 以 `langgraph-agent-runtime/app/contexts/compilation/domain/spec.py` 为准；server 校验器、web 类型（`src/api/types/*`）必须同步；新字段 optional + 默认值，向后兼容已存数据。
- **SSE 帧**：`id: <seq>\nevent: <type>\ndata: <JSON>\n\n`，`data` 单行 JSON，信封 `{seq, ts, run_id, thread_id, type, data}`；`type` 目录见 `api-contracts.md` §9。
- **错误**：统一 `application/problem+json`（RFC 9457）；`HTTPException` 不得直接抛出内部细节；未知错误 500 + `INTERNAL_ERROR` + request_id。
- **新表/新列**必须有 ORM 模型 + 幂等迁移 + 测试。
- 契约变更必须附带：AC、runtime/server/web 测试、文档更新、兼容/迁移说明。

## 5. 日志规范（强制）

- 统一格式：`2026-12-30 10:08:24 [info    ] [business] [trace_id] 内容`（时间戳/级别小写；`business` 小写 kebab-case：`authoring`、`publish`、`execution`、`simulation`、`eval`、`authz`、`api-agents`；带 trace_id/request_id）。
- 使用统一 helper（`shared/logging.py`）：`log_info/log_warning/log_error`；**禁止裸 `print`**。日志失败不影响主链路。
- 禁止打印密钥（api_key/token/secret）、完整请求体、PII、完整 prompt；摘要截断（`preview ≤ 50`、`error ≤ 300`），列表上限默认 ≤ 50。
- 关键操作必带可定位字段：发布/回滚/审批/认领/仿真/评测/诊断/技能执行（含 agent_id、thread_id/run_id 可用时 + 结果/错误码）。

## 6. 禁止规则

- 禁止 web/外部直接访问 runtime；禁止绕过 `authoring` 用例写定义层；禁止 router 里写业务/SQL/下游 httpx。
- 禁止硬编码 host/port/凭据；禁止在日志/异常/响应中输出密钥/PII。
- 禁止异步路由中同步阻塞；禁止无 timeout 外部请求；禁止 `trust_env=True` 访问本机。
- 禁止非幂等迁移、破坏已发布版本/草稿状态机、修改历史审计记录。
- 禁止跨 context 直接 import domain/infrastructure/presentation（harness 检查）。
