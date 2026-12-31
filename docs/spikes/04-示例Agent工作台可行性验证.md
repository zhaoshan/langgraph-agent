# 示例 Agent 工作台可行性验证（2026-12-31）

> 目标：验证 `examples/agent-spec.example.json`（智能客服示例）能否基于当前阶段 2 的构建工作台完成加载、查看、编辑、校验、保存、发布与试跑；记录能力边界与后续优化项。
> 环境：本地运行中的 runtime `:8010`（`FAKE_MODELS=true`）与 server `:8082`（Postgres + 复用 iam-redis），Web 通过 Vitest 渲染真实示例规格验证。

## 1. 结论

**可行**：示例 Agent 可无损导入当前构建工作台并走通「编辑草稿 → 校验 → 审计 → 发布 → 试跑（含 human interrupt/resume）」链路；工作台已建模字段均可正常查看/编辑，未建模字段在编辑保存时原样保留（不丢数据）。

## 2. 验证结果

### 2.1 后端真实 HTTP/SSE 链路

| 步骤 | 结果 |
|---|---|
| `POST /api/v1/agents` 导入示例 spec | 201 创建成功，18 个顶层 section 完整落库 |
| `GET /api/v1/agents/{id}/spec?version=draft` | 返回完整 spec（9 节点 / 8 边 / 5 通道 / 4 工具 / 3 提示词 / 2 模型） |
| `POST .../spec/validate` | `ok=true`，errors=[]、warnings=[]（compiler 1.0.0） |
| `POST .../audit` | `ok=true`，findings=[] |
| `PUT .../spec` 原样保存 | 200，spec_hash 不变，18 个顶层 section 逐项相等 |
| `POST .../publish` | 200，发布 `1.0.0`，published 指针切换成功 |
| Draft 试跑「我想提前结清，怎么办理？」 | `run.completed success`，节点路径 `load_memory → intent_router → knowledge_agent → finish` |
| Published 试跑「账户查询」 | 节点路径 `load_memory → intent_router → account_agent → approval`，在 `approval` 产生 `interrupt.requested`（`response_schema` 含 `approved:boolean`、`note:string`） |
| `POST /api/v1/runs/{run_id}/resume {approved:true}` | 从 `approval` 继续 → `finish`，`run.completed success` |

### 2.2 Web 工作台回归（`ExampleAgentWorkbench.test.tsx`）

- 导航计数正确：2 models / 3 prompts / 9 nodes / 5 channels / 4 tools。
- 基础信息、提示词、状态通道、工具、运行设置均可展示示例数据。
- 图编排：9 个节点全部渲染；Router 规则展示并可编辑；节点标题可编辑。
- 无损保存：在工作台修改节点标题与 Agent 描述后保存，`middleware`、`memory`、`retrievers`、`interrupts`、`mcp_servers`、`guardrails`、`subgraphs`、`evaluation`、`deployment`、`metadata` 以及节点未建模字段（`middleware`、`function`、`kind`、`payload_from`、`on_timeout` 等）与分支边结构均保持不变。

## 3. 当前工作台能力边界（可见但暂不可在 UI 编辑，保存时保留）

- 顶层未建模模块：`middleware`、`memory`、`interrupts`、`retrievers`、`mcp_servers`、`guardrails`、`subgraphs`、`evaluation`、`deployment`、`metadata`、`context_schema`。
- 节点未暴露字段：
  - `load_memory`：`function`、`tags`；
  - `agent` 节点：`middleware`；
  - `retrieval` 节点：`retrievers`、`query_from`、`top_k`、`min_score`、`rerank`、`fusion`；
  - `human` 节点：`kind`、`payload_from`、`on_timeout`；
  - `handoff` 节点：`queue`、`reason`；
  - `router` 节点：`mode`；
  - 节点 `description`。
- 条件边：可编辑 `when` 与 `default`，分支目标 `to` 与新增分支需在「高级 edges JSON」编辑。
- 工具：工具 id 不可改名；`config` / `input_schema` 通过 JSON 文本编辑（可覆盖示例中的 HTTP config 与 `secret_ref`）。
- 提示词：`variables` 仅展示不可编辑。
- 画布：节点拖拽位置仅保存在页面内存，未接入已存在的 `/agents/{id}/layout/{graph_id}` 接口，刷新会丢布局。

## 4. 运行时边界

- 当前 runtime 工具/检索连接器为阶段 1 最小实现（fake/echo/空检索）；示例中的 HTTP 工具（`get_account`/`create_refund`）、pgvector 检索与 middleware 真正执行在阶段 3 落地。因此当前试跑结果用于验证图结构、路由、HITL 中断/恢复，不代表真实工具/检索效果。

## 5. 建议后续优化（随阶段 3）

1. 图编排节点属性抽样补齐：`human`（kind/payload_from/on_timeout）、`retrieval`（retrievers/fusion）、`handoff`（queue/reason）、节点 `description`/`middleware`/`function`。
2. 边检查器支持编辑分支目标 `to` 与新增条件分支。
3. 新增 `Middleware` / `Retrievers` / `Memory` / `Interrupts` 模块（或统一高级 JSON 编辑器）覆盖示例的顶层配置。
4. 接入 `graph_layouts` 持久化画布位置。
