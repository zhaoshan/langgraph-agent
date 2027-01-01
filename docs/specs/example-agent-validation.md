# examples/agent-spec.example.json 适配性验证

> 验证时间：2026-12-31。对象：`examples/agent-spec.example.json` 对当前 runtime/server/前端设计的适配性。

## 结论

- **编译校验**：`CompileAgentSpecUseCase` 通过，0 errors / 0 warnings。
- **静态审计**：server `audit_spec` 0 findings。
- **工具类型/参数**：全部符合收敛后的工具模型（平台工具仅 `http`；Agent 内联工具仅 `builtin`/`http`）。
- **端到端**：`e2e_example_agent.py`（离线 FakeModels 复核通过；真实 DeepSeek 链路已验证，联网搜索需配置 `TAVILY_API_KEY`）。

## 适配明细

| 区域 | 状态 | 说明 |
|---|---|---|
| models | ✅ | 使用平台 `platform_models` 中的 DeepSeek 配置；`model_fallback` 指向存在的 `fast` key |
| graph 路由 | ✅ | `intent_router` 账户 → `approval`（human 审批）→ `account_agent`；知识 → `retrieve_kb` → `knowledge_agent`；转人工 → `transfer` |
| tools | ✅ | `memory_search` / `tavily_search` 为 `builtin`；`get_account` / `create_refund` 为 `http`（mock service 8310） |
| retrievers | ✅ | `kb_help_center` → `help_center` pgvector 集合；检索证据注入 `knowledge_agent` prompt |
| middleware | ✅ | `model_retry` / `pii` 已挂载到 `knowledge_agent` 与 `account_agent`，全部 7 条配置均被节点引用 |
| human 审批 | ✅ | `approval` human 节点 `response_schema` 含 `approved`；批准才进入 `account_agent` |
| recursion_limit | ✅ | 已修复 runtime：`graph.recursion_limit` / `runtime.recursion_limit` 现在写入实例并在执行时生效（示例 30） |
| memory | ⚠️ 部分 | `load_memory` 通过 builtin `memory_search` 真实执行；`memory.long_term` 声明已对齐读取工具名，但自动绑定/TTL 清理仍是后续能力 |
| guardrails | ⚠️ 声明保留 | `guardrails.input/output` 尚无运行时执行器；当前实际生效的脱敏是 middleware `pii`（mode=mask） |
| interrupts timeout | ⚠️ 声明保留 | human `timeout_seconds` / `on_timeout` 当前仅校验/记录，超时调度在后续阶段 |
| runtime 其他字段 | ⚠️ 声明保留 | `run_timeout_seconds`、`durability`、`max_concurrency` 尚未在 runtime 执行层强制生效；`evaluation/deployment/subgraphs` 为预留元数据（subgraphs/mcp_servers 为空） |

## 本次修正

1. runtime `GraphInstance` 记录 spec 的 `recursion_limit`，`RuntimeService` 执行时优先使用实例值。
2. 示例工具改名为 `tavily_search`（不再用 `webfetch` id 承载 Tavily 查询）。
3. `memory_search` 的 `namespace` 在示例定义与目录中统一为 string（`user:demo`）。
4. `load_memory` 使用 `memory_search` 工具节点并统一 namespace。
5. 示例节点挂载 `model_retry` / `pii`，消除未引用 middleware 配置。
6. `memory.long_term` 读取声明改为 `memory_search`，与当前实际执行路径一致。
