# 13 · 记忆（Memory）

> 译自官方文档 [Memory](https://docs.langchain.com/oss/python/langgraph/add-memory)（2026-12-30 抓取，摘要）。

AI 应用需要跨多次交互共享上下文。LangGraph 中可加两类记忆：

- **短期记忆**：作为 Agent state 的一部分，支持多轮对话（thread 级持久化）。
- **长期记忆**：跨 session 保存用户或应用级数据（Store）。

## 1. 短期记忆（thread 级持久化）

- 在 state 中用 `messages` 字段 + `add_messages` reducer 保存多轮对话；
- 编译图时传 `checkpointer`，运行时在 config 传 `thread_id`；
- 同一 `thread_id` 的后续调用自动带上之前历史。

```python
from langgraph.graph import StateGraph, MessagesState
from langgraph.checkpoint.memory import InMemorySaver

graph = builder.compile(checkpointer=InMemorySaver())
config = {"configurable": {"thread_id": "1"}}
graph.invoke({"messages": [{"role": "user", "content": "你好"}]}, config)
```

### 生产使用

生产用数据库支持的 checkpointer：

| checkpointer | 包 | 说明 |
|---|---|---|
| `PostgresSaver` / `AsyncPostgresSaver` | `langgraph-checkpoint-postgres` | 推荐生产；首次使用调用 `checkpointer.setup()` |
| `MongoDBSaver` | `langgraph-checkpoint-mongodb` | 复用 MongoDB；按需 `setup()` |
| `RedisSaver` | `langgraph-checkpoint-redis` | 首次 `setup()` |
| `SqliteSaver` | `langgraph-checkpoint-sqlite` | 本地开发 |
| Oracle 等 | 集成 | 见官方集成列表 |

> 使用 Agent Server 时持久化自动处理；自建 runtime 时自己注入 checkpointer（本项目用 Postgres）。

### 在子图中使用

若图包含子图，**只在父图编译时传 checkpointer**，LangGraph 会自动传播给子图。子图可有独立的 checkpoint 行为（`checkpointer=True` 等，见 [06 子图](./06-子图Subgraphs.md)）。

### 上下文压缩（生产建议）

- 历史过长时使用 LangChain 的 `summarization` / `context editing` middleware（`create_agent`）或在图中加摘要节点；
- 裁剪/清理旧工具结果与旧消息（上下文工程）；
- 短长期记忆配合：thread 保留最近上下文，长期事实放 Store。

## 2. 长期记忆（跨 session）

- 用 **Store**（命名空间 KV + 语义搜索）保存用户画像、偏好、事实；
- 在节点内通过 `runtime.store`（或 `@entrypoint` 的 `store` 注入参数）读写；
- 命名空间设计示例：`("agent", agent_id)`、`("user", tenant_id, user_id)`、`("thread", thread_id)`；
- 语义搜索用于按相似度召回（见 [08 长期记忆 Store](./08-长期记忆Store.md)）。

> 本项目的记忆设计（checkpointer/store 命名空间、TTL、长期记忆读写节点、Memory 浏览器）见 `plan/03-架构与核心设计.md` §10。

## 参考

- [Memory](https://docs.langchain.com/oss/python/langgraph/add-memory)
- [Store](./08-长期记忆Store.md) · [Checkpointer](./07-持久化与Checkpointer.md)
