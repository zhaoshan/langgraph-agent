# 16 · Deep Agents（Agent Harness）

> 译自官方文档 [Deep Agents overview](https://docs.langchain.com/oss/python/deepagents/overview) 及 Customization / Subagents / Async subagents / Dynamic subagents / Backends / Permissions / Skills / Memory / Context engineering / Sandboxes / Human-in-the-loop / Rubric / Streaming（2026-12-30 抓取）。
> 本项目已将其**正式纳入规划**：作为 `deep_agent` 节点类型接入（见 `plan/03-架构与核心设计.md` §5.6 / §9.1、`plan/04` 阶段 3/6/7）。

## 1. 是什么

Deep Agents 是构建**复杂、多步长任务**的 **Agent harness**：在 LangChain 与 LangGraph 之上提供

- **规划（planning / todo）**
- **虚拟文件系统**（上下文卸载、跨轮/跨 thread 文件）
- **子 Agent（subagent）**（上下文隔离、并行/后台）
- **长期记忆（memory 文件 / Store）**
- **技能（skills）**（按需加载的领域知识包）
- **权限（permissions）**、**沙箱（sandboxes）**、**HITL**、**rubric 自评**、**流式（含子 Agent 流）**

Deep Agents 有两种运行方式：**LangSmith Managed Agents**（托管运行时）或 **Deep Agents SDK**（开源，自托管——本项目用 OSS SDK `deepagents`，不依赖 Managed Agents）。

核心能力：
- 在环境中行动：工具、读写文件、执行代码
- 连接数据：在合适时机加载 memories / skills / domain knowledge
- 管理增长的上下文：摘要历史、把大结果卸载到文件系统
- 并行任务：把工作委托给通用/专用子 Agent（隔离的上下文窗口）
- 保持人在环路：关键决策点暂停审批
- 持续改进：根据真实使用更新 memory / skills / prompts

## 2. 快速开始

```bash
pip install deepagents
# 或 uv add deepagents
```

```python
from deepagents import create_deep_agent

def get_weather(city: str) -> str:
    """Get weather for a given city."""
    return f"It's always sunny in {city}!"

agent = create_deep_agent(
    model="openai:gpt-6.1-sol",
    tools=[get_weather],
    system_prompt="You are a helpful assistant",
)

agent.invoke({"messages": [{"role": "user", "content": "what is the weather in sf"}]})
```

`create_deep_agent` 常用参数（Customization 文档）：

| 参数 | 说明 |
|---|---|
| `model` / `tools` / `system_prompt` | 模型、工具、系统提示词 |
| `middleware=` | 额外 middleware 合并进 Deep Agents stack；`.name` 匹配内置项则替换 |
| `subagents=` | 自定义子 Agent（委托任务） |
| `backend=` | 文件系统后端（默认 `StateBackend`） |
| `permissions=` | 路径级访问控制规则 |
| `skills=` | Skills 目录（按需加载知识） |
| `memory=` | 启动加载的 AGENTS.md 风格文件 |
| `interrupt_on=` | 工具调用前暂停审批（自动加 `HumanInTheLoopMiddleware`） |
| `response_format=` | 结构化输出 |
| `state_schema=` / `context_schema=` | 自定义图 state / 每次运行的 runtime context |

## 3. 子 Agent（Subagents）

- **同步子 Agent**：`subagents=[{name, description, prompt, tools, model, ...}]`；主管 Agent 阻塞等待完成。用途：**上下文隔离**（主 Agent 只收最终结果，不收几十次工具调用细节）、专用领域指令/工具。
- **异步子 Agent**（[async-subagents](https://docs.langchain.com/oss/python/deepagents/async-subagents)）：主管 Agent 立即拿到 task id 并继续与用户交互；可查状态、追加指令、取消；在 Agent Server 上还会回报完成/失败/需要输入。适合长时、可并行、需要中途 steering 的任务。
- **动态子 Agent**（[dynamic-subagents](https://docs.langchain.com/oss/python/deepagents/dynamic-subagents)）：用 interpreter 从代码里派发/编排子 Agent。

## 4. 文件系统后端（Backends）

内置文件工具：`ls`、`read_file`、`write_file`、`edit_file`、`delete`、`glob`、`grep`；`read_file` 支持图片（多模态返回）。Sandbox 与 `LocalShellBackend` 额外提供 `execute`（shell 命令）。

| backend | 说明 |
|---|---|
| **Default / State** | 默认；文件存于 LangGraph **state**，随 checkpointer 在 thread 内跨轮持久，不跨 thread 共享 |
| **Filesystem**（`FilesystemBackend(root_dir=...)`） | 访问本机文件系统（`root_dir` 必须绝对路径）；常配 `CompositeBackend` 把内部数据与项目文件分开 |
| **Store**（`StoreBackend(namespace=...)`） | 持久化到 LangGraph **Store**，跨 thread；适合长期记忆/指令 |
| **Context Hub**（`ContextHubBackend("...")`） | 存到 LangSmith Hub 仓库（本项目不用，改用 Store/Skills 市场） |
| **Sandbox** | 隔离环境 + `execute` 工具（见 §8） |
| **Composite** | 按路径路由到多个 backend |

## 5. 权限（Permissions，`deepagents>=0.5.2`）

声明式文件权限规则：`permissions=[FilesystemPermission(operations=[...], paths=[...], mode=...)]`。

| 字段 | 说明 |
|---|---|
| `operations` | `["read"]` / `["write"]`（read 覆盖 ls/read_file/glob/grep；write 覆盖 write_file/edit_file/delete） |
| `paths` | 路径 glob（如 `["/workspace/**"]`，支持 `**` 与 `{a,b}`） |
| `mode` | `allow` / `deny` / `interrupt`（默认 allow） |

- **first-match-wins**：按声明顺序，第一条匹配的规则生效；无规则匹配 → **允许**（permissive default，注意安全设计）。
- `mode="interrupt"`（`deepagents>=0.6.8`）：匹配的写操作暂停等人工审批（自动并入 HITL middleware，与 `interrupt_on` 同一恢复流程）。
- **限制**：只覆盖内置文件工具；**不覆盖**自定义工具/MCP 工具；**不适用于 sandbox backend**（sandbox 支持任意命令执行，靠沙箱隔离）。

## 6. Skills（技能）

- Skills 把领域知识打包成可复用目录：`SKILL.md`（YAML frontmatter 含 `name`、`description`）+ scripts/references/templates。
- 启动时 Agent 只得到技能摘要（名字/描述），**相关时才读取全文**（按需加载，避免上下文膨胀）。
- 通过 `skills=["./skills/"]` 传入；项目/用户级目录约定见官方文档。

## 7. Memory（记忆）与上下文工程

- **Memory 文件**：通过 `memory=["./AGENTS.md", ...]` 指向文件；由 backend 决定存储位置与访问权限；启动加载到 system prompt 或按需读取。
- **short-term**：thread 级 checkpointer；**long-term**：跨 thread 的 Store。
- **上下文工程**（[context-engineering](https://docs.langchain.com/oss/python/deepagents/context-engineering)）：摘要历史、把大工具结果卸载到文件系统、自定义 `state_schema`/`context_schema`（user id、API key、feature flags 等运行时上下文）。

## 8. 沙箱（Sandboxes）

- Sandbox 是**backend 的一种**：除标准文件工具外，额外提供 **`execute`** 工具（在隔离环境运行 shell 命令）。
- 目的：隔离 Agent 生成的代码/命令，避免访问宿主凭据、文件与网络。
- 需要与资源/网络/超时配额、审计配合使用（本项目阶段 6 落地）。

## 9. Human-in-the-loop（`interrupt_on`）

- `interrupt_on={tool_name: True | False | InterruptOnConfig}`：工具调用前暂停审批（approve/edit/reject/respond，`allowed_decisions` 可配；Python 可加 `when` 谓词只对特定调用中断）。
- 设置后自动加入 `HumanInTheLoopMiddleware`；取消/中断时由 `PatchToolCallsMiddleware` 修复消息历史。
- 与 `permissions.mode="interrupt"` 共用同一恢复流程（`Command(resume=...)`）。

## 10. Rubric grading（`RubricMiddleware`，`deepagents>=0.6.5`）

- 声明「完成标准」的 rubric（criteria 列表），Agent 产出后用 LLM-as-a-judge 评审并驱动迭代修订，直到全部通过或达到 `max_iterations` 上限。
- 运行时自评（与离线 LangSmith/评测实验的 LLM-as-a-judge 对应）。

## 11. 流式（Streaming）

- 基于 LangGraph 的 subgraph streaming：`stream_subgraphs=True` 时，每个流式事件带 **namespace** 标识是主 Agent 还是哪个子 Agent。
- 可流式：子 Agent 进度、主/子 Agent 的 LLM token、工具调用与结果、节点内自定义更新。
- 前端模式：子 Agent 流式卡片、todo 列表、sandbox UI。

## 12. 误用/安全提示（本项目约束）

- `permissions` 默认 permissive（无规则→allow），且不覆盖自定义/MCP 工具与 sandbox backend → **必须显式 deny 默认 + 工具级审批/沙箱**。
- `FilesystemBackend` / `LocalShellBackend` / sandbox 可访问宿主环境 → 本项目**默认仅 state backend**，filesystem 仅限 workspace 白名单，sandbox 强制隔离+限额，shell/execute 必须审批。
- 子 Agent 继承父节点权限/沙箱，不得放宽；成本需设置子 Agent 数量/迭代/`max_iterations` 上限。
- 版本要求：permissions interrupt ≥0.6.8、rubric ≥0.6.5（本项目锁定 `deepagents>=0.6.8`）。

## 参考

- Deep Agents overview：https://docs.langchain.com/oss/python/deepagents/overview
- Customization：https://docs.langchain.com/oss/python/deepagents/customization
- Subagents：https://docs.langchain.com/oss/python/deepagents/subagents · Async：/async-subagents · Dynamic：/dynamic-subagents
- Backends：https://docs.langchain.com/oss/python/deepagents/backends · Permissions：/permissions · Sandboxes：/sandboxes
- Skills：https://docs.langchain.com/oss/python/deepagents/skills · Memory：/memory · Context engineering：/context-engineering
- HITL：https://docs.langchain.com/oss/python/deepagents/human-in-the-loop · Rubric：/rubric · Streaming：/streaming
