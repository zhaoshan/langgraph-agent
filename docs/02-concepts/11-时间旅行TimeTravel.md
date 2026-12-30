# 11 · 时间旅行（Time Travel）

> 译自官方文档 [Use time-travel](https://docs.langchain.com/oss/python/langgraph/use-time-travel)（2026-12-30 抓取）。

LangGraph 通过 checkpoints 支持时间旅行：

- **Replay（重放）**：从之前的 checkpoint 重新执行。
- **Fork（分叉）**：从之前的 checkpoint 修改状态后分叉，探索替代路径。

两者都从历史 checkpoint 恢复：checkpoint 之前的节点**不会**重跑（结果已保存）；checkpoint 之后的节点会重跑（含 LLM 调用、API 请求与 interrupt，结果可能不同）。

## 1. Replay

用 `get_state_history` 找到目标 checkpoint 的 config，再用该 config 调用 `invoke`：

```python
config = {"configurable": {"thread_id": "1"}}
history = list(graph.get_state_history(config))   # 时间倒序

# 找到某个节点执行之前的 checkpoint
before = next(s for s in history if s.values.get("step") == "target_step")

graph.invoke(None, before.config)   # 从该 checkpoint 重放
```

`invoke` 传 `None` 表示从该 checkpoint 继续（无需重复输入）。

## 2. Fork

用 `update_state` 在历史 checkpoint 上创建分叉（修改状态），再用 `invoke(None, ...)` 继续：

```python
# 从某个 checkpoint 分叉，修改 state 后继续
fork_config = graph.update_state(
    before.config,
    {"topic": "new topic"},
    as_node="generate_topic",     # 可选；默认按历史推断
)
graph.invoke(None, fork_config)
```

- `update_state` **不会回滚** thread；它创建从指定点分叉的新 checkpoint，原执行历史保留。
- `update_state` 按 `as_node` 指定节点的 writers（含 reducer）应用值；checkpoint 记录该节点产生了更新，执行从该节点的后继继续。
- 默认从 checkpoint 版本历史推断 `as_node`；以下情况显式指定：
  - **并行分支**：同一步多个节点更新，无法确定谁最后（`InvalidUpdateError`）；
  - **无执行历史**：在新 thread 上设置初始状态（测试常用）；
  - **跳过节点**：把 `as_node` 设为更靠后的节点，让图以为该节点已运行。

## 3. 与 Interrupts

使用 `interrupt` 的图在时间旅行时**总会重新触发中断**：含 interrupt 的节点会重跑，`interrupt()` 再次暂停等待新的 `Command(resume=...)`。

- 多中断（如多步表单）可以在两个中断之间 fork，只修改后面的答案，无需重答前面的问题（需按 interrupt id / checkpoint 精确选择）。

## 4. 与子图

子图的时间旅行取决于子图是否有独立 checkpointer/持久化级别（见 [06 子图](./06-子图Subgraphs.md) 与官方文档）。

## 参考

- [Use time-travel](https://docs.langchain.com/oss/python/langgraph/use-time-travel)
- [Checkpointers](./07-持久化与Checkpointer.md)
