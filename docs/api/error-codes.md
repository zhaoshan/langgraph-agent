# API 错误码登记（新增 code 必须登记）

> 规范见 `.claude/rules/api-contracts.md` §4。错误统一 `application/problem+json`，客户端按 `code` 分支。

| code | HTTP | 说明 | 所属 context |
|---|---|---|---|
| `INVALID_MODEL` | 422 | 系统支持模型条目字段非法（id/provider/name/温度/token 上限等） | server/platform |
| `MODEL_NOT_FOUND` | 404 | 系统支持模型不存在 | server/platform |
| `MODEL_ALREADY_EXISTS` | 409 | 系统支持模型 id 已存在 | server/platform |

## Tools / 工具执行

| code | HTTP | 说明 | 所属 context |
|---|---|---|---|
| `INVALID_TOOL` | 422 | 工具定义非法（id/type/config/input_schema/timeout/retry/明文 secret_ref 等） | server/assets |
| `TOOL_NOT_FOUND` | 404 | 工具不存在 | server/assets |
| `TOOL_ALREADY_EXISTS` | 409 | 工具 id 已存在 | server/assets |
| `TOOL_ARGUMENT_INVALID` | runtime ToolResult.error_code | 工具参数缺失或类型不符 | runtime/tools |
| `TOOL_TIMEOUT` | runtime ToolResult.error_code | 工具执行超时 | runtime/tools |
| `TOOL_NETWORK_ERROR` | runtime ToolResult.error_code | 工具网络请求失败 | runtime/tools |
| `TOOL_HTTP_ERROR` | runtime ToolResult.error_code | 下游 HTTP 非 2xx | runtime/tools |
| `TOOL_SECRET_MISSING` | runtime ToolResult.error_code | secret_ref 无法解析 | runtime/tools |
| `TOOL_NOT_IMPLEMENTED` | runtime ToolResult.error_code | 内置/连接器能力在后续子阶段实现 | runtime/tools |
| `TOOL_TYPE_UNSUPPORTED` | runtime ToolResult.error_code | 工具类型无执行后端 | runtime/tools |
| `TOOL_MCP_ERROR` | runtime ToolResult.error_code | MCP 调用失败/返回错误 | runtime/tools |
