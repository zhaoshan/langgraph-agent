# DDD 领域架构规则（全项目 Python 子应用强制）

> 适用：`langgraph-agent-runtime/**`、`langgraph-agent-server/**`。前端见 `architecture-web.md`（feature-sliced 对应前端）。
> 依据：Eric Evans《Domain-Driven Design》、Vaughn Vernon《Implementing DDD》、Martin Fowler（BoundedContext / DDD）、Cosmic Python（Repository / Service Layer / Unit of Work / Dependency Injection）、Google AIP / Zalando / Microsoft REST API Guidelines / RFC 9457（详见 `docs/dev-process/01-研发Harness.md`）。
> 核心原则：**依赖只能指向内层**；**按 bounded context 分包，context 内再分 DDD 四层**；**业务不变量在 domain，编排在 application，协议在 presentation，技术细节在 infrastructure**。

## 0. 组织方式：Bounded Context First（模块化单体）

不采用「全局一个 domain/ 一个大 application/」的横向大层；采用 **vertical slice per bounded context**：

```
app/
├── main.py / bootstrap.py          # 唯一 composition root（装配实现、挂路由、异常映射）
├── config/                         # Settings（env 集中读取）
├── shared/                         # Shared Kernel（跨 context 的无业务通用件，见 §9）
├── contexts/
│   └── <bounded_context>/          # 业务边界；context 之间只通过契约协作
│       ├── domain/                 # 实体/值对象/聚合/领域服务/仓储接口/领域事件/领域错误
│       ├── application/            # 用例（命令/查询）、DTO、端口（Protocol）、UoW 接口
│       ├── infrastructure/         # ORM 模型、映射器、仓储实现、外部适配器（LangGraph/HTTP/Redis/MinIO/LLM）
│       └── presentation/           # FastAPI router、Pydantic 请求/响应 schema、依赖注入、错误映射
├── api/                            # 汇总各 context router → 挂载 /api/v1（仅 import presentation）
└── migrations/ 或 ensure_schema     # 幂等迁移
```

- **Bounded Context 划分**：见 `architecture-server.md` / `architecture-runtime.md` §1；一个 context 内的模型名称含义以该 context 的 Ubiquitous Language 为准，跨 context 同名概念**不得共用同一类/同一表模型**。
- 新增能力必须落位到某个 context；**禁止**建「大而全」的 `services/` 或 `utils/` 放不同业务的逻辑。
- 跨 context 协作：**只允许**通过 `application/contracts.py`（公开 DTO/接口 Protocol）或领域事件；**禁止**直接 import 其它 context 的 `domain/`、`infrastructure/`、`presentation/`（harness 会检查）。

## 1. 依赖规则（Dependency Rule，强制）

```
presentation ──► application ──► domain
      │                │            ▲
      └──(仅通过 DI 端口)──► infrastructure ──┘ (实现 domain/application 的 Protocol)
```

| 层 | 允许依赖 | 禁止依赖 |
|---|---|---|
| `domain` | Python 标准库、`shared`（无业务 kernel）、typing/dataclasses、pydantic（仅值对象/模型） | **fastapi/starlette、sqlalchemy/alembic、langgraph/langchain/deepagents、httpx/requests、redis、boto3/minio、其它 context 的任何层**；任何 I/O |
| `application` | `domain`、`shared`、自身端口 Protocol、dataclasses/pydantic DTO | Web 框架、ORM、数据库驱动、LangGraph/LangChain/Deep Agents、HTTP 客户端、Redis/MinIO、其它 context 的非契约实现 |
| `infrastructure` | `domain`、`application`（实现其端口）、第三方 SDK | 直接调用 `presentation` |
| `presentation` | `application`（用例/DTO）、`shared`（错误/鉴权上下文）、DI 装配 | `domain` 仓储实现、`infrastructure` 具体类（应由 composition root 注入）、直接 SQL/HTTP |
| `bootstrap`/`main.py` | 全部（唯一装配点） | 业务逻辑（只做 wiring、middleware、lifespan、异常处理器注册） |

- **harness 硬检查**（`harness_gate.py::_scan_ddd_imports`）：domain/application 导入框架或外层；presentation 导入 infrastructure；跨 context 导入 domain/infrastructure/presentation → 直接判失败。
- 允许例外需在交付说明中列明理由并补 ADR（`docs/adr/`），默认不允许。

## 2. domain 层

### 2.1 实体（Entity）与聚集（Aggregate）
- 实体 = 身份（ID 值对象）+ 行为；**业务不变量写在实体/聚集内部**（构造/方法内校验并抛领域错误），不要靠调用方自觉。
- 聚集根（Aggregate Root）是事务一致性的最小边界；**一次事务只改一个聚集**（跨聚集用领域事件/最终一致）。
- 典型聚集（示例，按实际落地为准）：
  - `Agent`（聚合根：agent 基本信息 + draft 槽引用/当前 published 指针；不变量：published 版本不可变、版本号单调、草稿槽唯一）
  - `AgentSpec`（值对象/实体：规范化 JSON、spec_hash、compiler_version）
  - `Thread`（聚合根：agent_version 绑定、channel、status、metadata）
  - `Run`（聚合根：状态机 `pending→running→success|error|interrupted|timeout|cancelled` 的合法迁移）
  - `Interrupt`（聚合根：`pending→resumed|cancelled|expired`）
  - `EvaluationExperiment`（聚合根）、`Skill`（聚合根）、`WidgetDeployment`（聚合根）…
- 聚集方法命名用领域语言（`publish()`, `rollback_to()`, `resume()`, `cancel()`, `claim()`），不要 `set_xxx` 式贫血模型。
- 状态迁移必须显式校验：非法迁移抛 `InvalidStateTransitionError`（领域错误），不得静默忽略。

### 2.2 值对象（Value Object）
- 不可变（`@dataclass(frozen=True, slots=True)` 或 Pydantic frozen）；相等按值；自带校验（如 `AgentId` 前缀/字符集、`SpecHash` 64 hex、`Version` 语义化/递增规则、`TenantId`）。
- 新类型放入 `domain/value_objects.py`；禁止用裸 `str`/`dict` 跨层传递关键标识（domain/application 边界）。

### 2.3 领域服务（Domain Service）
- 仅放「无法归属单个实体的无状态领域逻辑」（如 spec 编译前领域规则、版本比较、发布策略校验）；**不做 I/O**、不调仓储实现（可接受仓储接口参数）。

### 2.4 仓储接口（Repository Protocol）
- 接口定义在 `domain/repositories.py`，用 `typing.Protocol`（或 ABC）；**参数/返回值都是领域对象/值对象**；命名 `get(id) / list(spec) / add(entity) / save(entity) / delete(id)`。
- 查询条件用领域概念（`ThreadFilter(status=..., cursor=...)`），不暴露 SQL/SQLAlchemy 概念。
- 实现放 `infrastructure/persistence/repositories.py`；**ORM 模型与领域模型分离**，通过 mapper 转换（见 §4）。

### 2.5 领域事件（Domain Event）
- 命名过去式（`AgentPublished`, `RunInterrupted`, `InterruptResolved`, `SpecValidationFailed`）；payload 只带 id/最小标量 + `occurred_at`；定义在 `domain/events.py`。
- 进程内事件用于同请求内同步副作用（通知/索引刷新），**跨进程/需可靠投递的副作用走 Outbox 表**（与业务写同事务）→ 后台 relay（阶段 6 多 pod 时启用）。
- 事件消费者必须幂等（以 event_id 去重）。

### 2.6 领域错误
- 定义在 `domain/errors.py`，继承 `shared.errors.DomainError`：`ValidationFailed`、`NotFound`、`Conflict`、`PreconditionFailed`、`Forbidden`、`InvalidStateTransition`、`RateLimited`、`ExternalServiceError`。
- **领域层不得知道 HTTP 状态码**；映射在 presentation（见 `api-contracts.md` §4）。

## 3. application 层（用例）

- 一个用例 = 一个类或一个函数（推荐类：`class PublishAgentUseCase:`，文件 `use_cases/publish_agent.py`）；命名 `<Verb><Noun>UseCase`；**命令/查询分离**（`Command`/`Query` 冻结 DTO → 返回 `Result DTO`）。
- 用例职责：加载聚集 → 调领域方法 → 通过 UoW 持久化 → 发布事件 → 返回 DTO。**不写 HTTP 细节、不直接拼 SQL、不直接调 httpx/LangGraph**。
- 端口（`application/ports.py`）：外部依赖一律 `Protocol`，例如 `RuntimeGatewayPort`（load/run/stream/resume/state/fork）、`GraphEnginePort`、`CheckpointerPort`、`StorePort`、`ToolExecutorPort`、`TracerPort`、`ObjectStoragePort`、`TaskLeasePort`、`Clock`、`IdGenerator`。
- 事务：`async with self.uow: ... await self.uow.commit()`；**一个用例一个事务**；只读查询不开启写事务。
- 幂等/并发：写用例接受 `IdempotencyKey`（可选）与乐观并发 token（如 `base_spec_hash`）；冲突抛领域错误。
- 鉴权上下文（`AuthContext`：tenant_id/user_id/permissions）由 presentation 解析为不可变对象传入用例；**用例内必须做对象级授权**（资源归属当前租户），不要只靠路由层权限点。
- 返回 DTO（`application/dto.py`）不得直接暴露 ORM/聚合内部可变对象。

## 4. infrastructure 层

- 持久化：`infrastructure/persistence/models.py`（SQLAlchemy ORM，独立于 domain）、`mappers.py`（ORM ↔ 领域对象，显式字段映射）、`repositories.py`（实现 domain Protocol，读取后经 mapper 还原领域对象）、`unit_of_work.py`（session 生命周期 + 事务）。
- 迁移：`migrations/`（Alembic）或幂等 `ensure_schema`（information_schema 检查再 ALTER，兼容已有数据；不得破坏数据）。
- 外部适配器（**Anti-Corruption Layer**）：
  - `infrastructure/engine/langgraph_engine.py`：实现 `GraphEnginePort`（`compile`, `stream`, `resume`, `get_state`, `state_history`, `update_state/fork`, `cancel`），把领域 DTO 映射为 LangGraph 的 config/Command/stream mode；**`langgraph`/`langchain`/`deepagents` 只允许在 runtime 的 `compilation/infrastructure`（节点编译/图装配）与 `execution/infrastructure/engine`（执行适配）中 import**（application/domain 不得感知框架类型）。Deep Agent 通过 `FilesystemBackendPort`/`SandboxPort`/`SkillsPort`/`MemoryPort` 注入，沙箱只在 infrastructure 实现。
  - `infrastructure/gateway/runtime_client.py`（server → runtime internal API，httpx `trust_env=False` + timeout）、`infrastructure/queue/redis_streams.py`、`infrastructure/storage/minio_store.py`、`infrastructure/tracing/langfuse_tracer.py`。
  - 上游错误统一转换为 `ExternalServiceError`/领域错误（附带可安全暴露的 code），不得把第三方异常/堆栈泄给上层/前端。
- 缓存/队列/事件实现全部在此层；进程内缓存只能作为加速层，正确性状态落在 DB/对象存储。

## 5. presentation 层

- FastAPI router 做三件事：**参数校验（Pydantic schema，`extra="forbid"`）→ 取 AuthContext → 调用例 → 组装响应/错误**。禁止 router 里出现业务规则、SQL、httpx 调用、LangGraph 调用。
- Pydantic 请求/响应 schema 放 `presentation/schemas.py`（**与领域模型分离**，不直接复用 domain entity 作为响应模型，防字段泄露/被动耦合）。
- 依赖注入：`presentation/dependencies.py` 只声明 `Depends(...)` 从 `request.app.state`（composition root 装配好的容器）取用例/服务；不要在 router 里 `new` 仓储/客户端。
- 异常处理：统一全局 `exception_handler`（`shared/api/errors.py` / `bootstrap`）把领域错误映射为 RFC 9457 `application/problem+json`（见 `api-contracts.md` §4）；未知异常 500 且不泄露内部细节。
- 路由前缀与命名遵循 `api-contracts.md`；一个 context 一个 router 模块（可拆子 router），在 `app/api/router.py` 统一注册。
- 传输入参：禁止直接把 `Request`/原始 dict 透传到 application；解析成 Command/Query DTO。

## 6. Shared Kernel（`app/shared/`）

只放**无业务**的跨 context 通用件，且保持极小：
- `shared/errors.py`（DomainError 基类与通用错误类型）
- `shared/ids.py`（ID 前缀 + 生成/解析）、`shared/clock.py`（UTC）
- `shared/pagination.py`（Cursor 编解码、分页 DTO）
- `shared/authz.py`（AuthContext 值对象、权限点常量）
- `shared/events.py`（事件总线 Protocol + Outbox 接口）
- `shared/api/problem.py`（RFC 9457 构造函数）
- `shared/unit_of_work.py`（UoW Protocol）
禁止把业务逻辑/业务规则塞进 shared；两个 context 都需要的业务概念要么提升为独立 context，要么用契约 DTO 复制。

## 7. Composition Root（唯一装配点）

- `app/bootstrap.py`：创建 Settings、DB 连接/会话工厂、各 Repository/UoW、外部适配器、各 UseCase 实例，挂到 `app.state.container`；`app/main.py` 只调用 bootstrap + 注册 middleware/router/exception handler/lifespan。
- 测试中可替换容器/依赖（Fake 实现），**不需要真实 DB/Redis/LLM**。
- 应用启动/关闭幂等（lifespan），后台任务必须可取消/清理。

## 8. 一致性与事务边界

- 单请求单事务；跨 context 副作用（如发布后通知 runtime、写审计）用领域事件/Outbox 或显式 `use case → port` 调用，禁止跨 context 直接写对方仓储。
- 必须依赖数据库原子操作（条件 UPDATE、唯一约束、UPSERT）处理并发写（如发布指针切换、handoff 认领、interrupt resolve）；不得先查后写。
- 幂等键落库（表：`idempotency_keys`）与业务写同事务。

## 9. 命名与语言（Ubiquitous Language）

- 通用术语（中文 → 代码英文）：Agent / AgentSpec / Draft / Version / Published / Thread / Run / Node / Edge / StateChannel / Interrupt / Checkpoint / Tool / Skill / McpServer / Retriever / Evidence / Evaluation / Experiment / Dataset / Grader / Simulation / Diagnosis / Proposal / Widget / Webhook / Cron。
- 文件命名：`snake_case.py`；类 `PascalCase`；用例文件 `use_cases/<verb>_<noun>.py`；禁止 `utils.py` 里堆业务（纯函数工具放 `shared/` 或模块内 `_helpers`）。
- 禁止循环 import；context 内 `domain` 不得 import `application`。

## 10. 禁止清单（评审必查）

- ❌ domain/application import fastapi/sqlalchemy/langgraph/langchain/httpx/redis/boto3/minio（harness 拦截）。
- ❌ presentation 直接调 repository / 写 SQL / 调外部 HTTP（绕过 use case）。
- ❌ 把 ORM 模型或 LangGraph 对象透传穿过层边界（必须 mapper 转换）。
- ❌ 在 router 里写业务分支/权限「硬编码 if user == admin」；权限点走 authz。
- ❌ 跨 context 直接 import 其他 context 的 domain/infrastructure/presentation 或共享表模型。
- ❌ 聚合不变量散落在 service/UI 层；聚合贫血（只有 getter/setter）。
- ❌ 无界 `asyncio.create_task`、无 timeout 外部调用、静默 `except: pass`。
- ❌ 通过修改已发布版本/删除历史来「修复」数据；版本只能向前，发布只切指针。

## 11. 评审清单（PR / AC 交付时逐项确认）

- [ ] 新代码落在正确的 bounded context 与层
- [ ] domain 无框架 import；业务不变量有测试（边界/错误路径）
- [ ] 用例单一职责、一个事务、幂等/并发有处理
- [ ] repository 返回领域对象，mapper 显式；迁移幂等
- [ ] presentation 只做校验/鉴权/调用例/错误映射；响应 schema 独立
- [ ] 跨 context 走 contracts/事件，未直接跨层 import
- [ ] 新增端口/适配器有 Fake 测试；composition root 完成装配
