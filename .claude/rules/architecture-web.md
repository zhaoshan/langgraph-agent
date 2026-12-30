---
paths:
  - "langgraph-agent-web/**"
---
# langgraph-agent-web 架构与约束（统一前端，Vite + React 19 + TS + Tailwind v4）

> 前端采用 **feature-sliced（对应后端 bounded context）**，层间依赖单向：`app → features → shared`；feature 之间禁止深引，只允许 `shared` 或 `features/<x>/index.ts` 公开 API。

## 1. 目录结构（新增能力必须落位）

```
langgraph-agent-web/src/
├── main.tsx               # 入口
├── app/                   # 路由、Provider、AppLayout、错误边界、全局样式
├── shared/
│   ├── api/client.ts      # 唯一 fetch 封装（BASE、Bearer、401 刷新、problem+json 解析、request_id）
│   ├── api/types.ts       # 跨 feature 通用 DTO（与 OpenAPI/后端同步）
│   ├── api/sse.ts         # SSE/EventSource 封装（Last-Event-ID 重连、事件信封解析）
│   ├── ui/                # 通用组件（Button/Dialog/Table/Toast/Icons…）
│   ├── hooks/ utils/      # 纯 hooks、纯函数
│   └── test/              # Vitest setup
├── features/
│   ├── agents/            # Agent 列表/首页
│   ├── build/             # 构建工作台（Basics/Prompt/GraphCanvas/State/Rules/Tools/Retrieval/Middleware/Memory/Hitl/Subagents/Playground）
│   ├── versions/          # 版本/发布/差异
│   ├── simulate/          # 试跑 Playground（状态检查器、时间旅行、interrupt 表单）
│   ├── autosim/ eval/     # 自动仿真、评测中心
│   ├── deploy/            # Widget/Cron/Webhook/MCP/A2A
│   ├── skills/            # 技能市场
│   ├── observability/     # trace/run 时间线/artifact
│   ├── console/           # 审批中心 + 人工坐席台
│   └── settings/          # 平台设置/IAM
│   └── <feature>/
│       ├── index.ts       # 对外公开（页面/组件/hooks）
│       ├── api.ts         # 本 feature 的 API 调用（只经 shared/api/client）
│       ├── model/         # zustand store / 纯状态逻辑
│       ├── components/    # feature 私有组件
│       └── pages/         # 路由页面
```

## 2. 分层与边界

- **所有后端请求走 `shared/api/client.ts`**（统一 BASE、Bearer、401 静默刷新、RFC 9457 `problem+json` 解析、错误信息可读化）；页面/组件禁止散落 `fetch('/api/...')`（SSE/下载 helper 除外，也必须走 `shared/api`）。
- API 类型集中在 `shared/api/types.ts` 与 feature 的 `api.ts`；与后端 OpenAPI/schema 同步，新增字段保持可选/默认以兼容旧响应。
- **SSE**：只用 `shared/api/sse.ts`；解析统一信封 `{seq, ts, run_id, thread_id, type, data}`；断线使用 `Last-Event-ID` 重连；`EventSource`/定时器必须 effect cleanup 关闭；`message.delta` 需 flush/节流渲染。
- 配置驱动页面：草稿编辑走 draft 槽（`?version=draft` 回落 published）；不绕过 server 直连 runtime；`/api` 走同源代理。
- 平台级页面（`/console`）在 `AppLayout` 外、无当前 Agent 上下文；Agent 工作台页面在 `AppLayout` 内并可折叠侧栏；刷新必须保持当前 Agent（列表未返回前不跳 `/`）。
- 样式：语义 CSS 变量（`--bg/--surface/--line/--ink/--ink-2/--muted/--primary...`）；字号统一档位 11/12/13/14/15/16px；控件高度 h-7~h-9；禁止裸 hex 色（状态色除外）、禁止未加载字体声明。
- 长文本 `min-w-0 flex-1 truncate`，徽标 `flex-none whitespace-nowrap`；hover-only 操作必须可键盘/触屏可达；危险操作确认对话框。
- 画布（React Flow）：节点/边数据模型在 `features/build/model/graph.ts`（纯函数可测）；布局与后端 `graph_layouts` 同步；校验错误定位到节点/字段。

## 3. 契约与兼容

- 新路由必须同步 `app/router.tsx` 与侧栏/首页入口；SPA 生产部署 history fallback（刷新 `/agents/:id/build` 不能 404）。
- query 中文用 `URLSearchParams`/`encodeURIComponent`；时间以 UTC 数据展示为本地时间；空/加载/错误/重试恢复状态必须实现。
- 错误展示：解析 problem+json 的 `title/detail/code` 与字段级 `errors[]`；5xx 带 `request_id` 便于排障；不得展示堆栈。
- SSE 事件新增类型必须：更新 `shared/api/sse.ts` 的类型目录、对应页面处理、Web 测试 + server 事件文档。
- 删除/危险操作需确认对话框；消息发送用乐观更新 + pending 认领去重（SSE 先到/后到均不双显）。

## 4. 禁止规则

- 禁止直连 runtime/写死 `localhost:8081`；禁止在组件中保存密钥/凭据；禁止 `dangerouslySetInnerHTML`/`innerHTML` 写不可信内容/`eval`/`new Function`。
- 禁止 `any` 滥用、未清理的 EventSource/setInterval/异步 setState 泄漏、无 try/catch 的 localStorage。
- 禁止 feature 之间深层 import（只能 `features/x` 的 `index.ts`）；禁止跨 feature 直接读写对方 store。
- 禁止新增页面/组件不带类型定义与测试（见 `testing.md`）；禁止破坏现有路由刷新/深链。
- 大改动后必须执行：`cd langgraph-agent-web && ./node_modules/.bin/tsc -b --pretty false && npm run build`。
