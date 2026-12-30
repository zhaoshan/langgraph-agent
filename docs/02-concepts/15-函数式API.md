# 15 · 函数式 API（Functional API）

> 译自官方文档 [Functional API overview](https://docs.langchain.com/oss/python/langgraph/functional-api)（2026-12-30 抓取）。

Functional API 用普通函数 + `@entrypoint`/`@task` 装饰器获得 LangGraph 运行时能力（持久化、记忆、HITL、流式）。**适合已有代码或其他框架（Claude Agent SDK、Strands、CrewAI、AutoGen 等）包装部署**；**新建 Agent 优先用 Graph API**。

## 1. 两个构建块

- **`@entrypoint`**：标记工作流入口；管理执行、中断与 checkpoint。
- **`@task`**：标记一个离散工作单元（如 API 调用）；返回类 future 对象，可 `await` 或 `.result()` 获取结果。

```python
from langgraph.func import entrypoint, task
from langgraph.checkpoint.memory import InMemorySaver

@task
def fetch_data(url: str) -> dict:
    return {"url": url, "data": "..."}

@entrypoint(checkpointer=InMemorySaver())
def workflow(topic: str) -> str:
    data = fetch_data(topic).result()
    return f"Result: {data['data']}"
```

## 2. 与 Graph API 的差异

| 维度 | Functional API | Graph API |
|---|---|---|
| 控制流 | 普通语言控制流（if/else、循环、函数调用） | 图（节点/边/条件边/Command/Send） |
| 状态 | 值作用域在 entrypoint/task 内，无共享 state schema | 共享 state schema + reducer |
| 持久化粒度 | task 结果保存在 entrypoint checkpoint（不是每 super-step） | 每 super-step checkpoint |
| 图可视化 | 无静态图 | 有（mermaid/PNG） |

## 3. Entrypoint 细节

- 函数必须接收**单个位置参数**作为工作流输入；多个值用 dict 等包装。
- 装饰后得到 workflow 对象（`Pregel` 实例），可 `invoke`/`ainvoke`/`stream`/`astream`。
- 配置 checkpointer 时，entrypoint 的**输入/输出必须 JSON 可序列化**。
- 运行：`invoke(input, config)`；Config 里 `thread_id` 是 thread 的持久标识（对话/工作流 run 的身份）。

### 运行与恢复

- `invoke`/`ainvoke` 获取最终结果；流式见 Streaming。
- 中断：在 `interrupt()` 处暂停，传 `Command(resume=value)` 恢复。
- 出错后：用**同一个 `thread_id`** 传 `None` 恢复。

### 短期记忆（`previous`）

带 checkpointer 的 entrypoint 在同一 thread 的连续调用中保存状态：函数可声明仅关键字参数 `previous`，LangGraph 注入上一次调用保存在该 thread 的返回值（首次为 `None`）；用 `entrypoint.final` 保存不同的「下一次值」。

### 可注入参数

| 参数 | 说明 |
|---|---|
| `previous` | 同 thread 上次调用的返回值（需 checkpointer） |
| `config` | `RunnableConfig`（运行时配置） |
| `store` | `BaseStore` 长期记忆（同 `runtime.store`） |
| `writer` | `StreamWriter` 自定义流式（同 `runtime.stream_writer`） |
| `runtime` | 当前 run 的 `Runtime`（context/store/writer） |

> 需用正确的名字和类型注解声明可注入参数。

## 4. Task 细节

- **并发执行**：调用 task 立即启动；entrypoint 等到等待结果时才阻塞，因此独立 task 可重叠执行（类似并发 future）。
- **Checkpointing**：task 结果被保存，恢复时可还原（避免重复执行）。
- task 的**输出必须 JSON 可序列化**（支持 checkpoint）。
- task 内可调用其它 task；`@task` 也可用于类方法等（见官方文档）。

## 参考

- [Functional API overview](https://docs.langchain.com/oss/python/langgraph/functional-api)
- [Interrupts](./10-中断与人工介入Interrupts.md)
