# 平台工具版本化与 Agent 引用快照（3F）

> 目标：区分「系统预置/平台公共工具」与「Agent 自定义工具」，平台工具以版本化方式被 Agent 引用，并在发布时固化为 Agent 版本快照，保证可复现与链路隔离。

## 设计

- **平台工具版本化**：`tools` 表保存当前指针（`version`/`status`），`platform_tool_versions(tool_id, version, definition...)` 保存不可变历史版本；编辑定义字段自动递增版本并写新快照；`GET /api/v1/tools/{id}/versions`、`GET /api/v1/tools/{id}/versions/{n}` 查询历史。
- **系统预置目录**：`GET /api/v1/tools/builtin` 返回只读内置工具目录（current_time/echo/webfetch/tavily_search/retriever_search/mcp_call/skill_call/handoff/store_memory/memory_search），不落平台表。
- **AgentSpec 引用**：`spec.tools[]` 支持：
  - 自定义内联工具（原有格式，不变）；
  - 平台引用：`{ "id": "crm_query", "ref": "<platform_tool_id>", "ref_version": 1, "overrides": { "timeout_seconds": 9 } }`（`overrides` 仅允许 name/description/config/input_schema/timeout_seconds/retry/consequential/approval_required；config 浅合并）。
- **解析与快照**：
  - 草稿保留 `ref/ref_version/overrides`；`POST /api/v1/agents/{id}/spec/resolve-tools` 返回解析预览、`tool_refs`（resolved/latest/update_available）与 findings；
  - `validate` / `audit` / `publish` 与 runtime 加载（catalog facade）前均解析引用；
  - `publish` 将解析后的完整工具定义（含 `x-source={tool_id,version,overrides}`，不含 ref）写入已发布版本 spec；旧版本快照保持不变；
  - 平台更新后，Agent 需显式升级 `ref_version` 并发布新版本；`x-source` 可追溯来源。
- **错误码**：`TOOL_REF_NOT_FOUND`（引用/版本不存在）、`TOOL_REF_VERSION_INVALID`、`TOOL_REF_OVERRIDE_DENIED`（越权覆盖字段）。
- **Web**：工具模块支持「引用平台工具 / 添加系统预置 / 新建自定义工具」；引用工具显示固定版本、解析/最新版本与可升级提示，支持「升级到 vN」与「转为自定义副本」；自定义工具新增 `retry` 编辑。

## 验收标准（EARS）

| AC | 句式 | 测试映射 |
|---|---|---|
| AC-P3F-01 | WHEN 请求 `GET /api/v1/tools/builtin`，THE SYSTEM SHALL 返回系统预置内置工具目录 | `server/tests/test_tool_refs.py::test_builtin_tool_catalog__AC_P3F_01` |
| AC-P3F-02 | WHEN 平台工具更新定义，THE SYSTEM SHALL 递增版本并保留历史快照；Agent 发布时固化当前引用版本快照，旧版本不变；升级 ref_version 并发布新版本后使用新快照 | `test_platform_tool_versioning_and_agent_ref_snapshot__AC_P3F_02` |
| AC-P3F-03 | IF Agent 引用不存在的平台工具/版本或覆盖禁止字段，THEN validate SHALL 返回 `TOOL_REF_*` findings 且 publish 被拒绝；IF 覆盖合法字段 THEN 解析快照生效并记录 `x-source` | `test_tool_ref_errors_and_override_denied__AC_P3F_03`、`test_platform_tool_versioning...::AC_P3F_02` |
| AC-P3F-04 | WHEN 在工作台工具模块引用平台工具，THE SYSTEM SHALL 显示固定/解析/最新版本与升级提示，支持升级引用、转为自定义副本、添加系统预置与自定义工具 | `web/src/features/build/modules/ToolsModule.test.tsx` |

## 补充：系统预置执行器与 Agent 工具创建（2026-12-31）

- 系统预置工具目录新增 `mcp_call`（config.url/tool_name/auth_ref 调用远端 MCP Server，arguments 传参）与 `skill_call`（config.skill_id 调用技能注册表，当前支持 llm 模式；script 沙箱后续接入）。
- Agent 构建页「工具」模块：列表上方统一「＋ 添加工具」按钮弹出表单，内含三个 tab：引用平台工具 / 系统预置 / 新建 HTTP 工具；自定义新增仅支持 HTTP（method/url/secret_ref/input_schema）；MCP/Skill 通过系统预置工具引用并配置对应参数；不再提供执行类型切换。
- 平台工具创建页收敛为 HTTP 工具（移除 builtin/mcp/skill/retriever 执行类型选择）；系统内置工具（含 `mcp_call`/`skill_call`）统一在 Agent 构建页「添加工具 → 系统预置」引用；检索器在 Agent「检索器」模块维护。服务端平台工具 API 仅接受 `type=http`（其他类型 422）；AgentSpec 内联工具 `type` 仅支持 `builtin`（runtime 内置执行器）与 `http`，`mcp/skill` 通过 `builtin` 的 `mcp_call`/`skill_call` 使用，检索通过 retrieval 节点/`retriever_search` 使用。
- 移除通用内置 `http_request`：固定业务接口使用 `type=http` 平台/自定义 HTTP 工具；公开 URL 抓取使用 `webfetch`；联网搜索使用 `tavily_search`。
