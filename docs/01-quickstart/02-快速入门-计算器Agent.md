# 02 · 快速入门：用 Graph API 构建计算器 Agent

> 译自官方文档 [Quickstart](https://docs.langchain.com/oss/python/langgraph/quickstart)（2026-12-30 抓取，Python 版）。
> 目标：模型调用工具 → 工具返回结果 → 模型再调用直到给出最终答案（ReAct 型循环）。

## 1. 前置条件与安装

- 一个模型提供商的 API Key（示例用 Anthropic：`ANTHROPIC_API_KEY`）。
- 安装：

```bash
pip install -U langgraph langchain langchain-anthropic
# 或 uv add langgraph langchain langchain-anthropic
```

```bash
export ANTHROPIC_API_KEY="your-api-key"
```

## 2. 定义工具与模型

```python
from langchain.tools import tool
from langchain.chat_models import init_chat_model

model = init_chat_model("claude-sonnet-4-6", temperature=0)

@tool
def multiply(a: int, b: int) -> int:
    """Multiply `a` and `b`."""
    return a * b

@tool
def add(a: int, b: int) -> int:
    """Adds `a` and `b`."""
    return a + b

@tool
def divide(a: int, b: int) -> float:
    """Divide `a` and `b`."""
    return a / b

tools = [add, multiply, divide]
tools_by_name = {tool.name: tool for tool in tools}
model_with_tools = model.bind_tools(tools)
```

## 3. 定义状态（State）

图的 state 保存消息列表与 LLM 调用次数。`Annotated` + `operator.add` 表示**追加**而不是覆盖。

```python
from langchain.messages import AnyMessage
from typing_extensions import TypedDict, Annotated
import operator

class MessagesState(TypedDict):
    messages: Annotated[list[AnyMessage], operator.add]
    llm_calls: int
```

> 提示：LangGraph 的 state 在 Agent 整个执行期间持久存在。

## 4. 定义模型节点

```python
from langchain.messages import SystemMessage

def llm_call(state: dict):
    """LLM 决定是否调用工具"""
    return {
        "messages": [
            model_with_tools.invoke(
                [SystemMessage(content="You are a helpful assistant tasked with performing arithmetic on a set of inputs.")]
                + state["messages"]
            )
        ],
        "llm_calls": state.get("llm_calls", 0) + 1,
    }
```

## 5. 定义工具节点

```python
from langchain.messages import ToolMessage

def tool_node(state: dict):
    """执行工具调用"""
    result = []
    for tool_call in state["messages"][-1].tool_calls:
        tool = tools_by_name[tool_call["name"]]
        observation = tool.invoke(tool_call["args"])
        result.append(ToolMessage(content=observation, tool_call_id=tool_call["id"]))
    return {"messages": result}
```

## 6. 定义结束逻辑（条件边）

```python
from typing import Literal
from langgraph.graph import StateGraph, START, END

def should_continue(state: MessagesState) -> Literal["tool_node", END]:
    """根据最后一条消息是否有 tool_calls 决定继续还是结束"""
    messages = state["messages"]
    last_message = messages[-1]
    if last_message.tool_calls:
        return "tool_node"
    return END
```

## 7. 构建并编译 Agent

```python
agent_builder = StateGraph(MessagesState)

agent_builder.add_node("llm_call", llm_call)
agent_builder.add_node("tool_node", tool_node)

agent_builder.add_edge(START, "llm_call")
agent_builder.add_conditional_edges("llm_call", should_continue, ["tool_node", END])
agent_builder.add_edge("tool_node", "llm_call")

agent = agent_builder.compile()
```

> 生产环境可传入 `checkpointer=...` 获得持久化/中断/时间旅行能力（见 [07 持久化与 Checkpointer](../02-concepts/07-持久化与Checkpointer.md)）。

## 8. 可选：LangSmith tracing（本项目用 Langfuse）

```bash
export LANGSMITH_TRACING=true
export LANGSMITH_API_KEY="your-langsmith-api-key"
```

> 本项目观测接入 **Langfuse**：通过 `langfuse.langchain.CallbackHandler` 放入运行 config 的 `callbacks` 即可（无需 LangSmith 账号），见 `plan/05-LangSmith与Langfuse能力对照.md`。

## 9. 运行

```python
from langchain.messages import HumanMessage

messages = [HumanMessage(content="Add 3 and 4.")]
result = agent.invoke({"messages": messages})
for m in result["messages"]:
    m.pretty_print()
```

预期输出：Human 消息、对 `add` 的工具调用、工具结果 `7`、最终助手回复（具体文案随模型变化）。

## 下一步

- [03-图API设计思路与构建清单](./03-图API设计思路与构建清单.md)
- [01-图API总览](../02-concepts/01-图API总览.md)
