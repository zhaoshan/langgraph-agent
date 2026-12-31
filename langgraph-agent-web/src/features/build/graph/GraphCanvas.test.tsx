import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { GraphCanvas, NODE_KIND_STYLE } from './GraphCanvas'
import { nodeKindOf, specToFlow, type AgentSpecLike } from './graphModel'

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

describe('节点类型配色', () => {
  it('AC-P2-12: human / handoff 等不同节点类型使用独立配色并渲染图例', () => {
    expect(nodeKindOf('human')).toBe('human')
    expect(nodeKindOf('handoff')).toBe('handoff')
    expect(nodeKindOf('condition')).toBe('condition')
    expect(NODE_KIND_STYLE.human.border).not.toBe(NODE_KIND_STYLE.handoff.border)
    const borders = Object.values(NODE_KIND_STYLE).map((s) => s.border)
    expect(new Set(borders).size).toBe(borders.length)

    const spec: AgentSpecLike = {
      graph: {
        entry: 'approval',
        nodes: [
          { id: 'approval', type: 'human', title: '退款审批' },
          { id: 'transfer', type: 'handoff', title: '转人工' },
        ],
        edges: [],
      },
    }
    render(<GraphCanvas spec={spec} />)
    expect(screen.getByTestId('graph-legend')).toHaveTextContent('人工审批')
    expect(screen.getByTestId('graph-legend')).toHaveTextContent('转人工')
  })
})
