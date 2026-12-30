# 01 · 执行模型：Pregel 运行时

> 译自官方文档 [LangGraph runtime](https://docs.langchain.com/oss/python/langgraph/pregel)（2026-12-30 抓取）。

`Pregel` 实现 LangGraph 运行时，管理 LangGraph 应用的执行。编译 `StateGraph` 或创建 `@entrypoint` 都会得到可调用的 `Pregel` 实例。

> Pregel 运行时得名于 Google 的 Pregel 论文（大规模图并行计算方法）。

## 1. 概览：Actors + Channels

LangGraph 把 **actors**（角色/执行器）与 **channels**（通道）组合在一个应用中：

- **Actors** 从 channels 读数据、向 channels 写数据；
- Pregel 按 **Pregel 算法 / Bulk Synchronous Parallel（BSP）** 模型把执行组织成多个 step；
- 每个 step 分三阶段：

| 阶段 | 行为 |
|---|---|
| **Plan** | 决定本 step 执行哪些 actors：第一步选订阅了特殊 input channel 的 actors；后续步骤选订阅了上一步被更新 channel 的 actors |
| **Execution** | 并行执行所有选中的 actors，直到全部完成、有一个失败或超时；此阶段 channel 更新对 actors 不可见（下个 step 才可见） |
| **Update** | 用本 step actors 写入的值更新 channels |

重复直到没有可选 actors，或达到最大步数（recursion limit）。

## 2. Actors

**Actor** 是一个 `PregelNode`：订阅 channels、读数据、写数据；实现 LangChain 的 Runnable 接口。

## 3. Channels（通道）

Channels 用于 actors 之间通信。每个 channel 有值类型、更新类型与更新函数（接收更新序列并修改存储值）。可用于从一个 chain 向另一个 chain 发送数据，或向未来的自己发送数据。

| Channel 类型 | 语义 |
|---|---|
| **LastValue** | 保存最后写入的值（默认行为）；每个 step 只能写一次（或通过 reducer 组合）；适合 state 的单值字段 |
| **Topic** | 发布/订阅式：保存一个 step 内发布的所有值（可配累积/去重）；适合 `Send` 扇出把多个 worker 输出汇聚到一个 key |
| **BinaryOperatorAggregate** | 用二元操作符（如 `operator.add`）把旧值与所有新更新归约合并；对应 `Annotated[..., reducer]` 的 state 字段（如 `add_messages`） |
| **DeltaChannel** | 增量通道（消息/列表追加优化，避免每 step 重存全量历史）；需 bulk reducer 支持；可用 `snapshot_frequency` 控制全量快照频率；注意版本兼容与回滚行为 |

### LastValue

保存最后写入的值；适合 state 默认 key（无 reducer）。

### Topic

发布/订阅语义：本 step 发布的所有值都会被收集（可配置累积/去重策略）；`Send` 扇出时多个 worker 写同一 key 可用 Topic 语义汇总。

### BinaryOperatorAggregate

把 reducer 函数归约到现有值：`value = reduce(binary_op, [current_value, *updates])`；对应 LangGraph state 的 reducer 字段（`Annotated[list, operator.add]`、`add_messages` 等）。

### DeltaChannel

面向大规模消息历史的增量存储优化：只存增量，定期（`snapshot_frequency`）存全量快照以限制读取延迟；需要支持 bulk reducer；升级/回滚时注意版本兼容（旧版本读 DeltaChannel 可能不兼容）。

## 4. 与 Graph API 的关系

- `StateGraph` 编译后生成 `Pregel`；
- `add_node` → `PregelNode`；state 字段 → channels（按字段类型选择 LastValue/Topic/BinaryOperatorAggregate/DeltaChannel）；
- `Send` → 动态创建任务（fan-out）；`Command` → 更新 channels + 动态 goto；
- 每个 super-step 结束写 checkpoint（见 `02-流式与检查点内部机制.md`）。

## 参考

- [LangGraph runtime](https://docs.langchain.com/oss/python/langgraph/pregel)
- [Graph API overview](../02-concepts/01-图API总览.md) · [Persistence](../02-concepts/07-持久化与Checkpointer.md)
