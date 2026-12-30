# 04 · Send 与 Command

> 译自官方文档 [Use Send and Command](https://docs.langchain.com/oss/python/langgraph/graph-api-send-command)（2026-12-30 抓取）。

- **`Send`**：当条目数量只有运行时才知道时，对每个条目带独立输入调用同一节点（map-reduce 扇出）。
- **`Command`**：一次返回里**同时更新 state 并选择下一个节点**；也用于从 `interrupt()` 恢复、从工具返回值写 state 或跨父图导航。

普通序列/分支/循环优先用普通边与条件边。

## 1. 用 Send 做 map-reduce

从条件边返回一个或多个 `Send` 对象；每个 `Send` 指定目标节点与该次调用的输入；LangGraph 并行执行。多个 worker 写同一个 state key 时，该 key 要用 reducer 合并。

```python
from langgraph.types import Send

class State(TypedDict):
    subjects: list[str]
    jokes: Annotated[list[str], operator.add]   # reducer 汇总

def continue_to_jokes(state: State):
    return [Send("generate_joke", {"subject": s}) for s in state["subjects"]]

builder.add_conditional_edges("generate_topics", continue_to_jokes, ["generate_joke"])
```

> 注意：`Send` 传给 worker 的是 `{"subject": ...}`，worker **收不到完整图 state**；worker 的 schema 需要包含 `subject`（即使整体 state 没有该键）。

## 2. 用 Command 同时更新状态与路由

```python
from typing import Literal
from langgraph.types import Command

def node_a(state: State) -> Command[Literal["node_b", "node_c"]]:
    if state["flag"]:
        return Command(update={"foo": "bar"}, goto="node_b")
    return Command(update={"foo": "baz"}, goto="node_c")
```

- 返回类型标注为 `Command[Literal[...]]`（列出可能目标）——图渲染与路由识别需要它。
- `node_a` 自己决定去向，所以 A、B、C 之间**不需要条件边**；`add_edge("node_b", END)` 等收尾即可。

## 3. 跳转到父图中的节点（`Command.PARENT`）

在子图节点里用 `graph=Command.PARENT` 路由到父图节点：

```python
def sub_node(state):
    return Command(graph=Command.PARENT, update={"...": ...}, goto="parent_node")
```

注意 state 更新按父图/子图的 schema 应用（官方有完整示例）。

## 4. 在工具中使用 Command

工具返回 `Command(update=...)` 可在一次工具调用中写入图 state（例如查出客户信息）。要求：

- `Command.update` 里必须包含 `messages`（或承载消息历史的 state key），且列表中有 `ToolMessage`（LLM provider 要求 AI tool_calls 后必须有工具结果）。
- 返回 `Command` 的工具优先配合预构建 `ToolNode`（会把 `Command` 传播到图 state）；自定义工具调用节点需自行传播。


## 5. 从 interrupt 恢复

只有从 `interrupt()` 恢复时，才把 `Command` 作为 `invoke`/`stream` 的**输入**：

```python
graph.invoke(Command(resume=value), config=config)
# 也可带 update：Command(resume=value, update={...})
```

**不要**在普通多轮里把 `Command(update=...)` 作为输入传下去；普通多轮传普通输入 dict 即可。

## 参考

- [Use Send and Command](https://docs.langchain.com/oss/python/langgraph/graph-api-send-command)
- [10-中断与人工介入](./10-中断与人工介入Interrupts.md)
