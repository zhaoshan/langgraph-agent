// AC-P2-13：图编排节点位置通过 graph_layouts API 加载与持久化
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { useState } from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { AgentSpecDoc } from '../../../shared/api/types'
import { installFetch } from '../../../test/mockApi'

const canvasState: { positions: Record<string, { x: number; y: number }>; drag?: (id: string, pos: { x: number; y: number }) => void } = { positions: {} }

vi.mock('../graph/GraphCanvas', () => {
  const style = { border: '#000', bg: '#fff', color: '#000', label: 'x' }
  return {
    NODE_KIND_STYLE: new Proxy({}, { get: () => style }),
    GraphCanvas: (props: { positions?: Record<string, { x: number; y: number }>; onNodeDragStop?: (id: string, pos: { x: number; y: number }) => void }) => {
      canvasState.positions = props.positions ?? {}
      canvasState.drag = props.onNodeDragStop
      return (
        <div data-testid="mock-canvas">
          <pre data-testid="mock-positions">{JSON.stringify(props.positions ?? {})}</pre>
          <button data-testid="mock-drag" onClick={() => props.onNodeDragStop?.('start_node', { x: 111, y: 222 })}>drag</button>
        </div>
      )
    },
  }
})

import GraphModule from './GraphModule'

const SPEC: AgentSpecDoc = {
  schema_version: '1.0',
  agent: { id: 'agt_test', name: '测试' },
  models: { default: { provider: 'deepseek', name: 'deepseek-flash', base_url: 'https://api.deepseek.com', secret_ref: 'env:LLM_DEEPSEEK_API_KEY' } },
  prompts: {},
  state: { channels: [] },
  graph: {
    entry: 'start_node',
    nodes: [
      { id: 'start_node', type: 'template', title: '开始' },
      { id: 'intent_router', type: 'router', title: '路由' },
    ],
    edges: [{ from: 'start_node', to: 'intent_router' }],
  },
  tools: [],
  runtime: {},
}

function Harness() {
  const [spec, setSpec] = useState<AgentSpecDoc>(SPEC)
  return (
    <GraphModule
      agentId="agt_test"
      spec={spec}
      update={(mutator) => {
        setSpec((prev) => {
          const next = structuredClone(prev)
          mutator(next)
          return next
        })
      }}
    />
  )
}

describe('GraphModule 布局持久化', () => {
  beforeEach(() => {
    canvasState.positions = {}
    canvasState.drag = undefined
  })

  it('AC-P2-13: 加载已保存的布局，并在节点拖动后通过 layout API 保存', async () => {
    const { calls } = installFetch([
      { method: 'GET', match: '/platform/models', handler: () => ({ body: { models: [] } }) },
      {
        method: 'GET',
        match: '/agents/agt_test/layout/main',
        handler: () => ({ body: { layout: { positions: { start_node: { x: 320, y: 180 }, stale_node: { x: 1, y: 2 } } }, updated_at: 't' } }),
      },
      {
        method: 'PUT',
        match: '/agents/agt_test/layout/main',
        handler: (_url, init) => ({ body: { layout: JSON.parse(String(init?.body ?? '{}')).layout, updated_at: 't2' } }),
      },
    ])
    render(<Harness />)
    await waitFor(() => expect(screen.getByTestId('mock-positions')).toHaveTextContent('"start_node":{"x":320,"y":180}'))
    expect(screen.getByTestId('layout-status')).toHaveTextContent('布局已保存')

    fireEvent.click(screen.getByTestId('mock-drag'))
    await waitFor(() => {
      const put = calls.find((c) => c.method === 'PUT')
      expect(put?.body).toEqual({ layout: { positions: { start_node: { x: 111, y: 222 }, stale_node: { x: 1, y: 2 } } } })
    })
    await waitFor(() => expect(screen.getByTestId('layout-status')).toHaveTextContent('布局已保存'))

    // 连续拖动：保存顺序串行，最终位置为最后一次拖动结果
    fireEvent.click(screen.getByTestId('mock-drag'))
    await waitFor(() => expect(calls.filter((c) => c.method === 'PUT').length).toBeGreaterThanOrEqual(2))
    expect(canvasState.positions.start_node).toEqual({ x: 111, y: 222 })
  })
})
