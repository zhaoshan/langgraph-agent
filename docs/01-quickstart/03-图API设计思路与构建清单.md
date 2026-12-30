# 03 · 图 API 设计思路与构建清单

> 译自官方文档 [Thinking in the Graph API](https://docs.langchain.com/oss/python/langgraph/thinking-in-graph-api) 与 [Build checklist for the Graph API](https://docs.langchain.com/oss/python/langgraph/use-graph-api)（2026-12-30 抓取）。

## 一、用图 API 思考（以客服邮件 Agent 为例）

用 Graph API 构建 Agent 时，把流程拆成离散的**节点（nodes）**，描述每个节点的决策与跳转，再用共享的**状态（state）**连接节点——节点读 state、返回 state 更新。

### 第 1 步：把工作流画成离散步骤

先不要写代码，列出步骤并画出连接关系。示例需求（客服邮件 Agent）：

| 节点 | 职责 |
|---|---|
| Read Email | 抽取/解析邮件内容 |
| Classify Intent | LLM 分类紧急程度与主题，路由到搜索 / bug 跟踪 / 草稿 |
| Doc Search | 查询知识库 |
| Bug Track | 在跟踪系统创建/更新 issue |
| Draft Reply | 生成回复，路由到人工审核或发送 |
| Human Review | 升级给人工审核/处理 |
| Send Reply | 发送邮件回复 |

- **实线箭头** = 固定边（构建图时就确定的下一步）。
- **虚线箭头** = 节点内部在运行时用 `Command` 选择的路由。
- 有的节点沿固定边继续（Read Email → Classify Intent），有的用 `Command` 决定下一个节点（Classify Intent、Draft Reply、Human Review）。

### 第 2 步：明确每个步骤要做什么

把节点归为四类，并写出它需要的静态/动态上下文与策略：

| 类型 | 何时用 | 示例要点 |
|---|---|---|
| **LLM 步骤** | 理解、分析、生成文本、推理决策 | Classify intent：静态 prompt（分类/紧急定义/格式）+ 动态 state（邮件内容/发件人）→ 结构化分类结果；Draft reply：语气规范/政策/模板 + 分类结果/搜索结果 |
| **数据步骤** | 从外部来源取信息 | Doc search：查询由意图与主题构造；瞬时失败可指数退避重试；可缓存常见查询 |
| **动作步骤** | 执行外部动作 | Send reply：审批后执行、网络问题可重试、不应缓存；Bug track：意图为 bug 时总执行、不可丢、返回 ticket id |
| **用户输入步骤** | 需要人工介入 | Human review：决策上下文（原邮件/草稿/紧急度/分类）、预期输入（approval boolean + 可选编辑文本）、高紧急/账单/复杂问题触发、拒绝则结束不发 |

> 重要：用 `interrupt()` 实现需要人工输入的步骤（见 [10 中断与人工介入](../02-concepts/10-中断与人工介入Interrupts.md)）。

### 第 3 步：设计 State

State 是 Agent 的共享记忆（笔记本）。设计时问两个问题：

- **需要跨步骤持久？** 是 → 放入 state（原邮件/发件人、分类结果、检索结果/工单上下文、草稿回复、执行元数据）。
- **能从其它数据推导？** 是 → 不存，用到时计算。

**保持 state 原始，prompt 按需格式化**：state 里存原始数据而不是拼好的 prompt 文本。好处：不同节点可以用不同格式；改 prompt 模板不改 state schema；调试时看到节点收到的真实数据。

### 第 4 步：构建节点与错误处理

节点是接收当前 state、返回 state 更新的函数；需要同时选择下一步时返回 `Command`。错误处理策略：

| 错误类型 | 谁来修 | 策略 | 何时用 |
|---|---|---|---|
| 瞬时错误（网络/限流） | 系统自动 | 节点 `retry_policy` | 重试通常可恢复的临时失败 |
| LLM 可恢复错误（工具失败/解析问题） | LLM | 把错误写入 state 并路由回去 | 模型可凭更多上下文调整 |
| 用户可修复错误（缺信息/指令不清） | 人 | `interrupt()` 暂停 | 需要用户输入才能继续 |
| 重试耗尽后的可恢复失败 | 开发者 | `error_handler` | 重试耗尽后走补偿分支 |
| 未预期错误 | 开发者 | 让 run 失败 | 需要开发者修复的 bug |

### 第 5 步：连接与试跑

定义节点、边（含条件边/Command 路由）、`StateGraph`、`compile()`，然后用 `invoke`/`stream` 运行与观察。

**节点粒度权衡**：拆得越细，可控/可测/可观测越好，但图复杂度与状态传递成本越高；按「一个明确职责 + 清晰输入输出」划分。

---

## 二、Graph API 构建清单（按顺序决策）

**1. 定义共享状态**

- 选择 schema（`TypedDict` / dataclass / Pydantic）。
- 多个节点写同一个 key 时加 **reducer**（例如消息追加用 `add_messages`）。
- 需要隐藏内部通道时用 private / input-output schema。

```python
from typing import Annotated
import operator
from typing_extensions import TypedDict

class State(TypedDict):
    foo: int                               # 覆盖
    bar: Annotated[list[str], operator.add]  # 追加
```

**2. 选择控制流**

- **顺序**：固定步骤依次执行（`add_edge` / `add_sequence`）。
- **分支**：条件边按 state 选下一节点。
- **并行**：扇出到多个节点再汇聚（配合 reducer）。
- **循环**：循环到终止条件，或用 recursion limit 限制次数。

**3. 是否需要 `Send` / `Command`**

大多数图只需要节点、边、条件边；遇到以下情况再用额外原语：

- **`Send`**：同一个节点要对「运行时才知道数量的条目」各执行一次（map-reduce / orchestrator-worker）。
- **`Command`**：某一步既要更新 state 又要选择下一节点、从中断恢复，或工具要写 state。

**4. 按需配置节点**

- 不稳定/慢的步骤：重试与超时。
- 错误处理器、图级节点默认值（`set_node_defaults`）。
- 昂贵重复计算：缓存（`cache_policy`）。
- 不属于 state 的依赖：runtime context / config。

**5. 可视化图**

`graph.get_graph().draw_mermaid()` / `draw_mermaid_png()` 检查拓扑与路由。

## 参考

- [Thinking in the Graph API](https://docs.langchain.com/oss/python/langgraph/thinking-in-graph-api)
- [Build checklist for the Graph API](https://docs.langchain.com/oss/python/langgraph/use-graph-api)
