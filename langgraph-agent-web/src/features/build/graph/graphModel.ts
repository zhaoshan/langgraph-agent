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

export type NodeKind = 'start' | 'agent' | 'router' | 'human' | 'retrieval' | 'tool' | 'end'

const kindOf = (type: string): NodeKind => {
  if (type === 'router' || type === 'condition') return 'router'
  if (type === 'human' || type === 'handoff') return 'human'
  if (type === 'agent' || type === 'llm') return 'agent'
  if (type === 'retrieval') return 'retrieval'
  if (type === 'tool') return 'tool'
  return 'agent'
}

/** AgentSpec.graph → React Flow nodes/edges（纯函数，便于单测与复用）。 */
export function specToFlow(spec: AgentSpecLike): { nodes: Node[]; edges: Edge[] } {
  const nodes: Node[] = [
    { id: '__start__', type: 'input', position: { x: 0, y: 0 }, data: { label: 'START' } },
  ]
  const edges: Edge[] = []
  const col = (i: number) => ({ x: 260 + (i % 3) * 280, y: Math.floor(i / 3) * 160 })

  spec.graph.nodes.forEach((n, i) => {
    nodes.push({
      id: n.id,
      type: 'default',
      position: col(i),
      data: { label: n.title || n.id, kind: kindOf(n.type) },
    })
  })
  nodes.push({ id: '__end__', type: 'output', position: { x: 260 + 3 * 280, y: 0 }, data: { label: 'END' } })

  edges.push({ id: `e:__start__:${spec.graph.entry}`, source: '__start__', target: spec.graph.entry })

  spec.graph.edges.forEach((e, i) => {
    if (Array.isArray(e.to)) {
      e.to.forEach((branch, j) => {
        edges.push({
          id: `e:${e.from}:${branch.to}:${i}:${j}`,
          source: e.from,
          target: branch.to,
          label: branch.when,
        })
      })
      return
    }
    const target = (typeof e.to === 'string' ? e.to : undefined) ?? e.default
    if (target) {
      edges.push({ id: `e:${e.from}:${target}:${i}`, source: e.from, target, label: e.when })
    }
  })
  return { nodes, edges }
}
