# 01 · 研发 Harness 与工程规范（2026-12-30）

> 目标：通过 `.claude/` 下的 **rules（约束）+ hooks（自动拦截）+ commands（场景命令）** 把「可判定验收标准 → 可执行测试 → 质量/安全/DDD 架构/API 契约门禁」固化进日常开发流程，保证生成的代码可交付、可维护、可审查。
> 参考：parlant-agent `docs/06-dev-process/12-Claude-Code工程化Harness.md`（形态来源）；本项目的 harness **不完全照搬**，针对 LangGraph Agent Studio 做了三项升级：**DDD 分包与依赖规则**、**通用 API 接口规范（RFC 9457/OpenAPI 3.1/Idempotency-Key/ETag/SSE 等）**、**feature-sliced 前端**。

---

## 1. 目录结构

```
.claude/
├── settings.json                 # 项目级 hooks 绑定（入库；settings.local.json 本地忽略）
├── rules/
│   ├── testing.md                # 全项目：EARS 验收标准 + AC→测试映射 + DDD 分层测试约定
│   ├── engineering-standards.md  # 全项目：边界/错误/多副本/并发/安全/兼容/可观测/性能预算 + 交付门禁
│   ├── ddd-architecture.md       # 全项目：DDD 分层、bounded context、聚合/仓储/UoW/端口、依赖规则
│   ├── architecture-server.md    # path-scoped: langgraph-agent-server/**（BFF，7 个 bounded context）
│   ├── architecture-runtime.md   # path-scoped: langgraph-agent-runtime/**（执行引擎，LangGraph 适配边界）
│   ├── architecture-web.md       # path-scoped: langgraph-agent-web/**（feature-sliced 前端）
│   ├── api-contracts.md          # path-scoped: presentation/api 层：HTTP/JSON/SSE/鉴权/幂等/版本化契约
│   └── observability-release.md  # 全项目：上线前可观测性检查（指标/看板/告警/APM）
├── hooks/
│   ├── pre-bash-guard.sh         # PreToolUse(Bash)：危险命令拦截（permissionDecision=deny）
│   ├── post-edit-check.sh        # PostToolUse(Edit|Write)：快速语法/lint/类型/策略/DDD 依赖/SCA
│   ├── stop-delivery-gate.sh     # Stop：交付门禁（changed-lines lint/类型/SAST/DDD/AC/测试）
│   ├── session-start.sh          # SessionStart：工具链缺失提示 + 规则入口提示
│   └── harness_gate.py           # 统一实现（stdlib only；模式 post-edit|stop|full|security|pre-bash|session-start）
├── commands/
│   ├── feature-spec.md           # /feature-spec 生成 EARS 验收标准 + DDD/API 影响 + 测试映射
│   ├── acceptance-review.md      # /acceptance-review 对照 AC / DDD / API / 工程规范审查变更
│   ├── quality-gate.md           # /quality-gate 全量交付门禁
│   ├── security-scan.md          # /security-scan secrets + SAST + SCA
│   └── deploy-check.md           # /deploy-check 部署前检查
docs/specs/README.md              # 规格/AC 模板（每条 AC 至少一个测试引用 AC 编号）
```

## 2. 工作流

1. `/feature-spec <name>` → 写 `docs/specs/<name>.md`：EARS 句式验收标准（`AC-<模块>-<序号>`，可判定，禁止“功能正常”）+ DDD 落位（context/聚合/用例/端口）+ API 影响。
2. 为每条 AC 写可执行测试（测试名/注释含 `AC-` 编号），覆盖主路径 + 边界 + 错误路径；分层测试遵循 `testing.md` §3（domain 不 mock、application 用 fake、presentation 断言 problem+json）。
3. 实现后 `/acceptance-review` → `/quality-gate`（Stop hook 也会自动拦截）。
4. 改依赖/环境/schema 时 `/deploy-check`。

## 3. Hooks 能力

| 事件 | 脚本 | 行为 |
|---|---|---|
| PreToolUse(Bash) | `pre-bash-guard.sh` | 拦截 `rm -rf /`、force push main、`curl\|sh`、`git add .env`、`chmod -R 777 /` 等（输出 `hookSpecificOutput.permissionDecision=deny`） |
| PostToolUse(Edit\|Write) | `post-edit-check.sh` | Python：`py_compile` + ruff(changed lines) + 策略 SAST + **DDD import 检查** + secret 扫描；Web：`tsc -b` + oxlint(changed lines) + 策略；`package*.json` 触发 `npm audit`；`pyproject/uv.lock` 变更提示交付前 `/security-scan` |
| Stop | `stop-delivery-gate.sh` | 交付门禁：secret/禁止文件、策略 SAST、ruff/mypy/bandit（changed-lines）、web tsc/oxlint、**DDD 依赖规则**、测试文件必须同应用改动且含 `AC-` 引用、pytest/vitest；失败 exit 2 打回 |
| SessionStart | `session-start.sh` | 提示缺失工具链（`uv sync` / `npm install`）与规则入口 |
| 手动 `/quality-gate` | `harness_gate.py full` | 同 Stop 门禁强制全量运行 |
| 手动 `/security-scan` | `harness_gate.py security` | secrets + bandit + 自定义策略 + SCA（`npm audit --omit=dev --audit-level=high`；`pip-audit --local --skip-editable`） |

**DDD 硬检查**（`harness_gate.py::_scan_ddd_imports`，在 post-edit/stop/full/security 均生效）：
- `app/contexts/<ctx>/domain/**`：禁止 import `fastapi/starlette/sqlalchemy/alembic/langgraph/langchain/httpx/requests/redis/boto3/minio`，禁止 import 本 context 的 `application/infrastructure/presentation`；
- `app/contexts/<ctx>/application/**`：禁止 import 框架与 `infrastructure/presentation`；
- `app/contexts/<ctx>/presentation/**`：禁止 import `infrastructure`；
- 跨 bounded context：禁止 import 其它 context 的 `domain/infrastructure/presentation`（只能走 `application/contracts.py` 或事件）。

设计取舍：
- **changed-lines 过滤**：lint/mypy/bandit 只拦截本次新增/修改行（避免历史遗留噪音）；新仓库从第一天起全绿，但规则保持同样实现。
- **SCA 的 pip-audit 较慢**：放在 `/security-scan` 手动/CI；依赖清单变更时 PostToolUse 仅提示（npm audit 秒级，留在编辑期阻断）。
- **Stop 读取 `stop_hook_active`**：防止 stop hook 无限循环（首轮失败打回修复，后续不重复死循环）。
- **hooks 是硬拦截，rules 是上下文**：规则文件通过 Claude Code 规则加载进入上下文，真正阻断依赖 `settings.json` 的事件绑定（事件/JSON 输出格式以 Claude Code Hooks Reference 为准：PreToolUse 通过 stdout JSON `permissionDecision` 决策；Stop exit 2 阻断并返回 stderr 给 Claude）。
- **需要 git 仓库**：changed-lines 门禁基于 `git diff/ls-files --others`；新仓库先 `git init` + 首次提交后再依赖 Stop 门禁（否则 `changed_files()` 为空直接放行）。

## 4. DDD 分包与依赖规则（摘要）

> 完整规则见 `.claude/rules/ddd-architecture.md`，server/runtime 的具体 context 划分见 `architecture-server.md` / `architecture-runtime.md`。

- **Bounded Context First（模块化单体）**：`app/contexts/<bounded_context>/{domain,application,infrastructure,presentation}`，`shared/` 为无业务 kernel，`bootstrap.py/main.py` 为唯一 composition root。
- **依赖规则**：`presentation → application → domain`；`infrastructure` 实现 domain/application 的 Protocol；domain/application 不得依赖任何 Web/ORM/LLM/存储/队列框架；跨 context 只走 `application/contracts.py` 或领域事件。
- **domain**：实体/值对象/聚合（不变量在聚合内）/领域服务/仓储 Protocol/领域事件/领域错误；无 I/O。
- **application**：一个用例一个类（`<Verb><Noun>UseCase`），Command/Query/Result DTO，端口 Protocol（`GraphEnginePort`/`RuntimeGatewayPort`/`UoW`/`Clock`/`IdGenerator`…），单用例单事务、幂等/并发校验、对象级授权。
- **infrastructure**：SQLAlchemy 模型与 mapper（ORM 与 domain 分离）、仓储/UoW 实现、外部适配器（Anti-Corruption Layer）；**LangGraph/LangChain 只在 runtime 的 `execution/infrastructure/engine/**` 出现**。
- **presentation**：FastAPI router（校验/鉴权/调用例/响应组装）、独立 Pydantic schema（请求 `extra="forbid"`）、错误映射 problem+json、DI 从 composition root 取用例。
- **server bounded contexts**：`identity`、`authoring`、`execution`、`assets`、`quality`、`channels`、`platform`。
- **runtime bounded contexts**：`compilation`、`execution`、`tools`、`observability`、`platform`。
- **web**：feature-sliced（`app/ → features/ → shared/`），feature 只通过 `index.ts` 对外；API/SSE 只经 `shared/api`。

## 5. API 接口规范（摘要）

> 完整规则见 `.claude/rules/api-contracts.md`。

- **OpenAPI 3.1 契约先行**；公共 `/api/v1`，内部 `/internal/v1`；JSON 统一 `snake_case`；请求 `extra="forbid"`。
- **资源命名**：复数 kebab-case；动作子资源 POST（`/agents/{id}/publish`、`/runs/{id}/resume`）；id opaque 带前缀（`agt_/thr_/run_/int_...`）。
- **错误**：RFC 9457 `application/problem+json`：`type/title/status/detail/instance` + `code`（稳定机器码）+ `errors[]` + `request_id/trace_id`；HTTP 语义按 RFC 9110（201+Location、202、204、409、412、422、429+Retry-After）。
- **并发与幂等**：写接口 `Idempotency-Key`（重放返回原响应 + `Idempotent-Replayed: true`；异体 409 `IDEMPOTENCY_KEY_REUSED`）；可编辑资源 `ETag`/`If-Match`（不匹配 412）；数据库原子操作。
- **分页**：cursor 信封 `{items, next_cursor, has_more}`，`limit` 1~200 默认 50；filter 显式参数；不暴露内部自增主键。
- **版本演进**：只增不破；破坏性 → `/api/v2`；弃用 `Deprecation`（RFC 9745）/`Sunset`（RFC 8594）/`Link rel="deprecation"`。
- **异步任务**：202 + `Location` + Operation 资源（`pending→running→succeeded|failed|cancelled`），可取消；流式用 SSE。
- **SSE**：`text/event-stream`；`id` 单调 + `event` + 单行 JSON `data`（统一信封 `{seq, ts, run_id, thread_id, type, data}`）；事件目录（`run.*`/`node.*`/`state.update`/`message.delta`/`interrupt.requested`/`custom`/`error`）；`Last-Event-ID` 续传；`: heartbeat` 15s；`retry: 3000`；反代关闭缓冲。
- **鉴权**：Bearer JWT/OIDC（或 gateway 已验签身份）；权限点 `resource:action`；对象级/属性级授权（越权 404）；内部 `X-Internal-Token`；widget 公开端点 key+HMAC+域名白名单。
- **安全**：OWASP API Security Top 10 (2023) 映射（对象级授权、属性级授权/防 mass assignment、资源限制、SSRF 白名单、敏感业务流审计、资产清单…）。
- **Webhook**：`X-Event-Id` 幂等 + `X-Signature`（HMAC-SHA256 + 时间戳）+ 指数退避重试。

## 6. 工具链

- Python 子应用（runtime/server）：`uv sync` 安装 dev 组：`pytest` / `pytest-asyncio` / `ruff` / `mypy` / `bandit` / `pip-audit`。
- Web：`npm install` 安装 `vitest` / `jsdom` / `@testing-library/react` / `@testing-library/jest-dom`；`npm test` = `vitest run`（`vitest.config.ts`、`src/test/setup.ts`）；`npm run build` = `tsc -b && vite build`；lint `oxlint`。
- hooks 在 `.claude/settings.json` 中通过 `${CLAUDE_PROJECT_DIR}` 引用脚本，重启 Claude Code 会话后生效。

## 7. 与 parlant-agent harness 的差异清单

| 项 | parlant-agent | langgraph-agent（本仓库） |
|---|---|---|
| 子应用名 | parlant-agent-{runtime,server,web} | langgraph-agent-{runtime,server,web} |
| 架构规则 | 按应用分层的 architecture-*（router/service/repository） | 新增 **`ddd-architecture.md`**；architecture-{server,runtime} 按 **bounded context + DDD 四层**；harness 内置 DDD import 硬检查 |
| API 规范 | `{"detail": str}` + 少量契约条目 | **独立 `api-contracts.md`**：RFC 9457 problem+json、OpenAPI 3.1、Idempotency-Key、ETag/If-Match、cursor 分页、SSE 统一信封、Deprecation/Sunset、OWASP API Top10、Webhook 签名 |
| 前端 | 目录分层 + client.ts 约定 | **feature-sliced**（app/features/shared）+ feature 边界 + SSE 信封 |
| 领域建模 | AgentDefinition 实体模型 | AgentSpec/Agent 聚合、值对象（SpecHash/Version）、UoW、端口/适配器；LangGraph 仅出现在 execution/infrastructure/engine |
| 测试 | 三应用 pytest/vitest 约定 | 增加 **DDD 分层测试约定**（domain 纯单测 / application fake / presentation problem+json 契约） |
| secrets 扫描 | OpenAI/Langfuse/Tavily/RAGFlow/东财/AWS | 保留并新增 **LangSmith** key 模式 |
| 其它 | — | 保留 EARS AC、Stop 门禁、`stop_hook_active` 防循环、changed-lines 过滤、SCA 手动位 |

## 8. 参考来源（2026-12-30 核对）

- Claude Code Hooks reference（事件、matcher、JSON 决策、exit code、`stop_hook_active`）：https://code.claude.com/docs/en/hooks
- RFC 9457 Problem Details for HTTP APIs：https://www.rfc-editor.org/rfc/rfc9457
- RFC 9745 Deprecation HTTP Header Field：https://www.rfc-editor.org/rfc/rfc9745
- RFC 8594 Sunset HTTP Response Header Field：https://www.rfc-editor.org/rfc/rfc8594
- RFC 9110 HTTP Semantics：https://www.rfc-editor.org/rfc/rfc9110
- Google API Improvement Proposals：AIP-158 Pagination（https://google.aip.dev/158）、AIP-180 Backwards compatibility（https://google.aip.dev/180）、AIP-185 API Versioning（https://google.aip.dev/185）、AIP-193 Errors（https://google.aip.dev/193）、AIP-151 Long-running operations（https://google.aip.dev/151）
- Zalando RESTful API Guidelines：https://opensource.zalando.com/restful-api-guidelines/
- Microsoft Azure REST API Guidelines：https://github.com/microsoft/api-guidelines
- OWASP API Security Top 10 (2023)：https://owasp.org/API-Security/editions/2023/en/0x11-t10/
- OpenAPI Specification 3.1：https://spec.openapis.org/oas/v3.1.1.html
- Martin Fowler — DomainDrivenDesign / BoundedContext：https://martinfowler.com/bliki/DomainDrivenDesign.html · https://martinfowler.com/bliki/BoundedContext.html
- Cosmic Python（Architecture Patterns with Python：Repository / Service Layer / Unit of Work / DI）：https://www.cosmicpython.com/
- IETF Idempotency-Key HTTP Header Field（draft）：https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/
