# 01 · 图 API 总览（StateGraph / Super-step / 编译）

> 译自官方文档 [Graph API overview](https://docs.langchain.com/oss/python/langgraph/graph-api)（2026-12-30 抓取）。

Graph API 把 Agent 工作流定义为由 **state、nodes、edges** 构成的图。`Send` 与 `Command` 控制执行：`Send` 动态扇出调用节点；`Command` 在更新 state 的同时路由到下一节点（包括从中断恢复）。当你需要**显式共享状态**与**可视化控制流**时用 Graph API。

## 1. 图的三个组成部分

1. **State**：应用的共享快照（通常是 typed schema）。
2. **Nodes**：读取 state、做工作、返回更新的函数。
3. **Edges**：决定下一个节点的固定/条件跳转。

一句话：**节点做事，边决定下一步**。节点与边都是普通函数，可以调用 LLM 或执行其它代码。

### Super-step（超步）

LangGraph 采用类 Google Pregel 的消息传递模型，按离散 **super-step** 推进：

- 并行运行的节点共享一个 super-step；顺序运行的节点用不同 super-step。
- 节点在收到入边输入时变为活跃。
- 一个 super-step 结束后，没有待处理消息的节点变为不活跃。
- 当所有节点不活跃且没有在途消息时，运行结束。

### StateGraph

`StateGraph` 是主要图构建器，用你的 state schema 参数化。

### 编译图（Compile）

定义 state → 添加节点/边 → **编译**。编译会检查图结构（必须有 `START` 入口、每条边两端节点存在）；**不会**报「没有边可达的节点」的错（因为节点可能通过 `Send` 在运行时调用）。编译时还可挂运行时选项：checkpointer、breakpoints 等。调用/流式运行之前必须先编译。

```python
from langgraph.graph import StateGraph, START, END

builder = StateGraph(MyState)
builder.add_node("node_a", node_a)
builder.add_edge(START, "node_a")
builder.add_edge("node_a", END)
graph = builder.compile()
```

## 2. State（状态）

状态保存在 **channels（通道）** 中：state schema 的每个 key 对应一个通道，通道持有值并定义更新如何合并。多数通道是 last-write-wins；带 **reducer** 的通道会合并值（如追加到列表）。节点返回**部分更新**，LangGraph 按每个通道的 reducer 应用。

- 用 `TypedDict`、`dataclass`（带默认值）或 Pydantic `BaseModel`（需要校验时）定义；性能上优先 `TypedDict`/`dataclass`。
- 默认输入/输出 schema 与完整 state 相同；可用独立 schema 收窄输入/输出。
- **多 schema**：私有通道只给内部节点用、或显式 input/output schema 是内部 state 的子集。

### Reducer

reducer 是二元函数：`left` = 当前值，`right` = 节点返回的更新。

```python
from typing import Annotated
import operator

class State(TypedDict):
    foo: int
    bar: Annotated[list[str], operator.add]
```

- 省略 reducer：用 `right` 替换 `left`（节点返回部分更新即可）。
- `Overwrite`：绕过合并 reducer 直接覆盖（含清空）；JSON 形式用特殊 key `"__overwrite__"`。
- 并行节点在同一 super-step 中对同一 key 只能有一个 `Overwrite`，否则 `InvalidUpdateError`；`Overwrite` 会丢弃同一步其它节点对该 key 的普通更新。

### 消息（Messages）

把对话历史存为 state 的 `messages` 列表；用 `add_messages` 作为 reducer（按 ID 追加/更新消息，能处理 HITL 编辑），不要用 `operator.add`（只能追加、不能按 ID 更新，也不做反序列化）。

```python
from langgraph.graph import MessagesState

class State(MessagesState):   # 内置：messages: Annotated[list, add_messages]
    extra_field: str
```

消息 reducer 还会把常见线格式（如 `{"role": "user", "content": "..."}`）反序列化为 LangChain 消息对象；用点号访问属性（`state["messages"][-1].content`）。

## 3. Nodes（节点）

节点是同步或异步函数，实现图的一步。节点可接受：

1. `state`：图状态
2. `config`：`RunnableConfig`（含 `thread_id`、`tags` 等）
3. `runtime`：`Runtime` 对象（runtime context、`store`、`stream_writer`、`execution_info` 等）

```python
def my_node(state: State, config: RunnableConfig):   # 或 async def
    return {"foo": state["foo"] + 1}

builder.add_node("my_node", my_node)
```

- 节点名可作为 `add_node` 第一参数显式指定；不指定时用函数名。
- 内部会把函数包装为 `RunnableLambda`（获得批处理、异步与 tracing 能力）。
- 节点内**不要原地修改 state**，应返回更新。
- **重执行与幂等**：一个 super-step 可能因恢复/重试而重跑；副作用要幂等。选择好工作单元（可拆成 `@task`）。
- **`START` / `END`**：特殊节点，标记入口与出口。
- **节点缓存**：`cache_policy` 缓存节点结果。

## 4. Edges（边）

- **普通边**：`add_edge("a", "b")`。
- **条件边**：`add_conditional_edges("a", route_fn, path_map)`；`route_fn` 返回目标节点名/列表，或用显式 `path_map`。
- **入口/条件入口**：`add_edge(START, ...)` / `add_conditional_edges(START, ...)`。

```python
def route(state: State) -> Literal["b", "c"]:
    return "b" if state["flag"] else "c"

builder.add_conditional_edges("a", route, ["b", "c"])
```

## 5. `Send` 与 `Command`（概览）

- **`Send`**：从条件边返回 `[Send(node, payload), ...]`，对每个条目并行调用同一节点（map-reduce）。
- **`Command`**：节点返回 `Command(update={...}, goto="next")`；也能作为工具的返回值写 state；作为 `invoke/stream` 的输入时用于 `Command(resume=...)` 恢复中断（不要在普通多轮里传 `Command(update=...)` 作为输入）。

详见 [04-Send与Command](./04-Send与Command.md)。

## 6. 图迁移（Graph migrations）

图结构变更后，需要保证已有 thread 的 checkpoint 兼容；发布新版本时注意 node 改名/删除、state schema 变更等对 in-flight 运行的影响（见 [03-production/03-向后兼容与图迁移](../03-production/03-向后兼容与图迁移.md)）。

## 7. 运行时上下文与 Recursion limit

- **Runtime context**：通过 `context_schema` + `Runtime[Ctx]` 在调用时注入配置（模型、提示词、用户等），不写进 state。
- **Recursion limit**：限制最大 super-step 数，防死循环；可通过 runtime context 调整。

## 参考

- [Graph API overview](https://docs.langchain.com/oss/python/langgraph/graph-api) · [State](https://docs.langchain.com/oss/python/langgraph/graph-api-state) · [Control flow](https://docs.langchain.com/oss/python/langgraph/graph-api-control-flow) · [Send/Command](https://docs.langchain.com/oss/python/langgraph/graph-api-send-command) · [Nodes](https://docs.langchain.com/oss/python/langgraph/graph-api-nodes)
