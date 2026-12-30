# 02 · 定义与更新状态（State / Reducer / 私有状态）

> 译自官方文档 [Define and update state](https://docs.langchain.com/oss/python/langgraph/graph-api-state)（2026-12-30 抓取）。

State 是节点读写的共享 schema；reducer 控制每次更新如何合并到当前值。

## 1. 定义 State

State 可以是 `TypedDict`、Pydantic 模型或 dataclass（多数图推荐 `TypedDict`；需要运行时校验时用 Pydantic）。默认输入/输出 schema 与 state 相同。

```python
from typing_extensions import TypedDict

class State(TypedDict):
    messages: list          # 无 reducer：节点更新时必须返回完整列表
    extra_field: int
```

**字段生命周期（channel 类型）**：

| 注解 | 行为 |
|---|---|
| 默认 | 随 checkpointer 在同 thread 的多次运行间持久 |
| `Annotated[str, UntrackedValue]` | 本次 run 的步骤间保留，但**不 checkpoint**；从 checkpoint 恢复时需重建 |
| `Annotated[str, EphemeralValue]` | 只保留到下一步；下一步未写入则清空（有无 checkpointer 均如此） |

## 2. 更新 State

节点函数第一个参数始终是 state；**返回更新而非原地修改**。

```python
def update_state(state: State):
    return {"messages": state["messages"] + [("human", "hello")], "extra_field": 1}
```

- `invoke` 只需传一个 key 的初始值；返回值包含完整 state。

## 3. 用 Reducer 处理更新

每个 key 可有自己的 reducer；不指定则覆盖。

```python
from typing import Annotated
import operator

class State(TypedDict):
    bar: Annotated[list[str], operator.add]

# 初始 {"bar": ["hi"]}，节点返回 {"bar": ["bye"]} → {"bar": ["hi", "bye"]}
```

### MessagesState 与 `add_messages`

消息列表需要的不只是拼接：按 ID 更新已有消息、接受简写格式（`{"role": "user", "content": "..."}`）。`add_messages` 处理这些：

```python
from langchain.messages import AnyMessage
from langgraph.graph.message import add_messages
from typing import Annotated
from typing_extensions import TypedDict

class State(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]

# 或直接继承内置 MessagesState
from langgraph.graph import MessagesState
```

节点只需返回新增消息：`return {"messages": [new_message]}`。

### 重置 reducer 字段

合并 reducer 下，返回空值（如 `[]`）**不会清空**——空更新被合并进去，旧值仍在。要清空：

```python
from langgraph.types import Overwrite

return {"errors": Overwrite([])}     # 绕过 reducer 直接覆盖
```

## 4. `Overwrite`（绕过 reducer）

节点返回 `Overwrite(value)` 时，reducer 被跳过、通道直接设为该值；也可用 JSON 形式 `{"__overwrite__": value}` 的特殊 key。

> 并行节点同一 super-step 对同一 key 只能有一个 `Overwrite`，否则 `InvalidUpdateError`；`Overwrite` 会丢弃同一步其它节点对该 key 的普通更新。

## 5. 定义输入/输出 Schema

默认单一 schema；也可分开定义：

- **input schema**：校验 `invoke` 的输入；
- **output schema**：`invoke` 只返回 output schema 的字段；
- **内部整体 schema**：节点间通信仍用完整内部 state。

```python
class InputState(TypedDict):
    question: str

class OutputState(TypedDict):
    answer: str

class OverallState(InputState, OutputState):
    internal_steps: list[str]

builder = StateGraph(OverallState, input_schema=InputState, output_schema=OutputState)
```

## 6. 节点间私有状态

节点需要中间数据但不想出现在图的主输入/输出 schema 中时，可用私有 schema（只给需要它的节点读写）。公共 state + 私有 state 可组合；节点可以读写整体 state 中的任何通道，包括其声明输入之外的通道。

## 7. 私有通道与流式

input/output/private schema 只约束节点读取与 `invoke` 返回，**默认不会对 streaming 隐藏通道**：`stream_mode="values"` 会发出**所有** state 通道（含私有通道），使用的是完整 state 而非 output schema。若要限制流式输出的通道，需显式过滤/配置。

## 8. 用 Pydantic 模型作为 State

需要运行时校验时用 `BaseModel` 定义 state（官方提供完整示例）。

## 参考

- [Define and update state](https://docs.langchain.com/oss/python/langgraph/graph-api-state)
- [Graph API overview](https://docs.langchain.com/oss/python/langgraph/graph-api)
