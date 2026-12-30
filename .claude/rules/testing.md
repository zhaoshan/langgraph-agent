# 测试与验收标准规则（全项目强制）

> 适用于三个子应用：`langgraph-agent-runtime`、`langgraph-agent-server`、`langgraph-agent-web`。
> 核心原则：**先写可判定的验收标准（AC），再写实现与测试；没有 AC 编号与可执行测试的功能不算交付。**

## 1. 验收标准（EARS）——强制

每个功能/缺陷修复在实现前，必须先在 `docs/specs/<feature>.md` 写出验收标准。每条必须有唯一编号 `AC-<模块>-<序号>`（如 `AC-PUBLISH-01`），使用 EARS 句式，**可判定、可观察、可测试**：

| 句式 | 模板 | 示例 |
|---|---|---|
| 事件驱动 | WHEN <触发>，THE SYSTEM SHALL <响应> | WHEN 用户提交无 entry 的 AgentSpec，THE SYSTEM SHALL 返回 422 并在 errors[] 中给出字段路径 |
| 状态驱动 | IF <前置条件>，THEN THE SYSTEM SHALL <响应> | IF 草稿 If-Match 不匹配，THEN THE SYSTEM SHALL 返回 412 并拒绝写入 |
| 持续约束 | WHILE <状态>，THE SYSTEM SHALL <持续保证> | WHILE 同一 thread 存在 active run，THE SYSTEM SHALL 串行排队新 run |
| 可选特性 | WHERE <配置/开关>，THE SYSTEM SHALL <行为> | WHERE `mode=draft`，THE SYSTEM SHALL 使用 `@draft` 独立实例 |
| 非预期 | IF <异常>，THEN THE SYSTEM SHALL <降级/错误> | IF 向量检索超时，THEN THE SYSTEM SHALL 标记 degraded 并继续回答 |

**禁止**：“功能正常”“性能良好”“可扩展”等无法判定的描述。写不出测试用例的 AC 视为不合格，先改写 AC。

## 2. AC → 可执行测试（硬性）

1. **每条 AC 至少对应 1 个可执行自动化测试**；测试名称或紧邻注释必须引用 AC 编号（Python：`def test_publish_conflict_returns_409__AC_PUBLISH_03`；TS：`// AC-BUILD-02`；门禁接受 `AC-`/`AC_`）。
2. **改动任一子应用生产代码（`app/` 或 `src/`）必须同时新增/更新同子应用的测试文件**，否则交付门禁拦截；纯文档/样式/配置改动除外（确需跳过在交付说明写明原因）。
3. 测试必须覆盖：主路径 + 至少一个边界条件 + 至少一个错误/异常路径；不得只有 happy path。
4. 每个缺陷修复必须带回归测试（先失败，再通过）。
5. 测试必须**确定性、离线可跑**：不调用真实 LLM / 向量库 / 外部 HTTP / MinIO / Redis；用 fake/monkeypatch/依赖注入/固定时钟/固定数据；需要真实依赖的测试显式标记 `integration` 且默认 skip。
6. 禁止在测试/夹具中写真实密钥、真实 PII 或生产连接串。

## 3. 各层测试约定（DDD）

| 层 | 测试对象 | 方式 |
|---|---|---|
| `domain` | 实体/值对象/聚合不变量/领域服务/状态机迁移 | 纯单元测试，无 I/O；直接构造领域对象；非法输入断言领域错误（如 `InvalidStateTransition`）；**禁止 mock 领域对象自身** |
| `application` | Use Case 编排、事务、幂等、授权、事件发布 | 用 **in-memory fake repository/UoW/port**（而不是 `unittest.mock` 猜测调用）；断言状态变化 + 事件 + 返回 DTO；覆盖冲突/并发/越权 |
| `infrastructure` | Repository/Mapper/UoW、LangGraph 适配器、HTTP 客户端、队列/锁 | 单元测试用 Fake/本地临时资源；真实 DB/Redis 的测试标记 `integration`；mapper round-trip 必须测（domain → ORM → domain 相等） |
| `presentation` | 路由、请求校验、鉴权、错误映射（problem+json）、分页/幂等/SSE 信封 | FastAPI `httpx.ASGITransport`/`TestClient` + 依赖覆盖（Fake UseCase/服务）；断言状态码、`code`、响应字段形状、`errors[]`、鉴权拒绝、`Idempotency-Key` 重放 |
| `architecture` | 依赖规则/契约 | 静态 import 检查（harness 已内置 DDD 规则）+ OpenAPI snapshot 测试 |

### langgraph-agent-runtime（Python / pytest）
- 目录：`langgraph-agent-runtime/tests/`（`unit/`、`integration/`），运行：`cd langgraph-agent-runtime && .venv/bin/pytest -q`（或 `uv run pytest -q`）。
- **编译器**：对每类节点（agent/llm/router/condition/human/tool/subgraph/retrieval/template/handoff/end）与每条校验规则（未定义引用/无 entry/无 end/循环缺 recursion_limit/类型不匹配）写表驱动测试；编译输出断言图结构 + `spec_hash` 稳定性（同 spec 必同 hash）。
- **执行适配器**：用 Fake LLM/`FakeListChatModel`（langchain_core.language_models.fake）与 `InMemorySaver` 测流式/中断恢复/时间旅行/fork；禁止真实 LLM。
- **worker/租约**：用 fake clock/fake redis 测租约过期、fencing、DLQ、reconciler 幂等。
- 涉及 LangGraph 的测试尽量走 `GraphEnginePort` 适配器，不启动外部服务。

### langgraph-agent-server（Python / pytest + asyncio）
- 目录：`langgraph-agent-server/tests/`，运行：`cd langgraph-agent-server && .venv/bin/pytest -q`；`asyncio_mode=auto`。
- HTTP 测试用 `httpx.ASGITransport` / FastAPI TestClient + 依赖覆盖；不连真实 Postgres/Redis/MinIO；仓储用 FakeRepository，外部网关用 FakeRuntimeGateway。
- 需要 DB/Redis 的测试标 `@pytest.mark.integration`，缺环境变量 `pytest.skip`。
- API 契约测试必须断言：HTTP 状态码、problem+json 的 `type/title/status/detail/code/errors[]`、响应字段形状、鉴权（401/403/404 越权）、幂等与并发（`Idempotency-Key` 重放、`If-Match` 412、发布冲突 409）。
- 时间断言用 UTC ISO `Z`；DB 字段用 naive UTC。

### langgraph-agent-web（TypeScript / Vitest + Testing Library）
- 目录：`src/**/*.test.ts(x)`；运行：`cd langgraph-agent-web && npm test`（`vitest run`）；类型/构建：`npm run build`（`tsc -b && vite build`）；lint：`npm run lint`（oxlint）。
- 组件测试用 `@testing-library/react` + jsdom，断言用户可见行为（角色/文本/点击结果/请求参数），不断言内部实现细节。
- API/SSE 用 mock（`vi.mock('../shared/api/client')` 或 MSW 级 mock fetch），禁止真实网络；EventSource/定时器用 fake timers 并在测试结束清理。
- feature 边界：每个 feature 的 `api.ts`/`model/` 纯函数优先单测；页面测试覆盖 loading/空/错误/重试；SSE 状态机（delta 累积、interrupt 表单、断线重连）必须测。
- 所有新组件必须有至少一个渲染/交互测试；类型错误视为测试失败。

## 4. 测试命名与组织

- Python：`tests/<context>/test_<subject>.py`（或镜像 `app/contexts/<ctx>`）；函数 `test_<behavior>__<AC-ID>`；fixture 放 `tests/conftest.py`。
- TS：与被测文件同目录 `*.test.ts(x)`；断言 message 说明期望行为。
- 禁止在测试里使用真实网络/真实时钟（`sleep` 等）；使用注入的 `Clock`/fake timers。

## 5. 交付前自检

- [ ] 规格文档列出 AC 列表（`AC-xxx-01`…）
- [ ] 每个 AC 有带编号的测试用例，且 `pytest` / `npm test` 通过
- [ ] 新增/修改生产代码同时有同子应用测试文件改动
- [ ] 分层测试符合 §3（domain 不 mock、application 用 fake、presentation 断言 problem+json）
- [ ] `ruff`、`mypy`、SAST/DDD 规则、SCA 门禁通过（`/quality-gate`、`/security-scan`）
