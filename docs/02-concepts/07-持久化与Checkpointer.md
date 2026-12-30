# 07 · 持久化与 Checkpointer

> 译自官方文档 [Persistence](https://docs.langchain.com/oss/python/langgraph/persistence) 与 [Checkpointers](https://docs.langchain.com/oss/python/langgraph/checkpointers)（2026-12-30 抓取）。

## 1. 两套持久化系统

| | **Checkpointer** | **Store** |
|---|---|---|
| 持久化内容 | 图状态快照 | 应用定义的 KV 数据 |
| 作用域 | 单个 thread | 跨 thread |
| 记忆类型 | 短期、thread 级 | 长期、跨 thread |
| 典型用途 | 对话延续、HITL、时间旅行、容错 | 用户偏好、事实、共享知识 |
| 访问方式 | 在 graph config 传 `thread_id` | 在节点或应用代码读写 |

多数应用两者并用：checkpointer 跟踪当前 thread，store 跟踪跨 thread 的持久信息。

```python
graph = builder.compile(checkpointer=checkpointer, store=store)
```

> 使用 LangSmith Agent Server 时持久化自动处理；本项目自建 runtime 时在 `compile()` 注入 Postgres checkpointer/store。

## 2. 为什么用 checkpointer

- **人工介入（HITL）**：让人查看任意时刻状态、中断与审批，并在修改状态后恢复执行（依赖 checkpointer）。
- **记忆**：同一 thread 的后续消息保留之前交互的记忆。
- **时间旅行**：回放/调试之前的执行；在任意 checkpoint 分叉探索替代路径。
- **容错**：某 super-step 的节点失败后，从最后成功的 step 恢复。
- **Pending writes**：一个 super-step 中部分节点成功、某节点失败时，LangGraph 保存其它成功节点的 pending writes；从该 super-step 恢复时不会重跑已成功的节点。

## 3. Threads 与 Checkpoints

- **Thread**：`thread_id` 是 checkpoint 的主键；每次运行必须传 `config={"configurable": {"thread_id": "..."}}`，否则无法保存/恢复。
- `thread_id` 长度建议 < 255（PostgresSaver 列长度限制），可用 UUID/哈希。
- **Checkpoint**：每个 super-step 的状态快照；包含 state 值、下一个要执行的节点、任务与错误等。

### 读取与更新状态

```python
config = {"configurable": {"thread_id": "1"}}

# 最新状态快照
snapshot = graph.get_state(config)
# 指定 checkpoint
snapshot = graph.get_state(config, checkpoint_id=...)

# 历史（按时间倒序）
for snap in graph.get_state_history(config):
    print(snap.config, snap.values, snap.next, snap.metadata)
```

`get_state_history` 可按 `checkpoint_id`、步数（`metadata["step"]`）、节点名等过滤定位。

### Replay（重放）

用历史中某 checkpoint 的 config 再次调用图，从该点重放（之后的节点会重新执行）。

### Update state（分叉/编辑）

```python
graph.update_state(config, {"foo": "bar"}, as_node="node_a")  # 从该点之后继续
```

- `update_state` **不会回滚** thread：它创建一个从指定点分叉的新 checkpoint，原历史保留。
- 默认 `as_node` 从历史推断；并行分支/无历史/跳过节点时需显式指定。
- 之后用 `invoke(None, config)` 或 `invoke(...)` 从分叉点继续。

### Durability modes（持久化模式）

| 模式 | 行为 |
|---|---|
| `async`（默认） | 每个 step 后异步写 checkpoint（可能尚未落盘就继续下一步） |
| `sync` | 每个 step 同步写 |
| `exit` | 只在图执行结束/退出时写（性能最好，崩溃可能丢中间状态） |

新 thread 的第一个 durable checkpoint 等细节见官方文档。可通过 `graph.stream(..., durability="sync")` 或 config 设置。

### 优化 checkpoint 存储

- 长对话 checkpoint 会积累，需定期清理/设置保留策略（TTL、定时任务删除旧 checkpoint）。
- `InMemorySaver`/`MemorySaver` 只在内存中，**进程重启即丢**（开发/测试用）。
- 生产选持久化实现：`PostgresSaver`（同步/异步）、`SqliteSaver`（本地开发）、MongoDB/Redis/Oracle 等集成。

## 4. Checkpointer 接口与自定义

- `BaseCheckpointSaver` 定义 `get_tuple`、`list`、`put`、`put_writes`、`delete_thread` 等；可自定义实现（需考虑 row key/index 设计、序列化、delta channel 支持）。
- 序列化器由 checkpointer 管理（`JsonPlusSerializer` 等）；自定义对象需可序列化。
- 用官方 conformance suite 测试自定义 checkpointer。

## 5. 常见问题

| 现象 | 原因/修复 |
|---|---|
| PostgresSaver `thread_id` too long | 保持 `thread_id` < 255 字符或使用 UUID |
| `MemorySaver` 重启后丢状态 | 生产用持久化 checkpointer（Postgres 等） |
| checkpoint 无限增长 | 定期清理/保留策略/TTL |
| 父子图状态访问滞后 | 子图有自己的 checkpoint namespace；跨图边界数据用 Store 或共享 state 配置 |

## 参考

- [Persistence](https://docs.langchain.com/oss/python/langgraph/persistence)
- [Checkpointers](https://docs.langchain.com/oss/python/langgraph/checkpointers)
- [Use time-travel](./11-时间旅行TimeTravel.md)
