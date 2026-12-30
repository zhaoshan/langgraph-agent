import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { GraphCanvas } from './GraphCanvas'
import { specToFlow, type AgentSpecLike } from './graphModel'

const SPEC: AgentSpecLike = {
  graph: {
    entry: 'load_context',
    nodes: [
      { id: 'load_context', type: 'llm', title: '加载客户画像' },
      { id: 'intent_router', type: 'router', title: '意图路由' },
      { id: 'approval', type: 'human', title: '退款审批' },
      { id: 'finish', type: 'end', title: '结束' },
    ],
    edges: [
      { from: 'load_context', to: 'intent_router' },
      { from: 'intent_router', to: [{ when: 'account', to: 'approval' }, { when: 'knowledge', to: 'finish' }] },
      { from: 'approval', to: 'finish' },
    ],
  },
}

describe('graphModel.specToFlow', () => {
  it('AC-P0-06: 将 AgentSpec 节点/边/条件分支转换为 React Flow 元素', () => {
    const { nodes, edges } = specToFlow(SPEC)
    expect(nodes.map((n) => n.id)).toEqual([
      '__start__',
      'load_context',
      'intent_router',
      'approval',
      'finish',
      '__end__',
    ])
    expect(edges).toHaveLength(5)
    const branch = edges.filter((e) => e.source === 'intent_router')
    expect(branch.map((e) => e.target)).toEqual(['approval', 'finish'])
    expect(branch.map((e) => e.label)).toEqual(['account', 'knowledge'])
  })
})

describe('GraphCanvas', () => {
  it('AC-P0-06: 渲染画布容器与 React Flow 控件', () => {
    render(<GraphCanvas spec={SPEC} />)
    expect(screen.getByTestId('graph-canvas')).toBeInTheDocument()
  })
})
