# 统一工程规范（边界条件 / 错误处理 / 多副本 / 并发 / 安全 / 兼容 / 可观测）

> 全项目强制。设计评审与交付前逐条对照；Stop hook 对可自动化项拦截校验。判定原则：**每个要求都要落到测试/断言或明确的代码机制上，不写“已考虑”。**
> 分层/DDD 约束见 `ddd-architecture.md`；接口规范见 `api-contracts.md`。

## 1. 边界条件
- 所有外部输入（HTTP body/query/header、SSE/事件、文件上传、模型输出、外部 API/MCP 响应、AgentSpec JSON）在边界层显式校验：类型、必填、长度上限、枚举、范围、空白串、Unicode/中文编码、`None`、空列表、重复项、超大 payload；**Pydantic request `extra="forbid"`**。
- 必须显式定义并测试：空/缺失/非法/边界值（0、负数、最大长度、超时、部分失败、非法 UTF-8）。
- 所有外部调用必须有**超时**（httpx/requests/boto3/subprocess/LLM/检索/工具）；有界重试与退避；禁止无上限循环/无界 `asyncio.create_task`；大结果必须截断并标明 `truncated`。
- 列表接口必须分页且有上限（`limit` max ≤ 200）；上传限制文件数/单文件大小/总大小（zip 防路径穿越与 zip bomb）。
- **图/状态边界**：AgentSpec 的节点/边/state 校验在编译期完成（未定义引用、不可达、循环缺 recursion_limit → error）；运行期 `recursion_limit`、run 超时、模型/工具调用上限必须有默认值。
- 每条边界规则至少有一个对应测试。

## 2. 错误处理
- API 错误统一 **RFC 9457 `application/problem+json`**：`title/status/detail/code`（+ `errors[]` 字段级、`request_id/trace_id`）；HTTP 状态语义见 `api-contracts.md` §3/§4。
- 领域错误在 domain 定义（无 HTTP 概念）→ application 透传/包装 → presentation 全局 handler 映射；禁止在 domain/application 抛 `HTTPException`。
- 禁止把内部堆栈、连接串、密钥、下游原始错误体回传前端；日志记录类型 + 上下文（脱敏）。
- 禁止裸 `except:` 与无说明静默吞错；捕获宽异常必须 `# noqa: BLE001` 并附原因 + 至少 warning 日志；可降级能力（检索/观测/雪崩保护/通知）失败不得中断主链路。
- 异步任务/子进程/SSE 生成器必须在超时、取消、异常、客户端断开路径清理（kill/cancel/close），不得泄漏。
- 前端必须处理 loading / 空态 / 错误态 / 重试恢复；错误信息对用户可读（解析 problem+json），不要只 `console.error`。

## 3. 多副本（多 pod）部署
- 正确性状态不得依赖进程内存：定义/版本/台账/thread/run/interrupt/checkpoint/store/队列/锁/对象存储以 Postgres/Redis/MinIO 为准；进程内缓存只允许作为可重建加速层。
- 所有实例可互换：新副本启动即可接管；启动/关闭幂等；后台任务（仿真、诊断、评测、Copilot、outbox relay、清理）多副本重复执行必须安全（`TaskLease` 租约）。
- **run 执行**：同一 thread 最多 1 个 active run；worker 需 thread 租约 + **fencing**（epoch 单调，过期写拒绝）+ 权威状态游标 + DLQ/reconciler；LangGraph 节点副作用要有幂等键（HTTP 工具 `idempotency_key`）。
- 幂等性：写接口支持 `Idempotency-Key`；DB 用唯一约束/原子条件 UPDATE/UPSERT，不依赖先查后写（见 `api-contracts.md` §5）。
- 配置（URL/端口/密钥/开关/模型名）全部来自 `Settings`/`env`/Spec，不写死本机地址；跨副本共享限流/配额需外部存储（Redis）。
- 新增内存态必须写明为什么单副本安全或多副本行为一致（交付说明中列出）。

## 4. 业务并发
- 共享资源竞争使用数据库原子操作（条件 UPDATE、唯一索引、事务）或显式锁；禁止 read-modify-write 竞态（发布指针切换、interrupt resolve、handoff claim、agent load single-flight）。
- 并发重复请求（双击/重试/SSE 重放）必须幂等（去重/upsert）；SSE `seq` 单调、重连续传（`Last-Event-ID`）。
- 异步并发调用使用 `asyncio.gather` + 超时控制；共享可变全局字典读写按 key + TTL GC；禁止跨请求泄漏。
- 并发/竞态场景必须有测试（409 冲突、重复消息不双写、超时取消、租约过期接管）。

## 5. 安全
- 密钥/凭据只放 `.env`、环境变量或密钥管理，**禁止提交 git、写日志、写前端、写测试夹具/文档示例真实值**；`.env.example` 只留占位符；Spec 只用 `secret_ref`。
- 除明确公开端点（`/api/v1/auth/*` 公开项、`/api/v1/widget/*` key+token+域名白名单）外，所有 API 必须经鉴权/授权依赖；`/internal/v1/*` 必须校验 `X-Internal-Token`（常量时间比较）；内部端口仅内网监听。
- 输入校验 + 输出编码：防路径穿越（zip/文件/对象 key 规范化与前缀校验）、命令注入（禁止 `shell=True`，参数列表）、SQL 注入（ORM/参数化，禁止字符串拼接）、SSRF（外部 URL 白名单 + 禁内网地址 + 不自动跟随重定向）、XSS（React 默认转义，禁止 `dangerouslySetInnerHTML`/`innerHTML` 写不可信内容）。
- 禁止 `eval`/`exec`/`pickle.load`/不安全 `yaml.load`/`new Function`；技能脚本与 `code` 节点在沙箱（资源/FS/网络限制）执行。
- 服务间内部 HTTP 客户端必须 `trust_env=False` 直连 + timeout；CORS 白名单最小化；敏感字段（api_key/secret/token）不出现在响应/异常/日志。
- 对象级授权（资源属于当前 tenant）+ 属性级授权（响应 allowlist、请求 `extra="forbid"`）；越权返回 404 不泄露存在性。
- 依赖变更必须通过 SCA 扫描（`/security-scan` 或 hooks）；不得引入未经评估的新第三方包。

## 6. 兼容性
- API/SSE 契约变更必须向后兼容（只增可选字段，不改语义/不改名；破坏性变更需 `/api/vN` 或新字段 + Deprecation/Sunset；见 `api-contracts.md` §7）。
- **AgentSpec 兼容**：`schema_version` 版本化；旧 spec 必须可加载（新字段有默认值、容忍 `null`）；`compilation/domain/spec.py`、server 校验器、web 类型三处同步；`compiler_version` 记录在编译结果。
- **Graph migrations**：图结构变更不得静默破坏已有 thread 的 checkpoint 恢复——thread 绑定 `agent_version`；不兼容变更提示「新版本起新 thread」。
- 数据库变更必须幂等迁移（Alembic 或 information_schema 检查再 ALTER），兼容已有表；不得破坏已有行。
- Python / Node / React 版本按各子项目锁定；不得引入需要本机编译的特殊依赖（除非已评估跨平台）。
- 不允许同步代码做阻塞网络/大文件 IO（async 路由内用 async 客户端或 `asyncio.to_thread`）。

## 7. 可观测性
- 结构化日志带上下文字段：`trace_id`、`request_id`、`run_id`、`thread_id`、`agent_id`、`tenant_id`（适用时）；禁止打印密钥/PII/完整 prompt/工具原文；错误日志含异常类型 + 关键输入（截断）。
- 新外部调用（LLM/检索/工具/HTTP/MCP）必须可观测：接入 trace span（Langfuse/LangSmith 兼容），含 input/output 摘要或 artifact 引用、耗时、错误级别。
- **每个 run 一根 trace**：根 span metadata（agent_id/agent_version/mode/thread_id/run_id/channel/tenant）+ 终态摘要（node_path/tools/interrupts/model_calls/token_usage/latency_ms/degraded/empty_reply）；node/model/tool/retrieval span。
- 新 API/关键业务流程需有可定位日志或指标（耗时、队列长度、失败原因、错误码）；前端关键失败态记录但不泄露敏感信息。
- 观测代码不得成为主链路单点：观测失败捕获降级，不得影响响应正确性。

## 8. 性能规范（阶段耗时与问答/运行全链路预算）

> 性能是功能的一部分：任何新功能（节点/工具/检索/中间件/前端）交付前必须评估其对一个 run 全链路耗时的影响，并在日志/span 中带 `*_ms` 阶段计时。

### 8.1 硬性要求
- **外部调用批量与超时**：LLM/embedding/检索/工具/HTTP 必须显式 timeout + 有界重试/降级；同类多条输入必须批量请求（禁止在请求路径逐条调用 N 次外部服务）。
- **请求路径零阻塞**：非关键路径（artifact 上传、日志落盘、指标上报、通知、统计）必须异步/后台且失败仅告警；禁止在请求路径同步写大对象/同步 IO。
- **可降级**：embedding/LLM/检索/artifact 失败或超时必须降级（仍返回答案/证据/跳过），记录 `degraded`/warning（带 trace_id）。
- **缓存**：重复 embedding/检索/编译结果允许带 TTL 或内容哈希缓存（编译结果按 `(spec_hash, compiler_version)`）；进程内缓存只做加速层。
- **禁止回归**：新功能不得让已测基准显著退化；涉及主链路的变更需记录基线（p50/p95）或说明理由。

### 8.2 阶段时间预算（默认基线，可配置但不得静默放宽）

| 阶段 | 目标（正常） | 告警阈值 | 硬超时/降级 |
|---|---|---|---|
| 普通 API（非下游） | p95 ≤ 300ms | p95 > 800ms | 按 Settings |
| DB 单次查询 | p95 ≤ 50ms | p95 > 200ms | 按客户端 timeout |
| Spec 编译/校验（编译缓存命中） | p95 ≤ 50ms | > 200ms | 编译失败返回 findings |
| 工具调用（外部/MCP/技能） | p95 ≤ 5s | > 8s | 工具 timeout（技能 30s/文本 60s） |
| 向量检索 | p95 ≤ 3s | > 6s | retriever timeout（默认 30s） |
| 证据融合确定性阶段 | p95 ≤ 100ms | > 300ms | 不阻塞 |
| 嵌入批量（≤20 条单次） | p95 ≤ 3.5s | > 5s | timeout 10s，降级 |
| 一轮 run 端到端（SSE 首响 → 最终回复） | p95 ≤ 15s | p95 > 20s / p99 > 30s | 各外部调用超时 + run_timeout |
| SSE 事件端到端延迟（node/message） | p95 ≤ 500ms | > 1s | 节流/批处理策略 |

### 8.3 计时与观测要求
- 每个新阶段必须记录 `*_ms` 耗时（结构化日志 + trace span metadata，带 `trace_id`/`run_id`）。
- 外部调用 span 必须包含 input/output（有界预览 + artifact 引用）与耗时/错误级别；失败/降级可计数（`degraded`、`error_code`）。
- 性能预算测试验证「计时字段存在/非负/超时降级路径」；不在单测中硬断言真实外部时延。

## 9. 交付门禁（Stop hook）

`.claude/hooks/stop-delivery-gate.sh` 每次收尾自动检查：lint（ruff/oxlint）、类型（mypy/tsc）、SAST（bandit + 策略）、secret 扫描、**DDD 依赖规则**（domain/application 禁止框架与外层导入；跨 context 禁止越层导入）、**测试文件与 AC 引用约束**、受限测试执行（pytest/vitest）。失败返回原因要求修复；`/quality-gate` 手动跑全量、`/security-scan` 跑 SAST+SCA。**不得通过删除测试/改小规则绕过门禁**；规则调整需同步更新本文件与验收说明。

## 10. 交付说明必备项

每次交付（/quality-gate 通过后）在总结中列出：
1. 对应 AC 列表与测试映射；
2. 新增/修改的 bounded context 与层（DDD 校验）；
3. 契约变更（API/SSE/Spec）与兼容/迁移说明；
4. 多副本/并发/幂等处理说明（新增内存态需说明原因）；
5. 安全要点（鉴权、校验、脱敏、密钥引用）；
6. 观测与性能影响（新增 span/指标/耗时预算）；
7. 未完成项/风险（如有）。
