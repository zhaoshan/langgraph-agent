# docs · 技术文档索引

> 目录结构参照 parlant-agent 的 docs 组织（01-quickstart / 02-concepts / 03-production / 04-execution-chain），内容为 **LangGraph OSS（编排运行时）官方文档的中文整理**（plan/02 §1 对应的文档），译文基于官方英文文档（2026-12-30 抓取，链接见各文末），代码示例保持 Python 原样。

## 01-quickstart（入门）

| 文档 | 对应官方页面 |
|---|---|
| [01-LangGraph概览与安装](./01-quickstart/01-LangGraph概览与安装.md) | LangGraph overview |
| [02-快速入门-计算器Agent](./01-quickstart/02-快速入门-计算器Agent.md) | Quickstart |
| [03-图API设计思路与构建清单](./01-quickstart/03-图API设计思路与构建清单.md) | Thinking in the Graph API · Build checklist for the Graph API |

## 02-concepts（核心概念与能力）

| 文档 | 对应官方页面 |
|---|---|
| [01-图API总览](./02-concepts/01-图API总览.md) | Graph API overview |
| [02-状态与Reducer](./02-concepts/02-状态与Reducer.md) | Define and update state |
| [03-控制流-序列分支并行循环](./02-concepts/03-控制流-序列分支并行循环.md) | Build sequences, branches, and loops |
| [04-Send与Command](./02-concepts/04-Send与Command.md) | Use Send and Command |
| [05-节点配置-重试超时缓存](./02-concepts/05-节点配置-重试超时缓存.md) | Configure nodes |
| [06-子图Subgraphs](./02-concepts/06-子图Subgraphs.md) | Subgraphs |
| [07-持久化与Checkpointer](./02-concepts/07-持久化与Checkpointer.md) | Persistence · Checkpointers |
| [08-长期记忆Store](./02-concepts/08-长期记忆Store.md) | Stores |
| [09-流式Streaming](./02-concepts/09-流式Streaming.md) | Streaming |
| [10-中断与人工介入Interrupts](./02-concepts/10-中断与人工介入Interrupts.md) | Interrupts |
| [11-时间旅行TimeTravel](./02-concepts/11-时间旅行TimeTravel.md) | Use time-travel |
| [12-容错FaultTolerance](./02-concepts/12-容错FaultTolerance.md) | Fault tolerance |
| [13-记忆Memory](./02-concepts/13-记忆Memory.md) | Memory |
| [14-工作流与智能体模式](./02-concepts/14-工作流与智能体模式.md) | Workflows and agents |
| [15-函数式API](./02-concepts/15-函数式API.md) | Functional API overview |
| [16-DeepAgents](./02-concepts/16-DeepAgents.md) | Deep Agents overview / customization / subagents / backends / permissions / skills / HITL / rubric / streaming（**已纳入正式规划**） |

## 03-production（生产化）

| 文档 | 对应官方页面 |
|---|---|
| [01-本地服务与测试](./03-production/01-本地服务与测试.md) | Run a local server · Test |
| [02-应用结构与部署](./03-production/02-应用结构与部署.md) | Application structure · Deploy |
| [03-向后兼容与图迁移](./03-production/03-向后兼容与图迁移.md) | Backward compatibility · Graph migrations |
| [04-图可视化](./03-production/04-图可视化.md) | Visualize your graph |
| [05-可观测性](./03-production/05-可观测性.md) | LangSmith Observability（本项目以 Langfuse 为主，见 plan/05） |

## 04-execution-chain（执行链路）

| 文档 | 对应官方页面 |
|---|---|
| [01-执行模型Pregel](./04-execution-chain/01-执行模型Pregel.md) | LangGraph runtime（Pregel） |
| [02-流式与检查点内部机制](./04-execution-chain/02-流式与检查点内部机制.md) | 由 streaming / checkpointers / Pregel 整理 |

## 其他

- [dev-process/01-研发Harness与工程规范.md](./dev-process/01-研发Harness与工程规范.md)：研发 Harness、DDD 分包与 API 规范
- [specs/README.md](./specs/README.md)：规格与 EARS AC 模板

- [spikes/01-阶段0选型验证报告.md](./spikes/01-阶段0选型验证报告.md)：阶段 0 环境搭建与选型验证（Docker 栈、LangGraph 原语 spike、Langfuse 回调、React Flow、自建 runtime vs Agent Server 评分）

- [specs/phase1-compiler-runtime.md](./specs/phase1-compiler-runtime.md)：阶段 1 Spec→Graph 编译器 + Runtime MVP 规格、AC 映射与验证命令

- [specs/phase2-bff-web.md](./specs/phase2-bff-web.md)：阶段 2 BFF + Web 工作台规格、AC 映射、评测预留数据模型
- [spikes/03-阶段2BFF与工作台验证报告.md](./spikes/03-阶段2BFF与工作台验证报告.md)：阶段 2 验证结果
