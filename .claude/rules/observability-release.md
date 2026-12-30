# 发布可观测性规范：指标采集 / 监控 / 告警 / APM（上线前检查）

> 本规范为**发布上线前的 harness 检查配置**：当前阶段可暂不实现采集/监控/告警，但每个上线版本必须逐项评估并在发布说明中记录状态（已实现/延期原因/负责人）。与 `engineering-standards.md` §7/§8 配合。

## 1. 目标与原则
- **三类信号统一**：Traces（Langfuse/LangSmith 兼容）、Metrics（时序聚合）、Logs（结构化）并行；用 `trace_id`/`request_id`/`run_id` 互相关联（OpenTelemetry Signals）。
- **Vendor-neutral 采集**：优先 OpenTelemetry SDK/Collector（批处理、重试、脱敏、采样在 Collector 层）。
- **指标用 Prometheus 语义**：RED（Rate/Errors/Duration）覆盖服务，低基数 labels；告警走 Alertmanager/Grafana Alerting；面向 SLO/症状而不是每个内部原因。
- **日志可检索**：生产结构化 JSON 日志进 ELK/OpenSearch/Loki；保留 `timestamp/level/service/business/trace_id/request_id/run_id/thread_id/agent_id/message`；脱敏密钥/PII。
- **APM 选型（开源/自建优先）**：OTel Collector + Prometheus + Grafana + Alertmanager + Loki/Tempo；或 SigNoz；错误追踪 Sentry；黑盒探测 blackbox_exporter；Langfuse/LangSmith 继续做 LLM/Agent trace 主视图，不替代服务 metrics/告警。
- **元监控**：监控/告警链路自身可用（Collector/Prometheus/Alertmanager 存活、告警送达测试）。

## 2. 指标采集清单（必须覆盖的埋点）
### 3 应用通用
- `http_requests_total{service,method,route,status}` + `http_request_duration_seconds` histogram（route 用模板路径，禁止 session_id/user_id/run_id label）；
- runtime 网关请求、下游超时/502 数量；进程资源（CPU/内存/事件循环 lag）；连接池/队列长度；
- Postgres(pgvector)/Redis/MinIO 可达性与错误计数；后台任务：仿真/诊断/评测/Copilot/outbox/清理 状态与耗时。

### Run / Agent 链路埋点（结构化日志优先，必要时 counter/histogram）
- `run`：`trace_id, run_id, thread_id, agent_id, agent_version, mode(draft/published), channel, status, total_latency_ms, first_response_ms, empty_reply, token_usage, model_calls`；
- `node`：`node_id, node_type, status, duration_ms`（低基数）；
- `tool`：`tool_name, type(http/mcp/skill/builtin), status(ok/error/timeout), duration_ms, payload_bytes, error_code, truncated`；
- `retriever`/`fusion`：`retriever_id, status(hit/empty/error/timeout), duration_ms, hit_count, kept/dropped, degraded`；
- `interrupt`：`created/resolved/expired` 计数与停留时长；`handoff`：队列长度/认领/交还；
- `compile`：`agent_id, status, duration_ms, findings_count`（缓存命中率）；
- `worker`：队列深度、租约冲突/fencing 拒绝、DLQ 数量、重试次数；
- 前端：页面关键错误上报、SSE 断线率与重连成功率。

### 日志规范（与 architecture-{runtime,server}.md 一致）
- 字段至少：`timestamp, level, service, business, trace_id/request_id, run_id/thread_id/agent_id(适用), message, duration_ms(适用), error_code(适用)`；
- 禁止输出密钥/PII/完整工具原文/完整 prompt；原文走 artifact 引用（`raw_ref`）；
- 日志级别：正常关键节点 INFO、降级/失败 WARNING、异常 ERROR；避免每 token/每条 chunk 打日志；ELK/Loki 建索引模板与保留策略。

## 3. 监控看板与告警建议（上线前至少具备）
- **服务总览**：QPS、成功率/5xx、p50/p95/p99、活跃 SSE 连接、进程资源、server↔runtime 下游错误；
- **Run 链路**：端到端耗时分解（节点/工具/检索/模型）、各阶段 p95、超时/降级次数、中断/恢复率；
- **工具/检索**：按工具成功率、超时率、错误码 Top、平均耗时；融合/检索命中与降级；
- **Worker/队列**：队列深度、租约接管、fencing 拒绝、DLQ、重试；
- **质量/渠道**：自动仿真/评测失败率、诊断失败率、widget 初始化失败、审批积压。

初始告警（与 §8 预算对齐，上线前按流量/业务确认）：
- run 端到端 p95 > 20s 或 p99 > 30s → WARNING/PAGE；
- 工具错误率 > 5%（10 分钟）或超时率 > 2% → WARNING；
- HTTP 5xx > 1%（5 分钟）或下游 502/超时突增 → PAGE；
- SSE 断流/异常关闭率 > 2% 或首响应 > 5s → WARNING；
- 队列积压 / DLQ 增长 / 租约冲突突增 → WARNING；
- 存活探测失败 → PAGE；监控自身不可达 → 运维告警。

告警质量要求：带 runbook/排障链接与 owner；分组/抑制/静默/维护窗口；自动 RESOLVED；只对可行动症状告警；发布前验证测试告警可达值班渠道。

## 4. 发布前检查清单（Release Readiness）
- [ ] 新增/修改流程有结构化日志（trace_id/业务标签）与阶段耗时字段；
- [ ] 新增外部依赖有 timeout/降级/错误计数，并计入 metrics/log；
- [ ] 关键路径有 SLO/性能预算（engineering-standards §8），无明显退化；
- [ ] 有对应看板或明确延期项（负责人/计划版本）；
- [ ] 关键失败/超时/降级有告警规则（或明确的过渡方案）；
- [ ] 日志/artifact 保留期、脱敏、访问权限已确认；
- [ ] 告警通道与升级路径已验证（含监控自身可用性）；
- [ ] 成本/采样策略已评估（高基数 labels、全量日志、trace 采样）。

## 5. 当前项目状态（记录）
- 规划中：Langfuse/LangSmith trace（每 run 一根 + 终态摘要）、artifact 归档（MinIO + Postgres TTL）随阶段 1/5 落地；Prometheus metrics/告警/日志采集在阶段 6 落地。
