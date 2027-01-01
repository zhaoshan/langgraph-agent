// AC-P2-13：图编排节点位置通过 graph_layouts API 加载与持久化
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { useState } from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { AgentSpecDoc } from '../../../shared/api/types'
import { installFetch } from '../../../test/mockApi'

const canvasState: {
  positions: Record<string, { x: number; y: number }>
  edgeHandles?: Record<string, { sourceHandle?: string; targetHandle?: string }>
  spec?: { graph?: { entry_edge_type?: string; edges?: Array<{ type?: string }> } }
  drag?: (id: string, pos: { x: number; y: number }) => void
  reconnect?: (edgeId: string, source: string, target: string, sourceHandle?: string, targetHandle?: string) => void
} = { positions: {} }

vi.mock('../graph/GraphCanvas', () => {
  const style = { border: '#000', bg: '#fff', color: '#000', label: 'x' }
  return {
    NODE_KIND_STYLE: new Proxy({}, { get: () => style }),
    GraphCanvas: (props: {
      spec?: { graph?: { entry_edge_type?: string; edges?: Array<{ type?: string }> } }
      positions?: Record<string, { x: number; y: number }>
      edgeHandles?: Record<string, { sourceHandle?: string; targetHandle?: string }>
      onNodeDragStop?: (id: string, pos: { x: number; y: number }) => void
      onSelectNode?: (id: string) => void
      onSelectEdge?: (id: string) => void
      onReconnect?: (edgeId: string, source: string, target: string, sourceHandle?: string, targetHandle?: string) => void
    }) => {
      canvasState.positions = props.positions ?? {}
      canvasState.edgeHandles = props.edgeHandles
      canvasState.spec = props.spec
      canvasState.drag = props.onNodeDragStop
      canvasState.reconnect = props.onReconnect
      return (
        <div data-testid="mock-canvas">
          <pre data-testid="mock-positions">{JSON.stringify(props.positions ?? {})}</pre>
          <button data-testid="mock-drag" onClick={() => props.onNodeDragStop?.('start_node', { x: 111, y: 222 })}>drag</button>
          <button data-testid="mock-select-start" onClick={() => props.onSelectNode?.('__start__')}>select-start</button>
          <button data-testid="mock-select-edge" onClick={() => props.onSelectEdge?.('ge:0:s')}>select-edge</button>
          <button data-testid="mock-select-entry-edge" onClick={() => props.onSelectEdge?.('e:__start__:start_node')}>select-entry-edge</button>
          <button data-testid="mock-reconnect-edge" onClick={() => props.onReconnect?.('ge:0:s', 'start_node', 'intent_router', 'h-right', 'h-left')}>reconnect</button>
          <button data-testid="mock-reconnect-entry" onClick={() => props.onReconnect?.('e:__start__:start_node', '__start__', 'start_node', 'h-right', 'h-left')}>reconnect-entry</button>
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
    canvasState.edgeHandles = undefined
    canvasState.spec = undefined
    canvasState.drag = undefined
    canvasState.reconnect = undefined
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


describe('GraphModule START 与边属性（AC-P2-14）', () => {
  beforeEach(() => {
    canvasState.positions = {}
    canvasState.edgeHandles = undefined
    canvasState.spec = undefined
    canvasState.drag = undefined
    canvasState.reconnect = undefined
  })

  it('AC-P2-14: START 可选中、可拖动保存、可重置位置；边可修改线条类型与目标节点', async () => {
    const { calls } = installFetch([
      { method: 'GET', match: '/platform/models', handler: () => ({ body: { models: [] } }) },
      { method: 'GET', match: '/agents/agt_test/layout/main', handler: () => ({ body: { layout: { positions: { __start__: { x: 10, y: 20 } } } } }) },
      { method: 'PUT', match: '/agents/agt_test/layout/main', handler: (_url, init) => ({ body: { layout: JSON.parse(String(init?.body ?? '{}')).layout } }) },
    ])
    render(<Harness />)
    await waitFor(() => expect(screen.getByTestId('mock-positions')).toHaveTextContent('__start__'))

    // 选中 START 显示虚拟节点检查器与入口设置，重置位置
    fireEvent.click(screen.getByTestId('mock-select-start'))
    expect(await screen.findByTestId('pseudo-node-inspector')).toBeInTheDocument()
    expect(screen.getByTestId('pseudo-entry-target')).toBeInTheDocument()
    fireEvent.click(screen.getByTestId('reset-pseudo-position'))
    await waitFor(() => {
      const puts = calls.filter((c) => c.method === 'PUT')
      const last = JSON.parse(JSON.stringify(puts[puts.length - 1]?.body)) as { layout: { positions: Record<string, unknown> } }
      expect(last.layout.positions.__start__).toBeUndefined()
    })

    // 选中边：可修改线条类型与目标节点
    fireEvent.click(screen.getByTestId('mock-select-edge'))
    const typeSelect = await screen.findByTestId('edge-type')
    fireEvent.change(typeSelect, { target: { value: 'straight' } })
    await waitFor(() => {
      // 通过重新渲染的 GraphModule 读取 store 不可行（Harness 内部 state），改为断言 UI 值保留
      expect((screen.getByTestId('edge-type') as HTMLSelectElement).value).toBe('straight')
    })
    // 线条类型必须传递到画布 spec（修复修改类型后画布不变的问题）
    expect(canvasState.spec?.graph?.edges?.[0]?.type).toBe('straight')
    const targetSelect = screen.getByTestId('edge-target') as HTMLSelectElement
    expect(targetSelect.value).toBe('intent_router')
    fireEvent.change(targetSelect, { target: { value: 'start_node' } })
    await waitFor(() => expect((screen.getByTestId('edge-target') as HTMLSelectElement).value).toBe('start_node'))

    // 拖拽重连：连接点位置写入 graph_layouts（source=右侧中点，target=左侧中点）
    fireEvent.click(screen.getByTestId('mock-reconnect-edge'))
    await waitFor(() => {
      const puts = calls.filter((c) => c.method === 'PUT')
      expect(puts[puts.length - 1]?.body).toMatchObject({
        layout: { edgeHandles: { 'ge:0:s': { sourceHandle: 'h-right', targetHandle: 'h-left' } } },
      })
    })
    expect(canvasState.edgeHandles?.['ge:0:s']).toEqual({ sourceHandle: 'h-right', targetHandle: 'h-left' })

    // START → 入口节点的连接线也支持调整线型
    fireEvent.click(screen.getByTestId('mock-select-entry-edge'))
    const entryType = await screen.findByTestId('entry-edge-type')
    fireEvent.change(entryType, { target: { value: 'smoothstep' } })
    await waitFor(() => expect(canvasState.spec?.graph?.entry_edge_type).toBe('smoothstep'))
    expect(canvasState.spec?.graph?.edges?.[0]?.type).toBe('straight')

    // 入口边拖动端点换到其他连接点：位置写入 __entry__ 键
    fireEvent.click(screen.getByTestId('mock-reconnect-entry'))
    await waitFor(() => {
      const puts = calls.filter((c) => c.method === 'PUT')
      expect(puts[puts.length - 1]?.body).toMatchObject({
        layout: { edgeHandles: { __entry__: { sourceHandle: 'h-right', targetHandle: 'h-left' } } },
      })
    })
  })

  it('AC-P2-14: 加载布局时恢复已保存的边连接点位置', async () => {
    installFetch([
      { method: 'GET', match: '/platform/models', handler: () => ({ body: { models: [] } }) },
      {
        method: 'GET',
        match: '/agents/agt_test/layout/main',
        handler: () => ({
          body: {
            layout: {
              positions: { start_node: { x: 10, y: 20 } },
              edgeHandles: { 'ge:0:s': { sourceHandle: 'h-left', targetHandle: 'h-bottom' } },
            },
          },
        }),
      },
    ])
    render(<Harness />)
    await waitFor(() => expect(canvasState.edgeHandles?.['ge:0:s']).toEqual({ sourceHandle: 'h-left', targetHandle: 'h-bottom' }))
    expect(screen.getByTestId('mock-positions')).toHaveTextContent('"start_node":{"x":10,"y":20}')
  })
})
