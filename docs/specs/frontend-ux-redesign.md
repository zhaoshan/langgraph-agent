# 前端交互设计与优化专题（Agent Studio UX Redesign）

> 状态：Batch 1–4 及全部当前可执行 UX 项已完成（2026-12-31）：资源中心重构与预置资源、工作台高级模块、Agents 模板库/列表筛选/最近访问、Playground 检查器 tabs、版本与评测三栏、Agent 概览页（含最近运行）、从 Agent 返回资源中心面包屑、移动端分类 tabs、文档标题与可访问性/响应式基础。
> 参考：`parlant-agent/design/agentstudio`（ctxbar + comp-nav + list-pane + inspector 三栏模式）、`parlant-agent-web`（Build/Skills/Settings 页面）、`ui-ux-pro-max` skill（空态/渐进披露/确认删除/可见标签/深度链接/列表详情模式）、联网调研（SaaS empty-state / first-use UX / AI Agent patterns）。

## 1. 现状问题（交互审计）

1. **页面割裂**：全局侧栏 + 页面内 tabs + 卡片叠加；资源管理页既不是列表详情模式，也没有独立上下文，空间利用率低。
2. **空环境体验差**：清空数据库后工具注册表/知识库/MCP/技能/Memory 全部空白；用户需要先理解字段、先填名称才能添加，没有预置目录或模板引导。
3. **新增与详情混杂**：创建表单常驻顶部/列表上方，与列表、搜索、详情查询堆在同一屏；复杂资源（工具 config/schema/版本、知识库文档/检索）缺少独立详情工作区。
4. **可见性/层级弱**：系统预置资源（builtin 工具）不在资源页展示；平台工具版本历史、来源、审批/敏感标记不可见。
5. **状态与反馈**：删除无二次确认、加载/空态/错误态/成功反馈不统一；URL 不反映当前分类，不能深链分享。

## 2. 设计原则（来自 skills + 调研）

- **Master-Detail 三栏**：分类导航（当前位置高亮）→ 资源列表（搜索/筛选/新建入口）→ 详情/表单工作区；创建/编辑与详情分离，右侧同一区域按 `detail | create | edit` 切换。
- **预置优先的空态**：任何分类空环境都展示系统预置资源或「模板卡片」（一键创建集合+示例文档 / 预填 HTTP 工具 / MCP 模板 / 技能模板 / Memory 示例 namespace），空态必须给出下一步动作。
- **渐进披露**：详情页先展示摘要/元数据/状态徽标/主要操作，config/schema/版本历史/检索测试放入分区；复杂 JSON 仅在编辑表单/高级区出现。
- **状态可见**：类型、启用状态、审批/敏感标记、版本号使用语义 Badge（不仅靠颜色）；版本历史按降序显示当前版本。
- **破坏性操作确认**：删除使用内联二次确认（确认删除/取消），成功后清空选择并刷新列表。
- **深度链接**：资源分类写入 URL `?category=tools|knowledge|mcp|skills|memory`，刷新/分享保持当前分类。
- **可访问性**：可见标签、`aria-current` 当前分类、错误 `role=alert`、按钮状态明确；避免仅 hover 可见操作。
- **风格统一**：沿用现有 light 中性色 tokens 与 12/13px 紧凑密度（参考 parlant），不照搬 ui-ux-pro-max 输出的 dark glass 方案。

## 3. 信息架构（资源中心）

```
/资源中心 header：标题 + 分类描述
├─ （分类导航已上移到全局侧栏「资源中心」分组：工具 / 知识库 / MCP 服务器 / 技能 / 长期记忆，见 §7）
├─ 列表栏（340px）：标题+计数+[＋新建] / 搜索 / 资源条目
└─ 工作区（flex-1）：
   ├─ 无选中：预置资源与模板（builtin 工具目录 / 知识库模板 / MCP 模板 / 技能模板 / Memory 示例）
   ├─ 选中：详情视图（摘要 + 分区 + 版本历史/文档/检索测试 + 编辑/删除）
   └─ 新建/编辑：独立表单 + 取消/保存，保存回详情
```

### 各分类交互

| 分类 | 列表 | 详情 | 新建/编辑 | 预置 |
|---|---|---|---|---|
| 工具 | 平台工具（名称/id/类型/版本/审批标记） | 基本信息、config/input_schema JSON、版本历史 | 独立表单（id/name/type/config/schema/timeout/retry/敏感/审批） | 系统预置工具目录（7 个 builtin）；「新建平台 HTTP 工具」「新建 MCP 工具」模板 |
| 知识库 | 集合列表 | 文档列表、导入文档折叠区、检索测试（结果含 source/score） | 新建集合表单（创建空白/创建并导入示例文档） | 「帮助中心知识库」预设（含示例文档） |
| MCP | MCP 服务器列表 | 连接配置/认证引用/工具白名单/参数 | 表单（http/sse/stdio） | HTTP MCP / Stdio MCP 模板 |
| 技能 | 技能列表（mode badge） | prompt/script 查看、模式与状态 | 表单（llm/script） | 摘要技能/分类技能模板 |
| Memory | namespace/query 查询 + 条目列表 | key、namespace、value JSON、删除 | 无新增（由 Agent store_memory 写入） | 示例 namespace 快捷查询 |

## 4. 后续批次（专题路线）

- **Batch 1（已完成）**：资源中心三栏重构、预置目录/模板、新建/编辑/详情分离、平台工具版本历史展示、深度链接、确认删除。
- **Batch 2（已完成）**：工作台全模块对齐——新增「高级」分组与 `MiddlewareModule`/`RetrieversModule`/`MemoryModule`/`GuardrailsModule`；节点检查器补齐描述、节点中间件多选、human/handoff/retrieval/condition/subgraph/router 专属属性；统一 `F`/`JsonTextarea`/`Input`/`Select`/`Switch` 表单原语（Section/EmptyState/ConfirmDialog 以模块内一致模式实现）。
- **Batch 3（已完成）**：`GET /api/v1/agent-templates` 与 Agents 首页模板库；Playground 对话为主 + 右侧检查器 tabs（时间线/状态/Trace/历史/Deep Agent）；版本页与评测页 master-detail；新增 Agent 概览页 `/agents/:agentId`（Tabs 第一位「概览」，展示发布/草稿/最近版本/最近运行与快捷操作）。
- **Batch 4（已完成）**：全局 `:focus-visible` 焦点样式、`aria-current`/`role=alert`、资源/列表窄屏纵向堆叠（`flex-col lg:flex-row`）、窄屏（<1024）默认折叠为图标轨、资源页移动端横向分类 tabs、页面 `document.title`；参考 parlant-agent-web 统一全局字号规范（body 14px / line-height 1.5，组件字号整体 +1px，muted/ink token 对齐），375/768/1024/1440 可通过浏览器手测做视觉回归。
- **补充已完成**：知识库详情左对齐并新增文档原文/chunk 切片展示（后端 `GET /knowledge/documents/{id}/chunks`），检索测试改为可收起右侧抽屉；Playground 增加当前 Agent 历史会话左侧栏（可切换会话并加载消息/状态/历史），右侧检查器缩窄为 480px（较原 240px 放宽一倍）；工作台中间件/检索器/记忆与中断/护栏与上下文详情统一左对齐（`max-w-[820px]`、右侧留白）；Agents 首页改为参考 parlant-agent-web Home 的紧凑卡片网格（桌面 4 列 × 3 行，固定高度 184px）与分页（每页 12 个，URL `page` 深链）；资源中心工具页左侧分组展示系统预置/平台工具并支持搜索与选择，MCP/技能页统一左侧列表 + 右侧详情；工具栏创建按钮位于左侧列表上方，右侧详情/表单左对齐（`self-start`）并保留右侧留白；搜索/状态筛选写入 URL（刷新/返回保留）、滚动位置恢复；「从模板创建」「导入 JSON」「＋ 新建 Agent」均为工具栏独立按钮，点击弹出对话框表单；全局侧栏底部「最近访问的 Agent」（localStorage，最多 3 个）；从 Agent 上下文进入资源中心携带 `from=agent:<id>` 并展示「← 返回 Agent」；Agent 概览「最近运行」列表。
- **后续可选优化（非阻塞）**：`Section`/`EmptyState`/`ConfirmDialog`/`Toast` 抽取为跨 feature 共享组件；窄屏侧栏 overlay 抽屉（当前为图标轨）；质量/Console/设置/部署/观测/诊断导航属于后续阶段（Phase 5–7），本专题不实现。

## 5. 验收标准（EARS）

| AC | 句式 | 测试映射 |
|---|---|---|
| AC-FE-01 | WHEN 打开资源中心，THE SYSTEM SHALL 以分类导航 + 列表 + 详情/表单工作区三栏呈现；空环境展示系统预置工具/模板而非空白；创建/编辑表单与详情视图分离，工具详情展示版本历史 | `web/src/features/resources/ResourcesPage.test.tsx`（AC-FE-01） |
| AC-FE-02 | WHEN 在知识库空态点击预置模板，THE SYSTEM SHALL 创建集合并导入示例文档，支持导入文档与检索测试；Memory 分类支持 namespace 查询与条目详情 | `ResourcesPage.test.tsx`（AC-FE-02） |
| AC-FE-03 | WHEN 切换资源分类，THE SYSTEM SHALL 将分类写入 URL query 并高亮当前分类（可刷新/分享保持）；从 Agent 进入时展示返回 Agent 入口，窄屏展示横向分类 tabs | `web/src/app/AgentLayout.test.tsx`（AC-FE-03）、`ResourcesPage.test.tsx`（AC-FE-03） |
| AC-FE-04 | WHEN 在全局页与 Agent 页间切换，THE SYSTEM SHALL 全局侧栏只展示全局入口，Agent 页展示上下文栏 + 专属 Tabs；Agent 切换器切 Agent 时保留当前 tab；全局侧栏可折叠 | `web/src/app/AgentLayout.test.tsx`（AC-FE-04） |
| AC-FE-05 | WHEN 打开 Agents 首页，THE SYSTEM SHALL 展示预置 Agent 模板库，点击模板创建 Agent 并进入构建工作台 | `web/src/features/agents/AgentsPage.test.tsx`（AC-FE-05）、`server/tests/test_agent_templates.py` |
| AC-FE-06 | WHEN 编辑 Agent 高级能力，THE SYSTEM SHALL 提供中间件/检索器/记忆与中断/护栏与上下文模块，并在节点检查器支持节点中间件多选与专属属性 | `web/src/features/build/modules/AdvancedModules.test.tsx`（AC-FE-06）、`BuildPage.test.tsx`（AC-FE-06） |
| AC-FE-07 | WHEN 在 Playground 查看运行信息，THE SYSTEM SHALL 以右侧检查器 tabs 切换时间线/状态/Trace/历史/subagent 面板 | `PlaygroundPage.test.tsx`（AC-P2-05/06、AC-P2-07、AC-P3E-03 含 tabs 切换断言） |
| AC-FE-08 | WHEN 打开版本页/评测页，THE SYSTEM SHALL 以列表 + 详情 master-detail 呈现并保持发布/回滚/数据集操作可用 | `VersionsPage.test.tsx`、`EvalPage.test.tsx` |
| AC-FE-09 | WHEN 进入 `/agents/:agentId` 或点击「概览」tab，THE SYSTEM SHALL 展示发布版本/草稿状态/最近版本/最近运行与快捷操作入口 | `web/src/features/agents/AgentOverviewPage.test.tsx`（AC-FE-09） |
| AC-FE-10 | WHEN 在 Agents 列表搜索/筛选或访问 Agent，THE SYSTEM SHALL 将条件写入 URL 并保留返回位置，同时把最近访问 Agent（最多 3 个）展示在全局侧栏底部 | `web/src/features/agents/AgentsPage.test.tsx`（AC-FE-10）、`web/src/app/AgentLayout.test.tsx`（AC-FE-04） |
| AC-FE-11 | WHEN 浏览 Agents 首页，THE SYSTEM SHALL 以紧凑卡片网格展示（桌面 4 列 × 3 行）并按每页 12 个分页，支持页码/上一页/下一页切换且写入 URL `page`，筛选变化后回到第 1 页 | `web/src/features/agents/AgentsPage.test.tsx`（AC-FE-11） |
| AC-FE-12 | WHEN 点击「新建 Agent」，THE SYSTEM SHALL 弹出独立表单对话框，填写名称/描述后创建并进入构建工作台 | `web/src/features/agents/AgentsPage.test.tsx`（AC-FE-12） |
| AC-FE-13 | WHEN 点击「导入 JSON」，THE SYSTEM SHALL 弹出独立导入对话框，校验 JSON 并预览摘要，通过后保存草稿并进入构建工作台 | `web/src/features/agents/AgentsPage.test.tsx`（AC-FE-13） |
| AC-FE-14 | WHEN 打开工具资源页，THE SYSTEM SHALL 在左侧列表分组展示系统预置工具与平台工具并支持搜索，右侧展示所选工具详情且内容左对齐 | `ResourcesPage.test.tsx`（AC-FE-14） |
| AC-FE-15 | WHEN 打开 MCP 或技能资源页，THE SYSTEM SHALL 左侧展示可搜索的列表（创建按钮在列表上方），右侧左对齐展示详情 | `ResourcesPage.test.tsx`（AC-FE-15） |
| AC-FE-16 | WHEN 打开 Playground 试跑页，THE SYSTEM SHALL 左侧展示当前 Agent 全部历史会话并支持点击切换加载消息/状态，右侧检查器宽度调整为 480px | `PlaygroundPage.test.tsx`（AC-FE-16） |
| AC-FE-17 | WHEN 查看知识库详情，THE SYSTEM SHALL 右侧详情左对齐并展示文档原文与 chunk 切分；检索测试以可收起侧边抽屉展示并压缩左侧内容区 | `ResourcesPage.test.tsx`（AC-FE-02）、`server/tests/test_assets_knowledge.py` |

## 6. 参考来源

- 空态与首次使用 UX：https://www.saasui.design/empty-state-ui-design 、https://illos.dev/guides/empty-state-illustrations
- AI Agent UX 模式：https://aiuxplayground.com/patterns/agents
- 本地 parlant 设计规范：`parlant-agent/design/agentstudio/02-build-modules-design.md`、`02-workbench.html`

## 7. 全局导航与 Agent 上下文布局（2026-12-31 设计）

### 7.1 结论：全局侧栏 + Agent 上下文横栏，不再把 Agent 专属入口放进全局侧栏

当前 `AppLayout` 侧栏同时放了全局入口（Agent 列表/资源管理）和「当前 Agent」（构建/试跑/版本/评测），导致：
- 全局页面与 Agent 页面层级混杂；
- 没有当前 Agent 时/切换 Agent 时菜单跳动；
- 进入资源中心后出现「全局侧栏 + 页面分类栏」双层左栏但缺少折叠能力；
- Agent 内部页面不能明确表达「你正在哪个 Agent 的哪个阶段」。

推荐结构：

```text
┌──────────────┬───────────────────────────────────────────────────────────┐
│ 全局导航栏    │ Agent 上下文栏（仅 /agents/:agentId/*）：                   │
│ (可折叠 208↔56)│ [← Agents] [头像] {Agent 名称} [未发布/版本徽标]  [Agent 切换 ▾] │
│              │ 构建 Build ｜ 试跑 Playground ｜ 版本 Versions ｜ 评测 Eval      │
│ ▸ Agents     ├───────────────────────────────────────────────────────────┤
│ ▸ 资源中心    │                                                           │
│ ─────────    │  页面内容：构建工作台 / 资源中心（自身含分类导航+列表+详情）    │
│ ▸ 评测/质量*  │                                                           │
│ ▸ Console*   │                                                           │
│ ▸ 设置*      │                                                           │
└──────────────┴───────────────────────────────────────────────────────────┘
（* 后续阶段入口，未上线时隐藏或标“规划中”）
```

- **全局导航栏**（持久、可折叠）：只放全局一级目的地，不放任何 Agent 专属链接。
  - 工作区：Agents（列表）
  - 资源中心（分组）：**工具 / 知识库 / MCP 服务器 / 技能 / 长期记忆 五种分类直接作为全局侧栏子项**（`/resources?category=...`），资源页内部不再单独放分类侧栏，释放内容空间；折叠为图标轨时保留各分类字符图标 + tooltip/aria-label。
  - 质量（后续）：评测中心、观测、Console
  - 系统（后续）：设置
  - 底部展示「最近访问的 Agent」快捷入口（localStorage 记录，最多 3 个，最近优先），不是主菜单层级。
- **Agent 上下文栏**（仅 Agent 路由渲染，替换当前混合侧栏里的「当前 Agent」块）：
  - 第一行：返回 Agents 面包屑 + Agent 头像/名称 + 未发布徽标 + 已发布版本 + **Agent 切换器**（可搜索最近 Agent，直接切到另一 Agent 同一 tab）+ 当前页面主操作插槽；
  - 第二行：Agent 专属 Tabs：`构建 Build / 试跑 Playground / 版本 Versions / 评测 Eval`（后续加 部署 / 观测 / 诊断）；
  - 构建工作台内部继续保留现 ctxbar（保存草稿/校验/发布等）或把主操作提升到上下文栏右侧；模块 nav 仍属于工作台内部三栏，不进入全局导航。
- **Agent 详情/概览**：已实现 `/agents/:agentId` 概览页（发布版本/草稿状态/最近版本/快捷操作），Tabs 第一位为「概览」；从 Agents 列表新建/模板创建仍直接进入 `/agents/:agentId/build` 便于开始编排。

### 7.2 路由与切换规则

| 场景 | 行为 |
|---|---|
| `/agents` 列表点击 Agent | 进入 `/agents/:agentId/build`（新建/模板创建）或 `/agents/:agentId` 概览（深链/直接访问）；列表搜索/状态筛选写入 URL，返回时保留筛选与滚动位置（已实现） |
| Agent 上下文栏切换 Agent | 保持当前 tab（build→build / playground→playground），URL 替换 agentId；若目标 Agent 不存在提示错误并留在原页 |
| 点击返回 Agents | 回到 `/`（Agents 列表），读取上次保存的 URL query 与滚动位置，保留之前的筛选/搜索/滚动（已实现） |
| 从 Agent 进入全局资源中心 | 全局侧栏点击资源分类时自动附带 `?category=...&from=agent:agt_xxx`；资源页头部展示「← 返回 Agent」面包屑（已实现） |
| 资源分类切换 | 通过全局侧栏「资源中心」分组下的五种分类直接切换（`?category=`），资源页显示对应列表 + 详情；当前分类在全局侧栏高亮 |
| 无 Agent 上下文访问 `/resources`、`/settings` | 只显示全局侧栏，不渲染 Agent 上下文栏 |
| 深链 `/agents/:id/playground` 刷新 | Agent 详情未加载前展示骨架 + 重试，不跳回 `/`；加载后恢复上下文栏与 tab |
| 移动端/窄屏 (<1024px) | 全局侧栏默认收起为图标轨（可在设置偏好后保持）；Agent Tabs `overflow-x-auto` 横向滚动；资源中心提供移动端横向分类 tabs（已实现） |

### 7.3 布局细节建议

- 全局侧栏：桌面默认展开 208px，可折叠至 56px（icon rail + tooltip），折叠状态持久化到 localStorage；进入 Agent 构建工作台默认 **自动折叠**（把空间让给画布/检查器），用户手动展开后记住偏好（或按页面类型默认值）。
- 资源中心：全局侧栏（含五种资源分类）+ 列表（340px）+ 详情，不再有页面内二级分类栏；进入资源页默认展开（或用户手动折叠为图标轨），内容区更宽。
- Agent 上下文栏高度：第一行 48px（ctxbar），第二行 Tabs 36px；`BuildPage` 现有 56px ctxbar 拆分为「Agent 上下文栏 + 页面动作」避免重复显示返回/名称。
- 样式沿用现有 parlant 浅色 token；Tabs 选中态用主色下划线/浅色底 + `aria-current`；所有菜单项含文本标签（不只 icon）。
- 面包屑/文档标题：`Agents / 客服Agent / 构建`；全局页 `资源中心 / 工具`——已通过 Agent 上下文栏 + 资源页 header + 动态 `document.title` 实现。

### 7.4 不推荐的方案

- ❌ 继续把「当前 Agent」导航放在全局侧栏（现状问题：全局与专属混在一起、切换 Agent 菜单闪动）。
- ❌ 在 Agent 页面里再套一层全局侧栏 + Agent 侧栏 + 资源分类侧栏（三层左栏挤压画布）。
- ❌ 用弹窗/抽屉承载 Agent 主流程导航（破坏深链和浏览器返回语义）。
