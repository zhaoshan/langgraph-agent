# langgraph-agent-web（统一前端，:5174）

> 阶段 0 骨架：Vite + React 19 + TS + Tailwind v4 + zustand + react-router + **@xyflow/react（React Flow）**。
> 当前页面：`/`（GraphCanvas Spike）——验证 `AgentSpec.graph → React Flow` 转换与渲染。

## 运行

```bash
npm install
npm run dev      # http://127.0.0.1:5174（/api 代理到 127.0.0.1:8082）
npm test         # vitest run
npm run build    # tsc -b && vite build
npm run lint     # oxlint
```

## 目录

```
src/
├── app/                    # 路由/布局（阶段 2）
├── shared/api/client.ts    # 唯一 fetch 封装（阶段 2 补 Bearer/problem+json）
├── features/build/graph/   # GraphCanvas（React Flow）+ graphModel.specToFlow + 测试
└── test/setup.ts           # Vitest + jsdom + React Flow 最小桩
```
