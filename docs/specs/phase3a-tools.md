# 阶段 3A：工具注册表与执行器规格

> 对应 `plan/04-分阶段实施计划.md` 阶段 3 任务 1/2（3A 切片）与 AC-P3-01。
> 范围：server `assets` context 工具注册表 API + runtime `tools` context 工具执行器（builtin/http）+ secret_ref 解析 + tool/agent 节点接入。
> 非 3A 范围（后续 3B/3C）：技能市场、MCP 客户端真实执行、pgvector 检索、Store 记忆工具、MinIO artifact 归档。

## 1. 设计

- **Server `assets` context**：`tools` 表（`tool_id`、name/description/type/config/input_schema/timeout_seconds/retry/consequential/approval_required/enabled/created_by/timestamps）；`/api/v1/tools` CRUD；`tool:read` / `tool:manage` 权限点；`config.secret_ref` 仅允许 `env:VAR` / `secret://...` 引用，明文密钥拒绝入库（422）。
- **Runtime `tools` context**：
  - `domain`：`ToolResult`（`ok/data/error/error_code/truncated/attempts/duration_ms`）、`RetryPolicy`、参数 schema 校验、截断工具；
  - `application`：`ToolExecutionService`（按 type 分发 backend、参数校验、超时/异常收敛、结构化错误）；
  - `infrastructure`：`SecretResolver`（`env:` / `secret://env/` / `secret://NAME` 解析环境变量，不打印值）、`HttpToolBackend`（`httpx.AsyncClient(trust_env=False, timeout, follow_redirects=False)`；URL 模板替换、未消费参数按方法放 query/JSON body、headers `{{secret:...}}` 注入、`Idempotency-Key`、响应截断、5xx/超时/网络错误有限重试）、`BuiltinToolBackend`（`echo`、`current_time`、`webfetch`、`tavily_search`、`retriever_search`、`mcp_call`、`skill_call`、`handoff`、`store_memory`、`memory_search`）。
- **接入**：compilation `ToolRunnerPort` 由 `ToolExecutionService` 实现；`tool` 节点写入结构化 `tool_results`；`agent` 节点 `StructuredTool` 返回 `ToolResult` JSON（错误模型可见）。

## 2. 验收标准（EARS）与测试映射

| AC | 句式 | 测试映射 |
|---|---|---|
| AC-P3A-01 | WHEN 调用 `/api/v1/tools` CRUD，THE SYSTEM SHALL 持久化并按 tool_id 维护工具定义；IF 重复 THEN 409 `TOOL_ALREADY_EXISTS`；IF 不存在 THEN 404 `TOOL_NOT_FOUND`；IF 字段/类型/config 非法或含明文 secret_ref THEN 422；DELETE 返回 204 | `server/tests/test_assets_tools.py::test_tools_registry_crud__AC_P3A_01`、`test_tools_validation_errors__AC_P3A_01` |
| AC-P3A-02 | WHEN runtime 执行 builtin 工具，THE SYSTEM SHALL 返回统一 `ToolResult`（ok/data/error/error_code/truncated/attempts/duration_ms）；IF 参数缺失/类型错误 THEN `TOOL_ARGUMENT_INVALID`；IF 未实现内置工具 THEN `TOOL_NOT_IMPLEMENTED` | `runtime/tests/test_phase3a_tools.py::test_builtin_tools_and_argument_validation__AC_P3A_02` |
| AC-P3A-03 | WHEN 执行 http 工具，THE SYSTEM SHALL 使用 `trust_env=False` + timeout，按模板/方法拼装请求并解析 `{{secret:...}}`；对 5xx/超时/网络错误按 retry 上限重试并返回 `TOOL_TIMEOUT`/`TOOL_HTTP_ERROR`/`TOOL_NETWORK_ERROR`；4xx 不重试；超长响应截断并标 `truncated=true`；支持 `Idempotency-Key` | `test_http_tool_headers_template_retry_truncation__AC_P3A_03`、`test_http_tool_errors_and_no_retry_4xx__AC_P3A_03` |
| AC-P3A-04 | WHEN tool 节点或 agent 节点调用工具，THE SYSTEM SHALL 通过新执行器执行并写入结构化结果；`retriever_search` 未装配检索器/未解析到检索器时返回结构化错误（不再返回 phase 1 占位文案） | `test_tool_node_and_agent_tool_integration__AC_P3A_04` |
| AC-P3A-05 | WHEN secret_ref 为 `env:VAR` / `secret://env/VAR` / `secret://name` 或缺失，THE SYSTEM SHALL 分别解析环境变量/规范化变量名/返回缺失错误，且日志与响应不泄露密钥明文 | `test_secret_resolver__AC_P3A_05` |

> 收敛（2026-12-31）：平台工具注册表仅允许 `type=http`；AgentSpec 内联工具仅允许 `builtin`（含 `mcp_call`/`skill_call`/`retriever_search` 等内置执行器）与 `http`；runtime `ToolExecutionService` 注册 `builtin`/`http` 两个后端，`mcp`/`skill`/`retriever` 不再作为用户工具类型。
