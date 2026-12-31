# 阶段 3E：Web 资源管理与 Deep Agent 编排/Playground 展示规格

> 范围：Deep Agent 节点类型与属性面板；资源管理页（工具注册表/知识库/MCP/技能/Memory 浏览器）；Playground 子 Agent/todo 事件展示；实时 embedding 配置与 Langfuse trace 可用性。

## 验收标准（EARS）

| AC | 句式 | 测试映射 |
|---|---|---|
| AC-P3E-01 | WHEN 在构建工作台选择/新建 `deep_agent` 节点，THE SYSTEM SHALL 展示专用属性面板并支持编辑 backend（含 filesystem root_dir）、subagents、permissions、rubric、skills/memory、interrupt_on、planning | `web/src/features/build/BuildPage.test.tsx`（AC-P3E-01） |
| AC-P3E-02 | WHEN 打开 `/resources` 资源管理页，THE SYSTEM SHALL 提供工具注册表、知识库导入/检索、MCP 服务器、技能、Memory 浏览器的查询与创建/删除操作 | `web/src/features/resources/ResourcesPage.test.tsx` |
| AC-P3E-03 | WHEN Playground 收到 `subagent.start/delta/end` 或 `todo.updated` 事件，THE SYSTEM SHALL 展示子 Agent 状态/输出与 todo 列表 | `web/src/features/playground/PlaygroundPage.test.tsx`（AC-P3E-03） |
| AC-P3E-04 | WHEN 配置 OpenAI 兼容 embedding（EMBEDDING_MODEL/BASE_URL/SECRET_REF/DIMS）并导入/检索知识文档，THE SYSTEM SHALL 调用 `/embeddings` 获取向量（失败降级哈希向量）；知识切片按 embedding_dims 隔离查询 | `server/tests/test_embedding_provider.py`、`runtime/tests/test_phase3b_retrieval_memory.py` |
| AC-P3E-05 | WHEN runtime 完成 run 且 Langfuse 配置启用，THE SYSTEM SHALL 通过 CallbackHandler 上报 trace 并在 run 结束时 flush，不阻断主链路 | `runtime/tests/test_phase1_langfuse.py` + 手动/脚本验证 |
