# 示例 Agent 端到端可用性（example-agent-e2e）

> 目标：让 `examples/agent-spec.example.json` 的知识检索、联网搜索、账户查询、退款审批全链路真实可运行。
> 状态：已完成（2026-12-31）。

> 适配性验证结论见 `docs/specs/example-agent-validation.md`。

## 1. 能力调整

| 能力 | 实现 |
|---|---|
| 检索器 / `retrieve_kb` | 使用 `PgVectorRetriever` 查询本地 pgvector 知识库集合 `help_center`；检索证据注入 Agent system prompt；示例移除冗余 `search_kb` 工具，统一由 `retrieve_kb` 供证据 |
| `retriever_search` 内置工具 | `BuiltinToolBackend` 支持按 `config.retriever` 解析 spec.retrievers 并调用同一检索端口（`build_tools`/`compile_tool` 注入 `_resolved_retriever`） |
| `webfetch` / `tavily_search` | 新增 `tavily_search` 内置实现（`https://api.tavily.com/search`，`secret_ref`/`TAVILY_API_KEY`，超时/重试/截断/结构化错误）；示例使用独立工具 id `tavily_search`（`webfetch` 保留用于指定 URL GET 抓取） |
| Mock 业务服务 | 新增 `agent-mock-service/`（FastAPI + JSON 文件存储）：`GET /accounts/{id}`、`POST /refunds`（幂等）、`GET /orders/{id}`、`GET /refunds` |
| 知识库 seed | `POST /api/v1/knowledge/collections` 支持可选 `collection_id`；`scripts/seed_demo_resources.py` 幂等导入 `examples/demo-data/help_center/*.md` 到 `help_center` |
| 示例 Spec 修复 | 模型改为平台 DeepSeek；知识路由进入 `retrieve_kb`；账户/退款先经过 `approval` human 节点再进入 `account_agent`，移除重复 `human_in_the_loop` middleware；工具 URL 指向 mock 服务、重试字段对齐 runtime（`max_retries/backoff_ms`）；`load_memory` 改为真实 `memory_search` 工具节点 |
| 审批 | 使用 `human` 节点 `approval`（`response_schema: {approved: boolean}`），审批通过后 `account_agent` 才可调用 `create_refund`；拒绝走 `reply` 兜底 |

## 2. 验收标准（EARS）

| AC | 句式 | 测试映射 |
|---|---|---|
| AC-DEMO-01 | WHEN 导入 `examples/agent-spec.example.json`，THE SYSTEM SHALL 通过运行时编译校验且示例模型来自平台 DeepSeek 模型目录 | `e2e_example_agent.py`、`runtime/tests/test_phase1_compiler.py` |
| AC-DEMO-02 | WHEN 调用 `tavily_search`（`builtin=tavily_search`），THE SYSTEM SHALL 调用 Tavily Search 并返回 `{results:[{title,url,content,score}]}`；缺少 `TAVILY_API_KEY` 时返回 `TOOL_SECRET_MISSING` | `runtime/tests/test_phase3a_tools.py::test_tavily_search_builtin__AC_P3A_06` |
| AC-DEMO-03 | WHEN 调用 `retriever_search` 工具或 `retrieve_kb` 节点，THE SYSTEM SHALL 从 `help_center` 知识库检索并将证据注入 Agent 提示词 | `runtime/tests/test_phase3a_tools.py::test_retriever_search_builtin_resolves_spec_retriever__AC_P3A_06`、`e2e_example_agent.py` |
| AC-DEMO-04 | WHEN 创建指定 `collection_id` 的知识库，THE SYSTEM SHALL 支持固定 ID 并拒绝重复 ID（409）与非法 ID（422） | `server/tests/test_assets_knowledge.py::test_knowledge_explicit_collection_id_and_duplicate__AC_P3B_05` |
| AC-DEMO-05 | WHEN 调用 mock service 的账户/退款接口，THE SYSTEM SHALL 校验订单与金额、支持 `Idempotency-Key` 幂等并持久化退款记录 | `agent-mock-service/tests/test_api.py` |
| AC-DEMO-06 | WHEN 运行示例 Agent，THE SYSTEM SHALL 端到端通过知识问答、账户查询审批、退款批准/拒绝与取消退款不落单 | `server/scripts/e2e_example_agent.py`（真实模型与 `E2E_FAKE_MODELS=1` 均通过） |

## 3. 本地运行

```bash
# 1. 依赖服务（Postgres/pgvector；Redis 复用现有实例）
docker compose -f deploy/docker-compose.yml up -d

# 2. 启动 mock 业务服务（默认 127.0.0.1:8310）
cd agent-mock-service && uv sync && .venv/bin/python -m app.main

# 3. 导入 help_center 演示知识库（幂等）
cd langgraph-agent-server && .venv/bin/python scripts/seed_demo_resources.py

# 4. 启动 runtime / server / web
cd langgraph-agent-runtime && .venv/bin/python -m app.main
cd langgraph-agent-server && .venv/bin/python -m app.main
cd langgraph-agent-web && npm run dev

# 5. 自动端到端验证（真实模型；或 E2E_FAKE_MODELS=1 离线）
cd langgraph-agent-server && .venv/bin/python scripts/e2e_example_agent.py
```

联网搜索需在 `langgraph-agent-runtime/.env` 配置 `TAVILY_API_KEY`（真实值不入库；`.env.example` 仅占位符）。
