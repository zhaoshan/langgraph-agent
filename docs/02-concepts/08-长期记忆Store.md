# 08 · 长期记忆 Store

> 译自官方文档 [Stores](https://docs.langchain.com/oss/python/langgraph/stores)（2026-12-30 抓取）。

Store 让 Agent 跨 **thread** 持久化信息（用户偏好、累积知识、跨会话事实）。与按 thread 保存完整图状态的 checkpointer 不同，store 保存任意 KV 数据，可从任意 thread 访问。

> 开发测试可用 `InMemoryStore`；生产用持久化 store（`PostgresStore`、`MongoDBStore`、`RedisStore` 等），它们都继承 `BaseStore`（节点函数签名用 `BaseStore` 做类型注解）。

## 1. 基本用法

```python
from langgraph.store.memory import InMemoryStore

store = InMemoryStore()

# 命名空间是 tuple，可任意长度/含义
namespace = ("alice", "memories")

store.put(namespace, "memory_id", {"data": "i love pizza"})
store.put(("bob", "memories"), "memory_id", {"data": "i love italian food"})

item = store.get(namespace, "memory_id")
print(item.value)          # {'data': 'i love pizza'}
print(item.key)            # memory_id
print(item.namespace)      # ('alice', 'memories')
print(item.created_at, item.updated_at)

items = store.search(namespace, limit=10)
```

`Item` 字段：`value`（字典）、`key`（命名空间内唯一）、`namespace`（字符串元组，JSON 中可能序列化为 list）、`created_at`、`updated_at`。

## 2. 列出命名空间中的条目

`store.search` / `store.asearch` **不带 query 和 filter** 时返回 `namespace_prefix` 下的条目（最多 `limit` 条）：

- **前缀匹配**：`("alice",)` 也会返回 `("alice", "memories")`、`("alice", "preferences")` 等；要限定一级请传完整 namespace 或客户端按 `item.namespace` 过滤。
- 超过 `limit` 会**静默截断**（没有溢出信号）；设置足够的 limit 或分页。
- `list_namespaces(prefix, max_depth=...)` 可列出命名空间。

## 3. 语义搜索

```python
from langchain.embeddings import init_embeddings

store = InMemoryStore(index={
    "embed": init_embeddings("openai:text-embedding-3-small"),
    "dims": 1536,
    "fields": ["text"],   # 指定要嵌入的字段
})

store.put(namespace, "id", {"text": "I love pizza"})
results = store.search(namespace, query="Food preferences", limit=5)
```

- 可把多个字段合并为检索文本；不需要嵌入的条目仍可存取，但不能被语义检索。
- 支持 filter（如 `filter={"category": "..."}`）。

## 4. 在 LangGraph 中使用

```python
from langgraph.graph import StateGraph

def node(state, runtime):
    item = runtime.store.get(("user", runtime.context["user_id"], "memories"), "pref")
    runtime.store.put(("user", runtime.context["user_id"], "memories"), "pref", {"text": "..."})
    return {}

builder = StateGraph(State)
builder.add_node("node", node)
graph = builder.compile(checkpointer=checkpointer, store=store)
```

- 编译时传 `store=...`；节点通过 `runtime.store` 访问（或在应用代码里直接用 store 实例）。
- `thread_id` 用于会话，store 用于跨 thread 记忆。

## 5. 自定义 Store

`BaseStore` 接口：`batch`（`get`/`put`/`delete`/`search`/`list_namespaces`）、namespace 设计、序列化、语义搜索支持。可用官方测试套件验证实现。

## 参考

- [Stores](https://docs.langchain.com/oss/python/langgraph/stores)
- [Long-term memory（LangChain 概念）](https://docs.langchain.com/oss/python/langchain/long-term-memory)
