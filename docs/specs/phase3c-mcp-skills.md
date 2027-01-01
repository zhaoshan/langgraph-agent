# 阶段 3C：MCP / 技能注册表与中间件配置规格（3C 切片）

> 范围：server MCP 服务器与技能注册表 CRUD（`/api/v1/mcp-servers`、`/api/v1/skills`）；runtime MCP 工具执行器（streamable HTTP，可注入 session 测试）；中间件工厂映射回归。
> 边界：技能脚本沙箱执行（阶段 6）与技能调度/市场 UI（后续 3E）暂不实现；MCP stdio 连接与工具发现缓存留待后续增强。

## 验收标准（EARS）

| AC | 句式 | 测试映射 |
|---|---|---|
| AC-P3C-01 | WHEN Agent 调用 builtin `mcp_call` 执行 MCP 工具，THE SYSTEM SHALL 通过 MCP session 调用 `call_tool`、解析 `auth_ref` 注入 Bearer、汇总 content/text 为 ToolResult；IF 缺 url/tool_name THEN `TOOL_CONFIG_INVALID`；IF 密钥缺失 THEN `TOOL_SECRET_MISSING`；IF 超时 THEN `TOOL_TIMEOUT`；IF 调用失败/工具返回错误 THEN `TOOL_MCP_ERROR` | `runtime/tests/test_phase3c_mcp_skills.py::test_mcp_tool_backend__AC_P3C_01` |
| AC-P3C-02 | WHEN 调用 `/api/v1/mcp-servers` CRUD，THE SYSTEM SHALL 校验 transport/url/command/auth_ref 并持久化；重复 409 `RESOURCE_ALREADY_EXISTS`；不存在 404 `RESOURCE_NOT_FOUND`；非法 422 `INVALID_RESOURCE` | `server/tests/test_assets_resources.py::test_mcp_servers_crud_and_validation__AC_P3C_02` |
| AC-P3C-03 | WHEN 调用 `/api/v1/skills` CRUD，THE SYSTEM SHALL 校验 mode（llm 需 prompt、script 需 script）并持久化；支持更新/禁用/删除 | `test_skills_registry_crud_and_validation__AC_P3C_03` |
| AC-P3C-04 | WHEN 编译带 middleware 配置的节点，THE SYSTEM SHALL 将 `summarization/tool_retry/model_retry/model_call_limit/pii/human_in_the_loop` 等配置映射为 LangChain middleware 实例 | `runtime/tests/test_phase3c_mcp_skills.py::test_middleware_mapping__AC_P3C_04` |
