# 阶段 3D：Deep Agent v1（`deep_agent` 节点）规格

> 对应阶段 3 任务 8 与 AC-P3-07/08/09 的核心编译与安全默认集。范围：`deep_agent` 节点类型、Spec 字段、校验规则、`create_deep_agent` 编译器适配（subagents/backend/permissions/skills/memory/interrupt_on/rubric/planning）。
> 已实现的安全默认：默认 `state` backend；仅允许 `state/store/filesystem(root_dir 白名单)/composite`，`sandbox` 在阶段 6 前拒绝；`filesystem` 必须显式 `root_dir` 且禁止根目录/`..`；子 Agent/权限/rubric 校验。
> 边界：SSE 的细粒度 `subagent.start/delta/end` 与 `todo.updated` 专用事件流、技能市场/MinIO 目录加载在后续增强中实现；当前子 Agent/文件系统能力通过编译与执行验证。

## 验收标准（EARS）

| AC | 句式 | 测试映射 |
|---|---|---|
| AC-P3D-01 | WHEN 提交含 `deep_agent` 节点（model/prompt/subagents/backend/permissions/interrupt_on/rubric）的合法 Spec，THE SYSTEM SHALL 编译为 `create_deep_agent` 节点并可执行（FakeChatModel 返回回复，state 保留 messages） | `runtime/tests/test_phase3d_deep_agent.py::test_deep_agent_compile_and_run__AC_P3D_01` |
| AC-P3D-02 | IF deep_agent 缺少 model/prompt、subagent 缺 name/description/重名/引用未定义 tool/model/prompt、permissions/rubric 非法、或使用阶段 6 之前的 sandbox backend，THEN 校验 SHALL 返回结构化 error findings | `test_deep_agent_validation_findings__AC_P3D_02` |
| AC-P3D-03 | WHERE 未显式配置 backend，THE SYSTEM SHALL 使用 state backend（无宿主 FS/shell）；filesystem backend 必须显式 root_dir 白名单且不能为根目录或包含 `..` | `test_deep_agent_backend_safety__AC_P3D_03` |
