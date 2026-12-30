# 09 · 流式（Streaming）

> 译自官方文档 [Streaming](https://docs.langchain.com/oss/python/langgraph/streaming)（2026-12-30 抓取）。

LangGraph 的流式系统用于实时输出更新（LLM token、状态更新、事件等），提升响应体验。

## 1. 基本用法

`graph.stream(...)` / `graph.astream(...)` 返回迭代器；`stream_mode` 可传一个或多个模式。

```python
for chunk in graph.stream(inputs, stream_mode="updates"):
    print(chunk)

async for chunk in graph.astream(inputs, stream_mode=["updates", "messages"], version="v2"):
    print(chunk["type"], chunk["data"])
```

### 统一输出格式（v2）

`version="v2"`（LangGraph ≥ 1.1）下每个 chunk 都是统一形状的 `StreamPart` dict：

```python
{"type": "updates", "ns": (), "data": {...}}
```

类型包括 `ValuesStreamPart`、`UpdatesStreamPart`、`MessagesStreamPart`、`CustomStreamPart`、`CheckpointStreamPart`、`TasksStreamPart`、`DebugStreamPart`（从 `langgraph.types` 导入）。v1 的输出格式随选项变化（单模式返回裸数据、多模式返回 `(mode, data)`、子图返回 `(namespace, data)`）；**推荐用 v2**。

## 2. Stream modes

| 模式 | 类型 | 说明 |
|---|---|---|
| `values` | ValuesStreamPart | 每步后的**完整 state** |
| `updates` | UpdatesStreamPart | 每步后的**状态增量**（同一步多个更新分别流式） |
| `messages` | MessagesStreamPart | LLM 调用产生的 `(token, metadata)` 二元组 |
| `custom` | CustomStreamPart | 节点内 `get_stream_writer()` 发出的自定义数据 |
| `checkpoints` | CheckpointStreamPart | checkpoint 事件（与 `get_state()` 同格式，需 checkpointer） |
| `tasks` | TasksStreamPart | 任务开始/结束（含结果与错误，需 checkpointer） |
| `debug` | DebugStreamPart | 最全信息（checkpoints + tasks + 额外元数据） |

### values / updates（图状态）

- `updates`：只流式每个节点返回的状态更新；
- `values`：每步后的完整 state 值。
- 私有通道也会出现在 `values` 中（见 [02-状态与Reducer](./02-状态与Reducer.md) §7）。

### messages（LLM token）

流式 LLM token 及其元数据（节点、tags、metadata），可配合 `subgraphs=True`、`tags` 过滤模型调用：

```python
for chunk in graph.stream(inputs, stream_mode="messages"):
    message_chunk, metadata = chunk
    if message_chunk.content:
        print(message_chunk.content, end="")
```

### custom（自定义数据）

```python
from langgraph.config import get_stream_writer

def node(state):
    writer = get_stream_writer()
    writer({"progress": 0.5})   # 以 stream_mode="custom" 收到
    return {}
```

### 子图输出（subgraphs）

`stream(..., subgraphs=True)` 会把子图事件也流出来（带 namespace / `ns`）。

### checkpoints / tasks / debug

- `checkpoints`：每个 checkpoint 事件（需 checkpointer）；
- `tasks`：任务开始/结束事件与结果/错误（需 checkpointer）；
- `debug`：最详细。

### 多模式同时

```python
for chunk in graph.stream(inputs, stream_mode=["updates", "messages", "custom"], version="v2"):
    ...
```

## 3. 高级

- **配合任意 LLM**：自定义节点的 LLM 流式需通过 `stream_mode="custom"` 自己写 writer。
- **禁用特定 chat model 的流式**：`stream_mode="messages"` 时个别模型可配置关闭 token 流。
- **迁移到 v2**：v1 → v2 的形状变化（`chunk["data"]` 等），可参考官方迁移说明。
- 前端：`useStream`、custom stream channels、join/rejoin、生成式 UI 等（详见 02 能力全景 §2/§4）。

## 参考

- [Streaming](https://docs.langchain.com/oss/python/langgraph/streaming)
- [StreamMode reference](https://reference.langchain.com/python/langgraph-sdk/schema/StreamMode)
