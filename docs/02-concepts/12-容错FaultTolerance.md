# 12 · 容错（Fault Tolerance）

> 译自官方文档 [Fault tolerance](https://docs.langchain.com/oss/python/langgraph/fault-tolerance)（2026-12-30 抓取）。

当节点失败（慢速外部 API、瞬时网络错误、未处理异常），LangGraph 提供三种可组合机制：

- **Retries（重试）**：按异常类型与退避策略自动重跑失败尝试；
- **Timeouts（超时）**：限制单次尝试的运行时长；
- **Error handling（错误处理）**：重试耗尽后运行恢复函数。

也可用 **`set_node_defaults`** 一次为所有节点配置。三者按固定顺序组合：节点尝试抛出任何异常（包括超时抛的 `NodeTimeoutError`）→ retry policy 决定是否重试 → 重试耗尽后才运行 error handler。

> 节点级 timeout 与 error handler 需要 `langgraph>=1.2`。

## 1. Retries

```python
from langgraph.types import RetryPolicy

builder.add_node("call_model", call_model, retry_policy=RetryPolicy(max_attempts=3))
```

### 默认行为

`retry_on` 默认 `default_retry_on`：重试**任何**异常，除了它们的子类：
`ValueError`、`TypeError`、`ArithmeticError`、`ImportError`、`LookupError`、`NameError`、`SyntaxError`、`RuntimeError`、`ReferenceError`、`StopIteration`、`StopAsyncIteration`、`OSError`。
对 `requests`/`httpx` 等 HTTP 库只重试 5xx。`NodeTimeoutError` 默认可重试。

### 参数

| 参数 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `max_attempts` | int | 3 | 最大尝试次数（含首次） |
| `initial_interval` | float | 0.5 | 首次重试前等待秒数 |
| `backoff_factor` | float | 2.0 | 每次重试的间隔倍数 |
| `max_interval` | float | 128.0 | 最大重试间隔 |
| `jitter` | bool | True | 是否随机抖动 |
| `retry_on` | 异常类型/元组/可调用 | `default_retry_on` | 可重试异常或判定函数 |

### 自定义重试

`retry_on` 可传异常类型、类型序列或 `Callable[[Exception], bool]`；可用 `default_retry_on` 组合（如 `retry_on=lambda e: isinstance(e, MyError) or default_retry_on(e)`）。

### 查看重试状态

节点内可通过 `runtime.execution_info` 读取重试状态（第几次尝试等）。

## 2. 重试边界与幂等

- **给副作用加幂等键**：重试或跨进程恢复时，键必须能从**持久状态**重建（如由 thread_id + 节点 + 步骤派生），且外部服务必须支持该键（如 HTTP 头 `Idempotency-Key`）。若只靠进程内计数器，崩溃恢复后就失效——需要持久 checkpoint（`durability="sync"` 等）。
- **未确认视为未知**：若请求已提交但响应丢失，本地没有记录；同 key 重试可避免重复（服务端去重时），但结果仍未知——**不要当作副作用没发生**，继续/补偿前先向服务方查询操作状态。
- **无法幂等化的副作用**：移出可重试节点（放到 error handler 在重试耗尽后执行，或独立 worker 按 task id 去重）。

## 3. 超时（langgraph>=1.2）

`add_node(..., timeout=...)` 限制单次节点尝试时长；可传秒数、`timedelta` 或 `TimeoutPolicy(run_timeout=..., idle_timeout=...)`。**只适用于 async 节点**；sync 节点带 timeout 编译期报错（阻塞 I/O 用 `asyncio.to_thread` 包）。

```python
from langgraph.types import TimeoutPolicy

builder.add_node("model", call_model, timeout=5.0)
builder.add_node("model2", call_model, timeout=TimeoutPolicy(run_timeout=120, idle_timeout=30))
```

### Run timeout

`run_timeout` 是单次尝试的硬墙钟上限，无论节点是否在活动都不会重置；超时抛 `NodeTimeoutError`，清掉失败尝试的写入，由 retry policy 决定是否重试。

### Idle timeout

`idle_timeout` 是「无进度」上限：节点在该时长内没有可观察进度才触发；有进度信号就重置时钟。`run_timeout` 与 `idle_timeout` 可同时设置，谁先到谁取消本次尝试。

**进度信号**（默认 `refresh_on="auto"`）：状态写入（`CONFIG_KEY_SEND`）、流式输出、子任务调度、`runtime.stream_writer` 调用、节点及其后代的任意 LangChain callback 事件（LLM token、工具调用、chain 起止等）。`refresh_on="heartbeat"` 可收窄为仅显式 `runtime.heartbeat()`。

## 4. Error handling（langgraph>=1.2）

```python
from langgraph.errors import NodeError
from langgraph.types import Command

def handler(state: State, error: NodeError) -> Command:
    return Command(update={"status": f"failed: {error.error}"}, goto="compensate")

builder.add_node("charge", charge, retry_policy=RetryPolicy(max_attempts=3), error_handler=handler)
```

- `error_handler` 在节点失败且重试耗尽后运行；接收 `state` 与 `NodeError`，可返回 `Command` 路由到恢复/补偿分支（或普通 state 更新）。
- 有 `interrupt()` 失败的节点、子图失败的行为与恢复策略（LLM 可恢复 vs 未预期错误）见官方文档。

## 5. 恢复策略（Recovery strategies）

- **LLM 可恢复错误**：把错误写入 state 并路由回模型，让模型带更多上下文调整（工具失败、解析错误）。
- **未预期错误**：让 run 失败；用 `error_handler` 做补偿，或用 checkpoint 恢复。
- **优雅关闭（Graceful shutdown）**：`control.request_drain(...)` 在 super-step 边界干净停止 run（如 SIGTERM hook）；drain 后可恢复；节内可读 drain 状态决定是否提前收尾。

```python
# signal handler / supervisor
control.request_drain("sigterm")
```

## 6. 图级默认值

`set_node_defaults(retry_policy=..., timeout=..., error_handler=...)`；优先级：节点级 > 图级默认；默认不继承到子图；`cache_policy`/`error_handler` 默认只对普通节点生效。

## 参考

- [Fault tolerance](https://docs.langchain.com/oss/python/langgraph/fault-tolerance)
- [Configure nodes](./05-节点配置-重试超时缓存.md)
