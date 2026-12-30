# 06 · 子图（Subgraphs）

> 译自官方文档 [Subgraphs](https://docs.langchain.com/oss/python/langgraph/use-subgraphs)（2026-12-30 抓取）。

子图 = 作为另一个图的节点使用的图。用途：构建多 Agent 系统；在多个图里复用一组节点；分团队独立开发（只要遵守子图的输入/输出 schema 接口）。

## 1. 两种通信模式

| 模式 | 何时用 | State schema |
|---|---|---|
| **在节点内调用子图** | 父子图 **state schema 不同**（无共享 key），或需要在两者之间转换 state | 写一个包装节点：把父 state 转成子图输入，调用子图，再把输出转回父 state |
| **把子图直接作为节点** | 父子图 **共享 state key**（读写同一组通道） | 编译好的子图直接传给 `add_node`，不需要包装函数 |

### 在节点内调用

```python
def call_subgraph(state: ParentState):
    sub_result = subgraph.invoke({"sub_key": state["parent_key"]})
    return {"parent_result": sub_result["sub_result"]}

builder.add_node("call_subgraph", call_subgraph)
```

多 Agent 系统里常用这种方式让每个 Agent 拥有独立的私有消息历史。

### 作为节点直接添加

```python
builder.add_node("subgraph_node", compiled_subgraph)
```

## 2. 子图持久化

- 父图编译时传 `checkpointer` 即可，LangGraph 会把 checkpointer 自动传播给子图。
- 子图可有自己的持久化级别：
  - **Stateful**：`compile(checkpointer=True)` 为子图启用独立持久化（可跨父图调用保留状态、独立中断恢复）。
  - **Stateless**：不设 checkpointer 时继承父图行为。
- 并行调用 per-thread 子图时，用 `ToolCallLimitMiddleware` 等限制并行，避免 checkpoint 冲突。

## 3. 查看子图状态

通过父图的 `get_state(config, subgraphs=True)` 可读取子图状态（返回状态快照中包含子图 state）。

## 4. 流式输出子图

`graph.stream(..., subgraphs=True)` 会把子图事件也流式输出（带 namespace）。`stream_mode="values"/"updates"/"messages"/"custom"` 在 `version="v2"` 下统一为 `StreamPart`（含 `ns` 命名空间）。

## 5. 时间旅行与子图

时间旅行（replay/fork）与子图的关系取决于子图是否有独立 checkpointer：见 [11-时间旅行](./11-时间旅行TimeTravel.md) 与官方文档。

## 参考

- [Subgraphs](https://docs.langchain.com/oss/python/langgraph/use-subgraphs)
- [Persistence](https://docs.langchain.com/oss/python/langgraph/persistence)
