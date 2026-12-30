# 10 · 中断与人工介入（Interrupts）

> 译自官方文档 [Interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts)（2026-12-30 抓取）。

中断允许在图的任意点暂停执行、等待外部输入后再继续，实现 human-in-the-loop（审批、编辑、补充输入）。触发中断时 LangGraph 通过持久化层保存图状态，并一直等到被恢复。

## 1. 用 `interrupt()` 暂停

在节点内任意位置调用 `interrupt(value)`（`value` 为任意 JSON 可序列化值，展示给调用方）；恢复时用 `Command(resume=...)`，其值成为 `interrupt()` 的返回值。

前提：
1. **checkpointer**（生产用持久化实现）；
2. config 里有 **`thread_id`**（恢复时用同一个）；
3. 在需要暂停的地方调用 `interrupt()`。

```python
from langgraph.types import interrupt

def approval_node(state: State):
    approved = interrupt("Do you approve this action?")
    return {"approved": approved}
```

调用 `interrupt` 时发生：

1. 图在 `interrupt()` 处**暂停**；
2. checkpointer **保存状态**（可恢复，即使处于错误状态）；
3. 用 `version="v2"` 时，值通过 `result.interrupts`（或 `values` 流式 chunk 的 `interrupts` 字段）返回调用方；
4. 图**无限期等待**；
5. 恢复时 resume 值成为 `interrupt()` 的返回值。

> 与静态 breakpoint（在节点前后暂停）不同，interrupt 是**动态**的：可放在任意代码位置、按应用逻辑条件触发。

## 2. 恢复执行

```python
config = {"configurable": {"thread_id": "thread-1"}}

# 首次运行：命中 interrupt 并暂停
result = graph.invoke({"input": "data"}, config=config, version="v2")
print(result.interrupts)   # (Interrupt(value='Do you approve this action?'),)

# 用人的响应恢复
resumed = graph.invoke(Command(resume=True), config=config, version="v2")
```

要点：
- 恢复用**同一个 thread_id**。
- `Command(resume=...)` 的值成为 `interrupt()` 的返回值。
- **恢复时节点会从头重新执行**（`interrupt()` 之前的代码会重跑）→ 之前的副作用必须幂等。
- 未用 `version="v2"` 时，interrupt 在 `result["__interrupt__"]` 中。
- `Command(resume=...)` 是**唯一**应作为 `invoke()/stream()` 输入的 Command 形式；`Command(update=...)`/`goto`/`graph` 用于从节点返回。

## 3. 定义响应 Schema（`response_schema`，langgraph>=1.2.12）

```python
from pydantic import BaseModel

class Decision(BaseModel):
    approved: bool
    note: str | None = None

def node(state: State):
    answer = interrupt({"question": "approve?"}, response_schema=Decision)
    return {"answer": answer}
```

- 接受 Pydantic 模型 / `TypedDict` / dataclass；LangGraph 转 JSON Schema 放到 `Interrupt.response_schema`，供前端渲染类型化表单。
- resume 值按 schema 校验；非法输入抛 `pydantic.ValidationError`（可用同 thread_id 重试）。
- 传入 JSON Schema dict 时不校验，仅原样暴露。

## 4. 常见模式

- **审批（approve/reject）**：在关键操作（API 调用、DB 修改、资金交易）前暂停。
- **多中断**：并行节点同时 `interrupt()` 时，每个 `Interrupt` 带 `id`，恢复时按 `id` 配对（`{interrupt_id: value}`）。
- **审阅与编辑状态**：让人修改 LLM 输出或工具调用后再继续。
- **在工具中中断**：在工具执行前暂停，审阅/编辑工具调用。
- **校验人工输入**：继续前暂停校验。

### Stream + HITL 循环

```python
stream_input = initial_input
while True:
    interrupts = ()
    for chunk in graph.stream(stream_input, config=config,
                              stream_mode=["messages", "values"], subgraphs=True, version="v2"):
        if chunk["type"] == "messages":
            message, _ = chunk["data"]
            ...
        elif chunk["type"] == "values" and chunk["interrupts"]:
            interrupts = chunk["interrupts"]
    if not interrupts:
        break
    stream_input = Command(resume=get_user_input(interrupts[0].value))
```

## 5. 中断规则（重要）

1. **不要把 `interrupt()` 包在 try/except 里**（会被视为普通异常处理）。
2. **不要在节点内重排 `interrupt()` 调用顺序**（恢复靠匹配调用序）。
3. **不要在 `interrupt()` 里返回复杂值**（尽量简单 JSON）。
4. **`interrupt()` 之前的副作用必须幂等**（恢复时节点从头重跑）。
5. **审批逻辑在图的节点内**（而不是图外），才能正确暂停/恢复。

## 6. 与子图/调试

- **子图函数调用**方式的中断与恢复语义见官方「Using with subgraphs called as functions」。
- 调试可用 LangSmith Studio 查看中断状态与恢复（本项目自建 Playground + 本地 `langgraph dev`）。

## 参考

- [Interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts)
- [Command / Send](./04-Send与Command.md) · [Time travel](./11-时间旅行TimeTravel.md)
