-- pgvector 扩展（检索/Store 语义搜索使用）
CREATE EXTENSION IF NOT EXISTS vector;
-- LangGraph checkpointer/store 使用独立 schema，便于清理与权限隔离（由应用 setup 建表）
CREATE SCHEMA IF NOT EXISTS lg_checkpoints;
CREATE SCHEMA IF NOT EXISTS lg_store;
