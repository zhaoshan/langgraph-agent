---
paths:
  - "langgraph-agent-server/app/contexts/*/presentation/**"
  - "langgraph-agent-server/app/api/**"
  - "langgraph-agent-server/app/shared/api/**"
  - "langgraph-agent-runtime/app/contexts/*/presentation/**"
  - "langgraph-agent-runtime/app/api/**"
  - "langgraph-agent-web/src/shared/api/**"
  - "langgraph-agent-web/src/features/*/api.ts"
---
# API 接口规范（HTTP/JSON/SSE/鉴权/契约）

> 适用：server 对外 `/api/v1` + `/internal/v1`、runtime `/internal/v1`、web API 客户端、跨应用 DTO。
> 依据：RFC 9110（HTTP 语义）、RFC 9457（Problem Details）、RFC 9745（Deprecation）、RFC 8594（Sunset）、Google AIP-158/180/185/193/151、Zalando RESTful API Guidelines、Microsoft Azure REST API Guidelines、OWASP API Security Top 10 (2023)、OpenAPI 3.1。详见 `docs/dev-process/01-研发Harness.md`。

## 1. 总则

1. **OpenAPI-first / 契约先行**：所有对外接口由 FastAPI 生成 OpenAPI 3.1 并在 CI 归档 `docs/api/openapi.json`；破坏性变更检测失败即阻断。每个新增/修改端点必须更新 OpenAPI 描述（summary/description/tags/示例）。
2. **路径前缀**：公共 API `/api/v1`；内部服务间 API `/internal/v1`（仅内网 + `X-Internal-Token`）。不引入 `/api/v2` 除非确实破坏性变更（见 §7）。
3. **数据格式**：JSON UTF-8（`application/json`）；错误用 `application/problem+json`（§4）；流式用 `text/event-stream`（§9）；上传 `multipart/form-data`（限制大小/数量/类型）；字段命名统一 **snake_case**。
4. **请求/响应模型与领域模型分离**：Pydantic request/response schema 只放 presentation；请求模型 `model_config = ConfigDict(extra="forbid")`（拒绝未知字段，防 mass assignment）；响应模型显式列出字段（响应 allowlist，不直接返回 ORM/内部实体）。
5. **无状态**：每个请求自包含（认证信息 + 参数），不依赖服务端会话；多副本可互换。

## 2. 资源与 URL 设计

- 资源名用**复数 kebab-case**：`/api/v1/agents`、`/api/v1/agent-specs`、`/api/v1/threads`、`/api/v1/runs`、`/api/v1/tools`、`/api/v1/skills`、`/api/v1/mcp-servers`、`/api/v1/retrievers`、`/api/v1/eval/datasets`、`/api/v1/eval/experiments`、`/api/v1/widget-deployments`。
- 层级 ≤ 2 层：`/agents/{agent_id}/versions`、`/threads/{thread_id}/runs`、`/threads/{thread_id}/messages`、`/runs/{run_id}/interrupts`。
- **动作子资源**（业务动作，用 POST）：`POST /agents/{agent_id}/publish`、`POST /agents/{agent_id}/rollback`、`POST /agents/{agent_id}/spec/validate`、`POST /agents/{agent_id}/audit`、`POST /threads/{thread_id}/fork`、`POST /runs/{run_id}/resume`、`POST /runs/{run_id}/cancel`、`POST /interrupts/{interrupt_id}/resolve`、`POST /threads/{thread_id}/handoff`（+ `claim`/`return`）。动作端点返回 `200`/`202` + 资源对象；幂等性要求见 §5。
- 资源 id 为 opaque string（带前缀如 `agt_`、`thr_`、`run_`、`int_`、`ver_`、`prop_`，客户端不得解析/拼接语义）；路径参数禁止正则解释。
- 查询参数 snake_case；显式参数（`status`、`agent_id`、`mode`、`limit`、`cursor`、`sort`）；不提供通用 RSQL/JSON query 语言（避免注入与兼容成本）。
- 路径规范化：无尾斜杠、无空段；大小写敏感；URL 长度上限 2KB（414）。

## 3. HTTP 语义与状态码

| 方法与场景 | 状态码 |
|---|---|
| GET 列表/详情 | 200（不存在 404） |
| POST 创建资源 | 201 + `Location: /api/v1/.../{id}` + 响应体 |
| POST 动作（异步） | 202 + `Location`（operation/资源）+ `{operation_id, status}` |
| POST 动作（同步完成） | 200 + 结果资源 |
| PUT/PATCH 更新 | 200 + 更新后的资源 |
| DELETE | 204（不存在 404；幂等删除可 204） |
| 参数校验失败（schema/语义） | 422 problem+json + 字段级 `errors[]` |
| 条件头失败（If-Match/ETag） | **412 Precondition Failed** |
| 版本/幂等/状态冲突 | **409 Conflict**（带稳定 `code`） |
| 未认证 / 无权限 | 401 / 403（对象越权用 404 防枚举，见 §10） |
| 限流 / 暂不可用 | 429 / 503 + `Retry-After` |
| 请求体过大 / 类型不支持 | 413 / 415 |
| 服务端错误 | 500（不泄露堆栈）；下游失败 502/504 |

- 不依赖非幂等方法重试；GET/HEAD 必须安全无副作用。
- `HEAD`/`OPTIONS` 非必需；CORS 预检由中间件处理。

## 4. 错误模型（RFC 9457 Problem Details）

所有 4xx/5xx 响应统一 `Content-Type: application/problem+json`：

```json
{
  "type": "https://api.langgraph-agent.local/problems/spec-hash-mismatch",
  "title": "Spec hash mismatch",
  "status": 409,
  "detail": "草稿已被其他请求修改，请刷新后重试",
  "instance": "/api/v1/agents/agt_123/spec",
  "code": "SPEC_HASH_MISMATCH",
  "request_id": "req_...",
  "trace_id": "4bf92f...",
  "errors": [
    {"field": "state.channels[0].type", "code": "INVALID_ENUM", "message": "must be one of messages/string/number/boolean/object/list/dict"}
  ]
}
```

- 标准成员：`type`（稳定 URI，默认 `about:blank`）、`title`、`status`、`detail`（人类可读、已脱敏、不含堆栈/密钥）、`instance`。
- 扩展成员：`code`（**稳定机器可读错误码**，客户端按 code 分支，不得按 detail 文本匹配）、`request_id`、`trace_id`、`errors[]`（字段级：`field/code/message`）、`retry_after_ms`（可选）。
- 错误码命名：`UPPER_SNAKE_CASE`，模块前缀隐含在语义中（如 `SPEC_COMPILE_FAILED`、`AGENT_NOT_FOUND`、`VERSION_CONFLICT`、`RUN_ALREADY_ACTIVE`、`INTERRUPT_NOT_PENDING`、`IDEMPOTENCY_KEY_REUSED`、`VALIDATION_FAILED`、`FORBIDDEN`、`RATE_LIMITED`、`UPSTREAM_UNAVAILABLE`、`INTERNAL_ERROR`）。新增 code 必须登记到 `docs/api/error-codes.md` 并加测试。
- 领域错误 → HTTP 映射集中在全局 exception handler（`shared/api/problem.py`）；domain/application 不得 import HTTP 类型。
- 鉴权失败不泄露资源是否存在：越权访问统一 404（或 403 但不得带资源细节）。

## 5. 并发控制与幂等

- **幂等键**：不安全且可能重试的 POST（创建 thread/run、publish、rollback、widget events、skill import、sim run 启动、eval experiment 启动）必须支持 `Idempotency-Key` 请求头（客户端生成 UUID/ulid）。
  - 首次处理：记录 `(tenant_id, method, path, key, request_hash, status, response_body, expires_at)`（与业务写同事务，TTL 24h 默认，可配置）。
  - 重放（同 key + 同 body hash）：返回原状态码/响应体 + `Idempotent-Replayed: true` 头，不重复执行副作用。
  - 同 key + 不同 body hash：`409` problem+json，`code=IDEMPOTENCY_KEY_REUSED`。
  - 请求仍在处理中：`409`/`425` 或 202 + 原 operation；不得并发重复执行。
- **乐观并发（ETag / If-Match）**：草稿 spec 更新、label/布局等可编辑资源响应带 `ETag`（内容哈希）；客户端更新必须带 `If-Match`，不匹配 → `412 Precondition Failed`（`code=ETAG_MISMATCH`）；Copilot/apply 等写接口同时要求 body `base_spec_hash`（与 `If-Match` 二选一或并用，API 文档明确）。
- **数据库层**：唯一约束/条件 UPDATE/UPSERT/事务；禁止 read-modify-write 竞态（发布指针切换、interrupt resolve、handoff claim 必须原子）。
- **长任务**：见 §8；重复提交用幂等键 + `TaskLease` 保证单执行。

## 6. 分页、过滤、排序

- 集合响应统一信封：
  ```json
  {"items": [...], "next_cursor": "eyJpZCI6...", "has_more": true}
  ```
- 请求参数：`limit`（1~200，默认 50，超出返回 422）、`cursor`（opaque base64url，客户端原样回传）；排序必须确定（默认 `-created_at`，同值用 `id` tie-break）；cursor 编码排序键 + id，过期/篡改返回 400 `INVALID_CURSOR`。
- 小规模配置列表允许 `limit/offset` + 返回 `total`，但必须在 OpenAPI 中显式标注，且新集合默认 cursor。
- 过滤用显式参数（`status`、`agent_id`、`channel`、`created_after`、`created_before`），多值用重复参数 `status=active&status=error`；未声明参数默认忽略（FastAPI）但文档要列全；服务端对每个列表强制上限（禁止无界查询）。
- 响应中不暴露内部自增主键（对外用带前缀 id 或 opaque id）。

## 7. 版本演进与弃用

- URL 主版本 `/api/v1`；版本只增不改语义；**向后兼容规则**（AIP-180）：
  - 允许：新增可选字段/新端点/新可选请求参数/新响应字段（客户端容忍未知字段）/新增枚举值（客户端必须容忍未知枚举）。
  - 禁止（破坏性，需 `/api/v2` 或新字段）：删除/重命名字段、改变类型/语义、现有字段由可选变必填、改变默认行为、收紧校验、改变错误码含义、删除端点/参数。
- 弃用：响应加 `Deprecation: @<unix秒>`（RFC 9745）、`Sunset: <HTTP-date>`（RFC 8594）、`Link: <https://.../migration>; rel="deprecation"`；`docs/api/deprecations.md` 登记；至少保留 2 个版本周期。
- 变更流水：`docs/api/CHANGELOG.md`；OpenAPI diff 在 CI 执行（breaking change 必须显式批准并切版本）。
- 前后端同步：类型改动必须同时改 web `shared/api/types.ts` + 相关 feature + 测试；schema 变更需迁移说明。

## 8. 异步任务与长时运行（Job / Operation）

- 耗时操作（发布编译+评测、仿真、诊断、评测实验、知识库导入、批量回填）：`202 Accepted` + `Location: /api/v1/operations/{operation_id}` + 响应 `{operation_id, status: "pending"}`。
- Operation 资源：`{operation_id, kind, status: pending|running|succeeded|failed|cancelled, progress?, result?, error?, created_at, updated_at}`；状态迁移只进不退；`error` 为 problem 对象。
- 取消：`POST /operations/{id}/cancel`（幂等；终态返回 200 当前状态）；查询 `GET /operations/{id}`。
- 对即时反馈需求（chat/run）使用 SSE（§9）而不是轮询；SSE 断开后可用 `GET /runs/{run_id}` / `GET /threads/{id}/state` 恢复。
- 长时间操作必须有超时与 `Retry-After`；后端任务多副本只执行一次（`TaskLease`）。

## 9. 流式协议（SSE）

- 端点：`GET /api/v1/runs/{run_id}/stream`（或 `POST /threads/{id}/runs?stream=true` 返回 `text/event-stream`）；响应头：
  `Content-Type: text/event-stream; charset=utf-8`、`Cache-Control: no-cache`、`Connection: keep-alive`、`X-Accel-Buffering: no`（nginx 不缓冲）。
- 帧格式（每个事件 2~3 行 + 空行）：
  ```
  id: 42
  event: message.delta
  data: {"seq":42,"ts":"2026-12-30T10:08:24.120Z","run_id":"run_...","thread_id":"thr_...","type":"message.delta","data":{"role":"assistant","delta":"您好"}}

  ```
  `id` 单调递增（同 run 内）；`data` 必须是**单行合法 JSON**（统一信封 `{seq, ts, run_id, thread_id, type, data}`）；`event` 与 `type` 一致。
- 事件目录（`type`）：
  - 生命周期：`run.created`、`run.status`（`pending|running|success|error|interrupted|timeout|cancelled`）、`run.completed`、`run.error`、`run.cancelled`
  - 执行：`node.start`、`node.end`、`state.update`、`values`（完整快照，按需/节流）、`message.delta`、`custom`
  - Deep Agents：`subagent.start`、`subagent.delta`、`subagent.end`（`{parent_node, subagent, ns?, status, output?}`；来自 `stream_subgraphs=True` 的带 namespace 事件）；`todo.updated`、`rubric.iteration` 走 `custom`
  - 人工：`interrupt.requested`（`{interrupt_id, payload, response_schema}`）、`interrupt.resolved`
  - 保活：注释行 `: heartbeat`（每 15s）；`retry: 3000` 建议重连间隔
- 重连：浏览器 `Last-Event-ID` 头（或 query `last_event_id`）恢复缺失事件；server 从旁路台账重放后继续；无法恢复时发送 `run.status` 当前快照后正常关闭。
- 事件本身即契约：新增/修改 `type` 或 `data` 字段必须同步 `docs/api/sse-events.md`、web `shared/api/sse.ts`、server/runtime 测试；**只增可选字段**。
- 断线/错误：发送 `event: error` + problem JSON 后关闭；不得静默断开；客户端重连需去重（按 `seq`）。
- 禁止在 SSE 中返回密钥/PII/完整 prompt/工具原文（截断/引用 artifact）。

## 10. 鉴权与授权

- **认证**：`Authorization: Bearer <access_token>`（JWT/OIDC，gateway 模式可注入已验签身份头，仅内网信任）；widget 公开端点用 `public_key` + `widget_token`（HMAC）+ 来源域名白名单自鉴权；内部端点 `X-Internal-Token`（常量时间比较）+ 网络隔离。
- **权限点（scope）**：`resource:action` 小写，如 `agent:read|write|publish|delete`、`thread:read|write`、`run:read|stream|cancel`、`interrupt:resolve`、`handoff:claim`、`tool:manage`、`skill:manage|run`、`eval:run`、`settings:write`、`audit:read`。路由必须显式 `Depends(require("agent:write"))`；公开端点只允许 `PUBLIC_PREFIXES` 白名单。
- **认证 vs 授权分离**：中间件做认证（解析 `AuthContext`：`tenant_id/user_id/permissions`）；用例内做**对象级授权**（资源必须属于当前 tenant）——对应 OWASP API1/API5。
- **对象/属性级授权**：防 IDOR 与 mass assignment——请求 `extra="forbid"`、响应字段 allowlist、禁止把用户输入直接绑定 ORM；越权返回 404（不泄露存在性）。
- **敏感业务流**（OWASP API6）：发布/回滚、审批 resolve、转人工领取、评测门禁、密钥修改必须审计（`audit_log`）+ 权限点 + 幂等；必要时二次确认（如 `?confirm=true` 或 body 确认字段）。
- CORS 白名单最小化；`Vary: Origin`；不反射任意 Origin。

## 11. 限流、资源消耗与安全（OWASP API Top 10 映射）

- 限流：登录、发事件、创建 run、管理写操作、公开 widget 端点必须有配额（共享存储 token bucket）；超限 `429` + `Retry-After` + `RateLimit-Limit`/`RateLimit-Remaining`/`RateLimit-Reset`（IETF 建议；实现若暂缺必须在文档注明）。
- 资源限制（API4）：请求体大小上限（默认 1MB，上传按类型）、列表 `limit` 上限、并发 run 上限、单 run 超时/递归上限、SSE 单连接时长与心跳、文件数量/大小/zip 大小（防 zip bomb）。
- SSRF（API7）：外部 URL 仅来自配置/白名单（工具 HTTP/网页抓取/检索端点）；禁止内网地址（127.0.0.0/8、10/8、172.16/12、192.168/16、169.254/16、::1、fc00::/7）；`httpx` 必须 `trust_env=False` + timeout；重定向不跟随或重校验目标。
- 注入/反序列化：ORM/参数化查询；禁止 `eval`/`exec`/`pickle`/不安全 yaml；命令参数列表（禁止 `shell=True`）；路径/key 规范化（防穿越）。
- 敏感数据：响应/错误/日志不泄露密钥、token、PII、内部堆栈；错误详情可安全展示；`request_id`/`trace_id` 用于排障。
- 安全配置（API8）：安全响应头（`X-Content-Type-Options: nosniff` 等）、最小 CORS、禁目录列表、密钥来自环境/密钥库。
- 资产清单（API9）：OpenAPI 归档 + 端点清单；废弃端点明确标 Sunset。
- 第三方 API 消费（API10）：schema 校验、超时、大小上限、不信任上游字段直接透传。

## 12. 表示约定

- 时间：ISO 8601 UTC `2026-12-30T10:08:24.120Z`；DB 存 naive UTC；时长字段以 `_ms` 结尾（整数毫秒）。
- ID：带类型前缀的 opaque string（`agt_`, `ver_`, `thr_`, `run_`, `int_`, `tool_`, `skl_`, `rtr_`, `evd_`, `evx_`, `prop_`, `wdg_`, `op_`）；禁止客户端假设长度/格式。
- 金额/数量如涉及用字符串十进制或明确 schema；布尔不用 0/1；枚举 lowercase snake_case；空集合返回 `[]` 不返回 `null`；可选字段省略而非 `null`（除非 schema 明确 nullable）。
- `metadata` 是可选自由 JSON 对象（大小限制；不得放密钥）。
- 响应包含 `created_at`/`updated_at`（适用时）；`ETag` 资源见 §5。

## 13. 内部 API（server ↔ runtime）

- 前缀 `/internal/v1`；必须 `X-Internal-Token`（HTTP 头，常量时间比较）；不暴露公网（网络策略 + 仅内网监听）；请求带 `X-Request-Id`/`X-Trace-Id` 透传。
- 形状与公共 API 一致（problem+json 错误、SSE 信封、分页信封、幂等键）；内部错误码可更细（`SPEC_COMPILE_FAILED`、`AGENT_INSTANCE_NOT_FOUND`、`AGENT_INSTANCE_CAPACITY`、`RUN_ALREADY_ACTIVE`、`INTERRUPT_NOT_PENDING`、`RECURSION_LIMIT`、`TOOL_TIMEOUT`）。
- server → runtime 客户端必须 `httpx.AsyncClient(timeout=..., trust_env=False)`；禁止无 timeout；502/503 降级语义明确（不得吞错）。

## 14. Webhook（server → 外部）

- 事件体：`{id, type, created_at, data}`；头：`X-Event-Id`（幂等）、`X-Signature: t=<unix>,v1=<hex hmac-sha256 of "t.body">`、`X-Webhook-Attempt`。
- 接收方 2xx 视为成功；3xx 不跟随；重试指数退避（如 5s/30s/5m/30m/2h，最多 N 次）；超时 10s；目标域名白名单；签名密钥不落日志。
- 接收方必须按 `X-Event-Id` 去重；事件类型新增向后兼容。

## 15. 契约测试与文档

- 每个端点：OpenAPI schema 测试（状态码/响应字段/错误形状）+ 鉴权拒绝测试（401/403/404）+ 幂等/并发测试 + 分页边界测试；SSE 端点测试事件序列信封/重连。
- `docs/api/openapi.json` 由 CI 生成并 diff（breaking 检查）；`docs/api/error-codes.md`、`docs/api/sse-events.md`、`docs/api/CHANGELOG.md`、`docs/api/deprecations.md`。
- 契约变更必须：AC 编号 + runtime/server/web 测试 + 文档 + 兼容/迁移说明（与 `testing.md` 一致）。

## 16. 禁止清单

- ❌ 直接返回 ORM/domain 实体、内部堆栈、密钥、PII。
- ❌ 自定义非标准错误格式（必须 problem+json）；用 detail 文本做客户端分支。
- ❌ 破坏性变更不改主版本、不加 Deprecation/Sunset 说明。
- ❌ 无幂等键/无并发控制的写接口、无上限分页、无 timeout 的上游调用。
- ❌ 公开端点未列入 `PUBLIC_PREFIXES`；越权返回 403 且带资源存在性线索。
- ❌ SSE 使用非统一帧格式/多行 data/无 `id` 无心跳；前端解析依赖未文档化字段。
