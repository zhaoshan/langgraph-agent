import { GraphCanvas } from './GraphCanvas'
import type { AgentSpecLike } from './graphModel'

const DEMO_SPEC: AgentSpecLike = {
  graph: {
    entry: 'load_context',
    nodes: [
      { id: 'load_context', type: 'llm', title: '加载客户画像' },
      { id: 'intent_router', type: 'router', title: '意图路由' },
      { id: 'knowledge_agent', type: 'agent', title: '知识问答 Agent' },
      { id: 'account_agent', type: 'agent', title: '账户/退款 Agent' },
      { id: 'retrieval', type: 'retrieval', title: '知识库检索' },
      { id: 'approval', type: 'human', title: '退款审批' },
      { id: 'transfer', type: 'handoff', title: '转人工' },
      { id: 'finish', type: 'end', title: '结束' },
    ],
    edges: [
      { from: 'load_context', to: 'intent_router' },
      { from: 'intent_router', to: [{ when: 'account', to: 'account_agent' }, { when: 'knowledge', to: 'retrieval' }] },
      { from: 'retrieval', to: 'knowledge_agent' },
      { from: 'knowledge_agent', to: 'finish' },
      { from: 'account_agent', to: 'approval' },
      { from: 'approval', to: 'finish' },
      { from: 'transfer', to: 'finish' },
    ],
  },
}

export function GraphCanvasPage() {
  return (
    <main className="mx-auto flex max-w-6xl flex-col gap-4 p-6">
      <header>
        <h1 className="text-[18px] font-semibold">Agent 图编排 · React Flow Spike</h1>
        <p className="text-[13px] text-[var(--ink-2)]">
          阶段 0 验证：AgentSpec.graph → React Flow 节点/边渲染（条件边标签、缩略图、控制条）。
        </p>
      </header>
      <GraphCanvas spec={DEMO_SPEC} />
    </main>
  )
}
