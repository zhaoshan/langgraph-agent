# 阶段 3B：检索（pgvector）与记忆（Store）规格

> 对应阶段 3 任务 4/5（3B 切片）。范围：server 知识库集合/文档导入切片/检索 API；runtime pgvector 检索器、retrieval 节点融合、builtin `store_memory`/`memory_search`（LangGraph Store）。
> 边界：默认 embedding 由 `platform_models` 配置（OpenRouter `nvidia/nemotron-3.5-embed-1b`，2048 维）提供，按模型要求发送 `input_type=query/passage`；离线/测试可用确定性哈希降级。

## 验收标准（EARS）

| AC | 句式 | 测试映射 |
|---|---|---|
| AC-P3B-01 | WHEN 调用 `/api/v1/knowledge/collections` 创建集合并导入文档，THE SYSTEM SHALL 切片并写入 `knowledge_chunks`（含 embedding）；`POST .../search` 返回带 source/score 的证据；不存在集合/文档返回 404；空内容返回 422 | `server/tests/test_assets_knowledge.py::test_knowledge_collection_document_search__AC_P3B_01` |
| AC-P3B-02 | WHEN runtime `PgVectorRetriever` 检索，THE SYSTEM SHALL 按 collection 查询 pgvector、按 min_score/top_k 过滤并返回证据；IF 数据库不可用/超时 THEN 记录告警并降级返回 `[]` | `runtime/tests/test_phase3b_retrieval_memory.py::test_pg_retriever_query_and_degrade__AC_P3B_02` |
| AC-P3B-03 | WHEN retrieval 节点配置 fusion，THE SYSTEM SHALL 对证据去重并按 `alpha/beta/gamma/min_final_score/top_k` 计算融合分排序输出 `retrieved_docs` | `test_fusion_and_retrieval_node__AC_P3B_03` |
| AC-P3B-04 | WHEN 调用 builtin `store_memory` / `memory_search`，THE SYSTEM SHALL 按 namespace/key 写入与检索 LangGraph Store，返回 items（含 score），缺 key/namespace 返回 `TOOL_ARGUMENT_INVALID` | `test_memory_tools__AC_P3B_04` |
| AC-P3B-06 | WHEN 导入带 Markdown 标题的文档并检索，THE SYSTEM SHALL 标题感知切分（标题不单独成 chunk、短段落合并、chunk 带章节上下文）、embedding 请求区分 `input_type=passage/query`，并按 `hybrid = 0.7*vector + 0.3*keyword` 排序（关键词命中优先） | `server/tests/test_knowledge_chunking.py`、`server/tests/test_assets_knowledge.py::test_knowledge_hybrid_search_ranks_keyword_match_first__AC_P3B_06`、`server/tests/test_embedding_provider.py`、`runtime/tests/test_phase3b_retrieval_memory.py` |

## 切分与混合检索实现（AC-P3B-06）

- **Markdown 标题感知切分**：按 `#` 标题维护章节路径，标题只进入 `metadata.section/heading_path`，不单独成 chunk；同章节短段落合并至约 400 字符，长段落按句子边界切分并保留 60 字符 overlap；chunk 的 embedding 文本带 `文档标题 > 章节路径` 上下文。
- **Embedding 非对称输入**：`OpenAICompatibleEmbeddingProvider` 导入文档使用 `input_type="passage"`，查询使用 `input_type="query"`（`nvidia/nemotron-3.5-embed-1b` 必需）；哈希降级 provider 兼容该参数。
- **混合排序**：server `KnowledgeService.search` 与 runtime `PgVectorRetriever` 扩大召回候选后计算 `keyword_score`（中文/英文 token 覆盖率 + 精确短语命中），最终 `score = 0.7 * vector_score + 0.3 * keyword_score`；runtime `fuse_evidence` 的 `beta` 项使用关键词匹配分，不再使用与真实 embedding 维度不一致的哈希 cosine。
- **结果可观测**：检索结果返回 `vector_score/keyword_score/hybrid_score/section`，前端检索抽屉展示 `hybrid` 及 vector/keyword 分解。
