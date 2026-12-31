import type { Edge, Node } from '@xyflow/react'

export type AgentSpecNode = {
  id: string
  type: string
  title?: string
  description?: string
}

export type AgentSpecBranch = { when?: string; to: string }

export type AgentSpecEdge = {
  from: string
  /** 条件分支数组（{when,to}）或普通目标节点 */
  to?: string | AgentSpecBranch[]
  when?: string
  default?: string
}

export type AgentSpecLike = {
  graph: {
    entry: string
    nodes: AgentSpecNode[]
    edges: AgentSpecEdge[]
  }
}

export type NodeKind =
  | 'start'
  | 'agent'
  | 'llm'
  | 'router'
  | 'condition'
  | 'human'
  | 'handoff'
  | 'tool'
  | 'template'
  | 'retrieval'
  | 'subgraph'
  | 'deep_agent'
  | 'end'

const NODE_KINDS: ReadonlySet<string> = new Set([
  'agent',
  'llm',
  'router',
  'condition',
  'human',
  'handoff',
  'tool',
  'template',
  'retrieval',
  'subgraph',
  'deep_agent',
  'end',
])

/** 节点 type → 展示种类（每种节点类型独立配色，不再把 handoff 合并到 human）。 */
export const nodeKindOf = (type: string): NodeKind => (NODE_KINDS.has(type) ? (type as NodeKind) : 'agent')

/** AgentSpec.graph → React Flow nodes/edges（纯函数，便于单测与复用）。 */
export interface FlowEdgeRef {
  edgeIndex: number
  branchIndex: number | null
  isDefault?: boolean
}

/** 从 React Flow edge id 反解出 spec.graph.edges 的下标（branchIndex=null 为普通边/默认分支）。 */
export function parseFlowEdgeId(id: string): FlowEdgeRef | null {
  const m = id.match(/^ge:(\d+):(s|b:(\d+)|b:default)$/)
  if (!m) return null
  if (m[2] === 'b:default') return { edgeIndex: Number(m[1]), branchIndex: null, isDefault: true }
  return { edgeIndex: Number(m[1]), branchIndex: m[2] === 's' ? null : Number(m[3]) }
}

export function isEntryEdgeId(id: string): boolean {
  return id.startsWith('e:__start__:')
}

export function entryEdgeSource(id: string): string {
  return id.split(':')[2] ?? ''
}

export function specToFlow(spec: AgentSpecLike): { nodes: Node[]; edges: Edge[] } {
  const nodes: Node[] = [
    { id: '__start__', type: 'input', position: { x: 0, y: 0 }, data: { label: 'START', kind: 'start' } },
  ]
  const edges: Edge[] = []
  const col = (i: number) => ({ x: 260 + (i % 3) * 280, y: Math.floor(i / 3) * 160 })

  spec.graph.nodes.forEach((n, i) => {
    nodes.push({
      id: n.id,
      type: 'default',
      position: col(i),
      data: { label: n.title || n.id, kind: nodeKindOf(n.type) },
    })
  })
  nodes.push({ id: '__end__', type: 'output', position: { x: 260 + 3 * 280, y: 0 }, data: { label: 'END', kind: 'end' } })

  if (spec.graph.entry) {
    edges.push({
      id: `e:__start__:${spec.graph.entry}`,
      source: '__start__',
      target: spec.graph.entry,
      data: { flowType: 'smoothstep' },
    })
  }

  spec.graph.edges.forEach((e, i) => {
    if (Array.isArray(e.to)) {
      e.to.forEach((branch, j) => {
        edges.push({
          id: `ge:${i}:b:${j}`,
          source: e.from,
          target: branch.to,
          label: branch.when,
          data: { flowType: (e as { type?: string }).type || 'smoothstep' },
        })
      })
    } else if (typeof e.to === 'string' && e.to) {
      edges.push({
        id: `ge:${i}:s`,
        source: e.from,
        target: e.to,
        label: e.when,
        data: { flowType: (e as { type?: string }).type || 'smoothstep' },
      })
    }
    if (e.default) {
      edges.push({
        id: `ge:${i}:b:default`,
        source: e.from,
        target: e.default,
        label: 'default',
        animated: false,
        data: { flowType: (e as { type?: string }).type || 'smoothstep' },
      })
    }
  })
  return { nodes, edges }
}
