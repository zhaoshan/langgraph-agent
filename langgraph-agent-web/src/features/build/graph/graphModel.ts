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
  /** 线条类型（bezier 为默认） */
  type?: string
}

export type AgentSpecLike = {
  graph: {
    entry: string
    entry_edge_type?: string
    nodes: AgentSpecNode[]
    edges: AgentSpecEdge[]
  }
}

export type FlowEdgeType = 'bezier' | 'smoothstep' | 'straight' | 'step'
export const DEFAULT_FLOW_EDGE_TYPE: FlowEdgeType = 'bezier'

export function normalizeFlowEdgeType(type?: string | null): FlowEdgeType {
  if (type === 'smoothstep' || type === 'straight' || type === 'step') return type
  return DEFAULT_FLOW_EDGE_TYPE
}

export const REACT_FLOW_EDGE_TYPE: Record<FlowEdgeType, string> = {
  bezier: 'default',
  smoothstep: 'smoothstep',
  straight: 'straight',
  step: 'step',
}

export const HANDLE_IDS = ['h-top', 'h-right', 'h-bottom', 'h-left'] as const
export type HandleId = (typeof HANDLE_IDS)[number]
export const DEFAULT_SOURCE_HANDLE: HandleId = 'h-bottom'
export const DEFAULT_TARGET_HANDLE: HandleId = 'h-top'
export const ENTRY_EDGE_HANDLE_KEY = '__entry__'

export function normalizeHandleId(value: unknown): HandleId | undefined {
  return typeof value === 'string' && (HANDLE_IDS as readonly string[]).includes(value) ? (value as HandleId) : undefined
}

export interface EdgeHandleSelection {
  sourceHandle?: string
  targetHandle?: string
}
export type EdgeHandleMap = Record<string, EdgeHandleSelection>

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

  if (spec.graph.entry) {
    edges.push({
      id: `e:__start__:${spec.graph.entry}`,
      source: '__start__',
      target: spec.graph.entry,
      data: { flowType: normalizeFlowEdgeType(spec.graph.entry_edge_type) },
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
          data: { flowType: normalizeFlowEdgeType(e.type) },
        })
      })
    } else if (typeof e.to === 'string' && e.to) {
      edges.push({
        id: `ge:${i}:s`,
        source: e.from,
        target: e.to,
        label: e.when,
        data: { flowType: normalizeFlowEdgeType(e.type) },
      })
    }
    if (e.default) {
      edges.push({
        id: `ge:${i}:b:default`,
        source: e.from,
        target: e.default,
        label: 'default',
        animated: false,
        data: { flowType: normalizeFlowEdgeType(e.type) },
      })
    }
  })
  return { nodes, edges }
}
