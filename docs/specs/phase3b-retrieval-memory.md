# 阶段 3B：检索（pgvector）与记忆（Store）规格

> 对应阶段 3 任务 4/5（3B 切片）。范围：server 知识库集合/文档导入切片/检索 API；runtime pgvector 检索器、retrieval 节点融合、builtin `store_memory`/`memory_search`（LangGraph Store）。
> 边界：当前 embedding 为确定性 64 维哈希向量（与 server/runtime 共用算法），真实 embedding provider 后续通过配置替换；rerank/LLM 冲突判定留待 3C+。

## 验收标准（EARS）

| AC | 句式 | 测试映射 |
|---|---|---|
| AC-P3B-01 | WHEN 调用 `/api/v1/knowledge/collections` 创建集合并导入文档，THE SYSTEM SHALL 切片并写入 `knowledge_chunks`（含 embedding）；`POST .../search` 返回带 source/score 的证据；不存在集合/文档返回 404；空内容返回 422 | `server/tests/test_assets_knowledge.py::test_knowledge_collection_document_search__AC_P3B_01` |
| AC-P3B-02 | WHEN runtime `PgVectorRetriever` 检索，THE SYSTEM SHALL 按 collection 查询 pgvector、按 min_score/top_k 过滤并返回证据；IF 数据库不可用/超时 THEN 记录告警并降级返回 `[]` | `runtime/tests/test_phase3b_retrieval_memory.py::test_pg_retriever_query_and_degrade__AC_P3B_02` |
| AC-P3B-03 | WHEN retrieval 节点配置 fusion，THE SYSTEM SHALL 对证据去重并按 `alpha/beta/gamma/min_final_score/top_k` 计算融合分排序输出 `retrieved_docs` | `test_fusion_and_retrieval_node__AC_P3B_03` |
| AC-P3B-04 | WHEN 调用 builtin `store_memory` / `memory_search`，THE SYSTEM SHALL 按 namespace/key 写入与检索 LangGraph Store，返回 items（含 score），缺 key/namespace 返回 `TOOL_ARGUMENT_INVALID` | `test_memory_tools__AC_P3B_04` |
