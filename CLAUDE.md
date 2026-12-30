# 基于 LangGraph 的 Agent Studio · 项目入口（CLAUDE.md）

> 给 Claude 看的项目总入口：定位、文档地图、目标架构、研发 Harness、关键约定都在这里。
> 当前状态：**阶段 0/1/2 已完成（2026-12-30）**——本地依赖栈、三应用骨架、编译器 + Runtime MVP、BFF（authoring/execution/quality 预留评测）+ Web 工作台（构建/React Flow/Playground/版本/评测预留）均已落地并端到端通过；阶段 3（工具·技能·MCP·检索·记忆 + Deep Agent v1）待开始。详见 `docs/specs/phase0-environment.md`、`docs/specs/phase1-compiler-runtime.md`、`docs/specs/phase2-bff-web.md`。

## 一、这是什么

对照 `../parlant-agent` 的 Agent Studio（可配置、可调度、可观测的生产级客服 Agent 系统），基于 **LangGraph** 重建一套同类体系：

- **单一事实源**：`agent-spec.json`（Schema 见 `plan/03-架构与核心设计.md` §5，示例 `examples/agent-spec.example.json`）。
- **核心链路**：`agent-spec.json` → 确定性编译器 → LangGraph `CompiledStateGraph` → thread/run 执行 → SSE 流式 → 观测/评测/仿真/诊断/Copilot。
- **三应用**：`langgraph-agent-web`（5173）→ `langgraph-agent-server`（8081，BFF/元数据）→ `langgraph-agent-runtime`（8000，LangGraph 执行引擎）。
- **数据**：PostgreSQL（定义/版本/台账/checkpoint/store/评测）、Redis（队列/租约/发布锁/限流）、MinIO（artifact/技能包）、pgvector（检索，Postgres 扩展）、Langfuse（主）/LangSmith（可选）观测。

## 二、文档地图

| 文档 | 内容 |
|---|---|
| `plan/README.md` | 总纲：结论、场景选择、架构摘要、阶段路线、风险 |
| `plan/01-parlant-agent-studio-解构.md` | parlant-agent Agent Studio 能力地图、设计模式、不可平移项 |
| `plan/02-LangGraph能力全景.md` | LangGraph / LangChain / Deep Agents / Agent Server / LangSmith 全量能力 |
| `plan/03-架构与核心设计.md` | 目标架构、Agent Spec Schema、编译器、Runtime、数据模型、API、Web 模块 |
| `plan/04-分阶段实施计划.md` | 阶段 0~7 任务/交付物/EARS 验收标准/估算 |
| `plan/05-LangSmith与Langfuse能力对照.md` | LangSmith 能力能否用 Langfuse 替代（观测/评测/提示词/标注可替代；Agent Server/Studio/Engine 不可替代） |
| `docs/README.md` | 技术文档索引（LangGraph OSS 官方文档中文整理，目录同 parlant-agent） |
| `docs/01-quickstart/` · `docs/02-concepts/` · `docs/03-production/` · `docs/04-execution-chain/` | LangGraph OSS 编排运行时原语中文文档（对应 plan/02 §1） |
| `docs/dev-process/01-研发Harness与工程规范.md` | 研发 Harness 说明、DDD/API 规范摘要、与 parlant-agent harness 差异 |
| `docs/specs/README.md` | 规格与 AC 模板 |
| `.claude/rules/*.md` | **强制约束**：testing / engineering-standards / ddd-architecture / architecture-{server,runtime,web} / api-contracts / observability-release |

## 三、研发 Harness（开发流程强制）

> `.claude/rules/`（约束）+ `.claude/hooks/`（自动拦截）+ `.claude/commands/`（场景命令）。
> 规则对 Claude 是上下文，**hooks 才是硬拦截**；不满足门禁的收尾会被 Stop hook 打回。

### 工作流（每个功能/缺陷都按此走）

1. 写规格：`/feature-spec <name>` → `docs/specs/<name>.md`：EARS 验收标准（`AC-<模块>-<序号>`）+ DDD 落位 + API 影响 + 测试映射。
2. 每个 AC 至少 1 个可执行测试（测试名/注释引用 AC 编号）；改生产代码必须同时改同子应用测试。
3. 实现后跑 `/acceptance-review` 与 `/quality-gate`，通过后再提交。
4. 部署前跑 `/deploy-check`；依赖/安全变更跑 `/security-scan`。

### Rules（`.claude/rules/`）

- `testing.md`：EARS + AC→测试 + DDD 分层测试约定（domain 纯单测 / application fake / presentation problem+json）。
- `engineering-standards.md`：边界/错误/多副本/并发/安全/兼容/可观测/性能预算 + 交付门禁。
- `ddd-architecture.md`：DDD 依赖规则（bounded context first，四层）、聚合/值对象/仓储/UoW/端口、命名、禁止清单。
- `architecture-server.md` / `architecture-runtime.md` / `architecture-web.md`（path-scoped）：各应用的 bounded context、目录结构、分层边界、契约、日志规范、禁止规则。
- `api-contracts.md`（path-scoped）：HTTP/JSON/SSE/鉴权/幂等/分页/版本化/错误模型（RFC 9457）/OWASP API Top10。
- `observability-release.md`：上线前可观测性检查。

### Hooks（`.claude/settings.json` → `.claude/hooks/`）

- `PreToolUse(Bash)` → `pre-bash-guard.sh`：拦截危险命令（rm -rf 根、force push main、`curl|sh`、git add .env）。
- `PostToolUse(Edit|Write)` → `post-edit-check.sh`：单文件快速检查（Python 语法+ruff+策略 SAST+**DDD import 检查**；web tsc+oxlint；依赖清单变更触发 SCA 提示）。
- `Stop` → `stop-delivery-gate.sh`：交付门禁——changed-lines ruff/mypy/bandit + web tsc/oxlint + **DDD 依赖规则** + secret/SAST + 同应用测试文件与 `AC-` 引用校验 + pytest/vitest；失败 exit 2 打回。
- `SessionStart` → `session-start.sh`：提示缺失工具链（`uv sync` / `npm install`）。
- 工具链：runtime/server `uv sync` 装 dev 组（pytest/ruff/mypy/bandit/pip-audit）；web `npm install`（vitest/jsdom/@testing-library）。
- 注意：changed-lines 门禁依赖 git 仓库（新仓库先 `git init` 并提交初始提交后再依赖 Stop 门禁）。

### Commands（`.claude/commands/`）

`/feature-spec <name>` · `/acceptance-review` · `/quality-gate` · `/security-scan` · `/deploy-check`

## 四、核心架构约定（务必先读）

1. **Spec-as-Source-of-Truth**：`agent-spec.json` 唯一事实源；`build_graph(spec)` 纯函数、确定性、无 LLM、无网络；指纹 `(spec_hash, compiler_version)`；**没有 Parlant 式运行时评估/评估缓存**。
2. **LangGraph-native**：扩展用一等 API（custom node、middleware、interrupt、checkpointer、store、stream modes、callbacks、`context_schema`）；不写 SDK patch。
3. **DDD 分包**：`app/contexts/<bounded_context>/{domain,application,infrastructure,presentation}`；依赖只能指向内层；跨 context 只走 `application/contracts.py` 或领域事件；**harness 会检查 import**。
   - server contexts：`identity` / `authoring` / `execution` / `assets` / `quality` / `channels` / `platform`
   - runtime contexts：`compilation` / `execution` / `tools` / `observability` / `platform`
   - **LangGraph/LangChain 只允许出现在 runtime `execution/infrastructure/engine/**`**（domain/application 用 `GraphEnginePort`）。
4. **版本化实例与草稿隔离**：`{agent_id}@{version}` / `@draft`；thread 绑定 `agent_version`；发布只切 `published_pointers`（server `authoring` 独占写）；进行中 thread 保持旧版本；版本永远向前。
5. **持久化**：Postgres 为权威（定义/版本/台账/runs/interrupts/checkpoints/store/评测）；Redis 队列/Streams/租约/发布锁/限流；MinIO artifact/技能；正确性不依赖进程内存。
6. **HITL 一等公民**：`human` 节点（`interrupt(payload, response_schema=…)`）+ `Command(resume=…)`；工具审批 middleware；审批中心 Console；超时/过期；resume 会重跑节点（副作用节点要拆开/幂等）。
7. **API 规范**（详见 `api-contracts.md`）：`/api/v1`；`application/problem+json`（RFC 9457：`type/title/status/detail/code/errors[]`）；`Idempotency-Key`；`ETag`/`If-Match`（412）；cursor 分页 `{items,next_cursor,has_more}`；SSE 统一信封 `{seq, ts, run_id, thread_id, type, data}` + `id`/`event`/`Last-Event-ID`/hbt；破坏性变更 → `/api/v2` + Deprecation/Sunset；请求 schema `extra="forbid"`；JSON `snake_case`；请求 id 用带前缀 opaque string。
8. **Deep Agents（`deep_agent` 节点）**：`create_deep_agent` 声明式配置（subagents / backend[state·store·filesystem·sandbox] / permissions[read·write allow·deny·interrupt] / skills / memory / interrupt_on / rubric / planning）；**默认 state backend、无宿主 FS/shell**；`deepagents` 仅允许在 `compilation/infrastructure` 与 `execution/infrastructure` import；SSE 增加 `subagent.*`、`todo.updated`（详见 `plan/03` §5.6/§9.1）。
9. **时间一律 UTC**（DB naive UTC，API ISO 8601 `Z`）；**服务间直连 `trust_env=False` + timeout**（本机代理陷阱）；**禁止打印密钥/PII/完整 prompt/工具原文**。
10. **Web feature-sliced**：`app/ → features/ → shared/`；API/SSE 只经 `shared/api`；feature 只通过 `index.ts` 对外。
11. **观测**：每个 run 一根 trace（根 span metadata + 终态摘要 node_path/tools/interrupts/tokens/latency/degraded）；node/model/tool/retrieval span；artifact 归档；观测失败降级不影响主链路。

## 五、目标目录地图（实现时按此落位）

```
langgraph-agent/
├── CLAUDE.md / README.md
├── plan/ · docs/（dev-process/ specs/ api/） · examples/
├── .claude/（rules/ hooks/ commands/ settings.json）
├── langgraph-agent-runtime/app/{main.py,bootstrap.py,config,shared,contexts/{compilation,execution,tools,observability,platform},api}
├── langgraph-agent-server/app/{main.py,bootstrap.py,config,shared,contexts/{identity,authoring,execution,assets,quality,channels,platform},api}
├── langgraph-agent-web/src/{app,features/*,shared}
└── deploy/（docker-compose：postgres[pgvector]/redis/minio[可选 profile]）
```

## 六、术语对照

AgentSpec=Agent 定义（图+提示词+工具+中间件+记忆+HITL） · Graph=图 · Node=节点 · Edge/Conditional edge=边/条件边 · StateChannel=状态通道 · Thread=会话线程（checkpointer） · Run=一次运行 · Interrupt=中断（审批/补输入/转人工） · Checkpoint=检查点 · Store=长期记忆 · Compile=编译（Spec→CompiledStateGraph） · Publish=发布（切指针） · Draft=草稿槽 · Simulation=自动仿真 · Diagnosis=会话诊断 · Evaluation=评测（dataset/evaluator/experiment） · Copilot=配置 Copilot（create/repair，只写草稿） · Deep Agent=Deep Agents harness 节点（`deep_agent`，规划/文件系统/子 Agent/技能/权限/沙箱）。

## 七、当前进度与下一步

- 已完成：计划文档（plan/）、示例 Spec、研发 harness（rules/hooks/commands/settings）、本文件。
- 下一步（见 `plan/04-分阶段实施计划.md`）：阶段 0 环境与选型验证（compose 栈、LangGraph spike、选型报告）→ 阶段 1 编译器 + Runtime MVP。
