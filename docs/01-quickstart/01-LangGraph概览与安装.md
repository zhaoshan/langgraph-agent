# 01 · LangGraph 概览与安装

> 译自官方文档 [LangGraph overview](https://docs.langchain.com/oss/python/langgraph/overview)（2026-12-30 抓取）。

## 1. 是什么

LangGraph 是用于**长时运行、有状态 Agent** 的**低级编排框架与运行时**。你把工作流定义为由**共享状态（state）、节点（nodes）、边（edges）**构成的图，并可以在同一个图中混合**确定性步骤**与**LLM 驱动步骤**。

LangGraph 关注的是编排能力：**持久化执行（durable execution）**、**流式（streaming）**、**人工介入（human-in-the-loop）**。它**不规定 prompt 或 Agent 架构**。

在开始之前，先了解 Agent 的基本构建块：模型（models）与工具（tools）。官方文档示例常用 LangChain 做这些集成，但 **LangGraph 不依赖 LangChain**。

如果你想要更高层的 Agent 循环，可以先用 **Deep Agents** 或 LangChain 的 **agents**（`create_agent`）。当你需要对**状态与控制流有显式控制**时，用 LangGraph。

### LangChain 产品如何配合

| 产品 | 定位 |
|---|---|
| **Deep Agents** | Agent harness：在 LangGraph 之上提供规划、子 Agent、文件系统工具与上下文管理 |
| **LangChain** | Agent 框架：模型、工具、Agent 循环的抽象与集成 |
| **LangGraph** | 编排运行时：durable execution、streaming、human-in-the-loop、persistence |
| **LangSmith** | 平台：跨框架的 tracing、evaluation、prompts 与部署（本项目观测/评测以 **Langfuse** 为主，见 `plan/05-LangSmith与Langfuse能力对照.md`） |
| **LangSmith Engine** | 检测 LangGraph Agent trace 中的问题并给出修复建议（可开 PR） |
| **LangSmith Fleet** | 无代码 Agent 构建器（模板/集成/例行自动化） |

## 2. 安装

```bash
pip install -U langgraph
# 或
uv add langgraph
```

最小图示例：

```python
from langgraph.graph import StateGraph, MessagesState, START, END

def mock_llm(state: MessagesState):
    return {"messages": [{"role": "ai", "content": "hello world"}]}

graph = StateGraph(MessagesState)
graph.add_node(mock_llm)
graph.add_edge(START, "mock_llm")
graph.add_edge("mock_llm", END)
graph = graph.compile()

graph.invoke({"messages": [{"role": "user", "content": "hi!"}]})
```

完整计算器 Agent 示例见 [02-快速入门-计算器Agent](./02-快速入门-计算器Agent.md)。

## 3. 核心能力

LangGraph 提供有状态、长时运行工作流所需的运行时原语；它不抽象 prompt，也不强制固定 Agent 架构。

- **确定性与 Agentic 步骤组合**：手写节点与模型驱动节点可放在同一个图中。
- **持久化（Persistence）**：对状态做 checkpoint，在失败或暂停后恢复。
- **人工介入（Human-in-the-loop）**：暂停执行、检查或编辑状态，然后继续。
- **记忆（Memory）**：短期 thread 状态 + 跨会话长期记忆（Store）。
- **流式（Streaming）**：在图运行时流式输出 token、状态更新与其他事件。

## 4. 集成、部署与可观测

LangGraph 可以独立工作，也可以配合其他 LangChain 产品：

- **LangChain**：构建在 LangGraph 之上的集成与 Agent 抽象。
- **LangSmith Agent Server**：部署并扩展有状态 Agent，配合 Studio 做可视化原型（本项目自建 OSS runtime，API 形状对齐 Agent Server）。
- **LangSmith Observability**：追踪请求、评测输出、监控部署（本项目用 Langfuse 替代，见 plan/05）。

## 参考

- [Quickstart](https://docs.langchain.com/oss/python/langgraph/quickstart)
- [Graph API overview](https://docs.langchain.com/oss/python/langgraph/graph-api)
- [Frameworks, runtimes, and harnesses](https://docs.langchain.com/oss/python/concepts/products)
- 官方入门代码：`pip install -U langgraph` → 见上文最小示例
