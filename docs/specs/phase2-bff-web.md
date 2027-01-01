# 阶段 2：BFF + Web 工作台 规格与实现记录

> 状态：**已完成（2026-12-30）**；对应 `plan/04-分阶段实施计划.md` 阶段 2（含阶段 5 自动化评测入口/数据模型预留）。
> 实现：`langgraph-agent-server/app/contexts/{authoring,execution,quality}` + `langgraph-agent-web`。

## 1. 范围

- **Server BFF（:8082）**：Postgres（psycopg async pool）+ ensure_schema 幂等迁移；Authz dev provider + 权限点；定义层（agents/agent_specs draft、published_pointers、graph_layouts、agent_audits）；发布锁（Redis SET NX PX，降级进程内锁）；runtime internal 客户端（httpx trust_env=False + timeout）；problem+json 统一错误。
- **定义层 API**：Agent CRUD、草稿读写（`base_spec_hash` 409 / `If-Match` 412）、编译校验（代理 runtime）、静态审计 v1、发布（编译校验 + 加载 runtime + 切指针，版本 semver 递增）、版本列表、回滚、删除版本、结构差异、图布局。
- **会话代理**：`/api/v1/threads`（创建会话：解析 published/draft 版本 → 推 runtime 加载实例 → 建 thread → 落台账）、`/runs`（SSE 透传 + 旁路台账 `session_messages`/`session_runs`）、resume/cancel、state/history/fork、SSE 回放（`last_event_id`）。
- **质量/评测预留（阶段 5）**：`eval_datasets`/`eval_items`/`eval_evaluators`/`eval_experiments`/`eval_results` 表；`/api/v1/eval/{status,datasets,items,evaluators,experiments}`；数据集/条目可 CRUD；experiment runner 返回 501 `EVAL_NOT_IMPLEMENTED`；会话/消息 `source` 支持 `manual|simulate|auto_sim|eval|online`（`source=eval` 评测隔离）。
- **Web（Vite+React19+TS+Tailwind v4+zustand+router7+React Flow）**：Agent 首页/新建/导入 JSON；构建工作台（参考 parlant-agent-web 编排页：56px ctxbar（返回/头像/名称/未发布徽标/版本 + 校验/配置审计/导出 JSON/版本历史/试跑/保存草稿/发布新版本弹窗（版本号 + 差异预览））+ 可拖动宽度分组模块导航（计数/提示）+ 模块 tip banner；模块采用 master-detail：图编排为「React Flow 画布（画布内悬浮新建节点）｜ 可收起右侧属性面板」两栏（面板头部固定：节点信息/标题/当前入口提示/设为入口/删除节点（二次确认）/从该节点添加边位于最上方，边详情/描述与删除边位于最上方；内容区滚动并按「核心配置/模板与输出/高级参数/Router 规则/高级 edges JSON」分组折叠；点击节点/边自动展开面板，拖拽连线、条件 when/默认分支编辑）、状态通道与提示词为列表+检查器、工具为列表+检查器；基础信息&模型、系统提示&模板（高级，含默认预设补全）、状态通道（含核心通道预设补全）、运行设置；全局消息/错误/校验 findings 与审计结果弹窗）；空白创建默认预设（p_system/p_greeting + 7 个核心通道 + reply→finish 起始图；default/fast 模型默认指向系统目录中的 deepseek:deepseek-flash，保证创建后即可在模型目录中匹配）；Playground（流式对话、节点时间线、状态检查器、interrupt 表单、checkpoint 时间旅行/fork、trace 摘要）；版本页（版本列表/发布/回滚/差异对比）；评测预留页。

## 2. 验收标准（EARS）与测试映射

| AC | 句式 | 测试 / 验证 |
|---|---|---|
| AC-P2-01 | WHEN 保存草稿，THE SYSTEM SHALL 持久化 draft spec 并显示未发布差异；IF base_spec_hash 不匹配 THEN 409（If-Match 不匹配 412） | `tests/test_phase2_api.py::test_spec_draft_save_and_conflicts__AC_P2_01`；`BuildPage.test.tsx` |
| AC-P2-02 | WHEN 校验，THE SYSTEM SHALL 返回编译器 error/warning 并阻断发布 | `test_validate_and_audit_and_block_publish__AC_P2_02`；`BuildPage.test.tsx` |
| AC-P2-03 | WHEN 发布，THE SYSTEM SHALL 递增版本、更新指针、加载 runtime、记录审计；IF 编译 error THEN 拒绝发布 | `test_publish_versions_and_pointer__AC_P2_03`；`VersionsPage.test.tsx`；e2e §4 |
| AC-P2-04 | WHEN 回滚，THE SYSTEM SHALL 切换指针且新会话用回滚版本、旧会话保持原版本 | `test_rollback_and_session_version_pinning__AC_P2_04`；`VersionsPage.test.tsx`；e2e §6 |
| AC-P2-05 | WHEN 在 Playground 试跑，THE SYSTEM SHALL 流式展示回复与节点时间线；draft 试跑不影响 published | `test_playground_draft_stream_and_published_untouched__AC_P2_05`；`PlaygroundPage.test.tsx`；e2e §7 |
| AC-P2-06 | WHEN run 在 human 节点暂停，THE SYSTEM SHALL 渲染基于 response_schema 的表单并可提交恢复 | `test_interrupt_resume_and_messages_ledger__AC_P2_06`；`PlaygroundPage.test.tsx`；e2e §8 |
| AC-P2-07 | WHEN 选择历史 checkpoint fork，THE SYSTEM SHALL 从该 checkpoint 重跑并展示结果 | `test_state_history_and_fork_proxy__AC_P2_07`；`PlaygroundPage.test.tsx`；e2e §9 |
| AC-P2-08 | WHEN 对比两版本，THE SYSTEM SHALL 展示节点/边/提示词/工具/状态的增删改差异 | `test_diff_between_versions__AC_P2_08`；`VersionsPage.test.tsx`；e2e §5 |
| AC-P2-09 | WHEN SSE 断开后按 offset 重连，THE SYSTEM SHALL 续传缺失事件 | `test_replay_stream_by_last_event_id__AC_P2_09`；`sse.test.ts`；e2e §10 |
| AC-P2-10 | WHEN 使用评测预留入口，THE SYSTEM SHALL 提供数据集/条目与预留实验入口，并记录 source 隔离 | `test_eval_reserved_data_model_and_source_isolation__AC_P2_10`；`EvalPage.test.tsx`；e2e §11 |
| AC-P2-11 | WHEN 启动 runtime/server，THE SYSTEM SHALL 从环境变量 / `.env` 文件读取配置（缺失必需项如 DATABASE_URL/INTERNAL_TOKEN 时启动报错，无代码内硬编码默认） | `runtime/tests/test_settings_env.py`、`server/tests/test_settings_port.py`、`web/src/shared/api/client.test.ts` |
| AC-P2-12 | WHEN 手动创建空白 Agent，THE SYSTEM SHALL 提供默认可编译预设（p_system/p_greeting 提示词、核心状态通道 messages/intent/_route/approval/handoff/tool_results/retrieved_docs、reply+finish 起始图）；画布支持节点/边交互编辑与设入口、Router 规则在节点检查器中编辑 | `server/tests/test_phase2_api.py::test_default_spec_presets__AC_P2_12`、`web/src/features/build/presets.test.ts`、`web/src/features/build/graph/graphOps.test.ts`、`BuildPage.test.tsx`、`ExampleAgentWorkbench.test.tsx`（示例 Agent 工作台可行性与无损保存） |
| AC-P2-13 | WHEN 在图编排画布拖动节点并刷新页面，THE SYSTEM SHALL 通过 `/agents/{id}/layout/main` 持久化并恢复节点坐标；连续拖动按顺序串行保存 | `web/src/features/build/modules/GraphModule.layout.test.tsx` |
| AC-P2-14 | WHEN 用户在画布操作虚拟 START 节点或边，THE SYSTEM SHALL 支持选中/拖动/布局持久化/重置位置（虚拟 END 节点已移除，流程终点由 type=end 节点表示）；边默认使用贝塞尔曲线并支持线条类型（bezier/smoothstep/straight/step，入口边同样可调）、起点/目标下拉编辑与拖拽端点重连；节点四边中点均提供连接点，选中连线可拖动端点调整到左/右/上/下中点并持久化到 `graph_layouts`（含默认分支与入口边） | `web/src/features/build/modules/GraphModule.layout.test.tsx`、`web/src/features/build/graph/graphOps.test.ts`、`web/src/features/build/graph/GraphCanvas.test.tsx` |

## 3. BFF API（/api/v1）

```
GET/POST /api/v1/agents                     GET/DELETE /api/v1/agents/{id}
GET  /api/v1/agents/{id}/spec?version=draft
PUT  /api/v1/agents/{id}/spec               {spec, base_spec_hash?}（If-Match 可选）
POST /api/v1/agents/{id}/spec/validate      POST /api/v1/agents/{id}/audit
POST /api/v1/agents/{id}/publish            {version?}
GET  /api/v1/agents/{id}/versions
POST /api/v1/agents/{id}/rollback           {version}
DELETE /api/v1/agents/{id}/versions/{version}
GET  /api/v1/agents/{id}/diff?from=&to=
GET/PUT /api/v1/agents/{id}/layout/{graph_id}

POST /api/v1/threads        {agent_id, version?, mode, user_id?, tenant_id?, channel?, source?, metadata?}
GET  /api/v1/threads?agent_id=   GET /api/v1/threads/{thread_id}
GET  /api/v1/threads/{thread_id}/messages
POST /api/v1/threads/{thread_id}/runs      {input?, stream?, context?}  → SSE 或 JSON
GET  /api/v1/runs/{run_id}
GET  /api/v1/runs/{run_id}/stream?last_event_id=
POST /api/v1/runs/{run_id}/resume          {resume, stream?, context?}
POST /api/v1/runs/{run_id}/cancel
GET  /api/v1/threads/{thread_id}/state|history?limit=
POST /api/v1/threads/{thread_id}/fork      {checkpoint_id?, update, as_node?}

GET  /api/v1/eval/status
GET/POST /api/v1/eval/datasets              GET /api/v1/eval/datasets/{id}
POST/GET /api/v1/eval/datasets/{id}/items
GET  /api/v1/eval/evaluators                GET/POST /api/v1/eval/experiments（POST 暂 501）
```

## 4. 预留的阶段 5 评测数据模型

- `eval_datasets(dataset_id, agent_id, name, description, schema, created_by, created_at, updated_at)`
- `eval_items(item_id, dataset_id→cascade, input, expected_output, metadata, source_trace_id, created_at)`
- `eval_evaluators(evaluator_id, name, type, config, score_config, created_at)`
- `eval_experiments(experiment_id, dataset_id, agent_id, agent_version, status, config, summary, created_by, created_at, started_at, finished_at)`
- `eval_results(result_id, experiment_id→cascade, item_id, trace_id, status, scores, output, created_at)`
- 隔离口径：`user_sessions.source` / `session_messages.source` 支持 `eval`（以及 `auto_sim`/`simulate`/`online`）；评测 runner/评分器/数据集实验/发布门禁在阶段 5 实现（`POST /api/v1/eval/experiments` 当前返回 501 `EVAL_NOT_IMPLEMENTED`）。

## 5. 复现命令

```bash
docker compose -f deploy/docker-compose.yml up -d
cd langgraph-agent-server && .venv/bin/pytest -q          # 12 passed
cd langgraph-agent-server && .venv/bin/python scripts/e2e_phase2.py   # 真实 runtime+server 端到端
cd langgraph-agent-web && npm test && npm run build && npm run lint
```

## 6. 已知边界

- 会话台账/SessionRun 已落 Postgres；SSE 事件回放缓冲在 server 进程内存（跨重启/多实例回放待阶段 6 改 Redis/DB）。
- 流式 SSE 代理为 POST 流式透传 + 完成后回放；进行中 run 的跨连接实时 attach 待阶段 6。
- 工具/检索/技能/MCP/记忆/中间件完整配置、自动仿真、诊断、Copilot 在阶段 3/5；本阶段工具模块为简单注册，节点执行仍走 runtime 最小连接器。
- 权限点/Authz 为 dev provider（全权限）；IAM/gateway、多租户隔离在阶段 6。
