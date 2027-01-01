import type { AgentSpecDoc, SpecEdge } from '../../../shared/api/types'
import { DEFAULT_FLOW_EDGE_TYPE, normalizeFlowEdgeType } from './graphModel'

/** 以下均为「原地修改 draft spec」的纯领域操作，供工作台 update(mutator) 使用。 */

function ensureGraph(spec: AgentSpecDoc) {
  spec.graph = spec.graph ?? { entry: '', nodes: [], edges: [] }
  spec.graph.nodes = spec.graph.nodes ?? []
  spec.graph.edges = spec.graph.edges ?? []
  return spec.graph
}

export function setEntryNode(spec: AgentSpecDoc, nodeId: string): void {
  const graph = ensureGraph(spec)
  if (!nodeId || !graph.nodes?.some((n) => n.id === nodeId)) return
  graph.entry = nodeId
}

export function nodeExists(spec: AgentSpecDoc, nodeId: string): boolean {
  return Boolean(spec.graph?.nodes?.some((n) => n.id === nodeId))
}

export function addNormalEdge(spec: AgentSpecDoc, from: string, to: string): boolean {
  if (!from || !to || from === to) return false
  if (!nodeExists(spec, from) || !nodeExists(spec, to)) return false
  const graph = ensureGraph(spec)
  const edges = graph.edges ?? []
  const dup = edges.some((e) => e.from === from && e.to === to && !e.when)
  if (dup) return false
  edges.push({ from, to })
  graph.edges = edges
  return true
}

/** branchIndex=null 表示普通边；否则为 to 分支数组下标。 */
export function removeEdgeAt(spec: AgentSpecDoc, edgeIndex: number, branchIndex: number | null): void {
  const graph = ensureGraph(spec)
  const edges = graph.edges ?? []
  const edge = edges[edgeIndex]
  if (!edge) return
  if (branchIndex !== null && Array.isArray(edge.to)) {
    const kept = edge.to.filter((_, idx) => idx !== branchIndex)
    if (kept.length) edges[edgeIndex] = { ...edge, to: kept }
    else edges.splice(edgeIndex, 1)
  } else {
    edges.splice(edgeIndex, 1)
  }
  graph.edges = edges
}

export function updateEdgeWhen(spec: AgentSpecDoc, edgeIndex: number, branchIndex: number | null, when: string): void {
  const graph = ensureGraph(spec)
  const edges = graph.edges ?? []
  const edge = edges[edgeIndex]
  if (!edge) return
  if (branchIndex !== null && Array.isArray(edge.to)) {
    const branches = edge.to.map((b, idx) => (idx === branchIndex ? { ...b, when } : b))
    edges[edgeIndex] = { ...edge, to: branches }
  } else {
    edges[edgeIndex] = { ...edge, when }
  }
  graph.edges = edges
}

export function setEdgeDefault(spec: AgentSpecDoc, edgeIndex: number, target: string): void {
  const graph = ensureGraph(spec)
  const edges = graph.edges ?? []
  const edge = edges[edgeIndex]
  if (!edge) return
  const next: SpecEdge = { ...edge }
  if (target) next.default = target
  else delete next.default
  edges[edgeIndex] = next
  graph.edges = edges
}

export function removeNodeById(spec: AgentSpecDoc, nodeId: string): void {
  const graph = ensureGraph(spec)
  graph.nodes = (graph.nodes ?? []).filter((n) => n.id !== nodeId)
  graph.edges = (graph.edges ?? [])
    .filter((e) => e.from !== nodeId)
    .map((e) => {
      if (typeof e.to === 'string') return e.to === nodeId ? null : e
      if (Array.isArray(e.to)) {
        const kept = e.to.filter((b) => b.to !== nodeId)
        return kept.length ? { ...e, to: kept } : null
      }
      return e
    })
    .filter((e): e is SpecEdge => e !== null)
    .map((e) => (e.default === nodeId ? { ...e, default: undefined } : e))
  if (graph.entry === nodeId) graph.entry = graph.nodes[0]?.id ?? ''
}


/** 更新条件分支/普通边目标节点（isDefault 时更新 default）。 */
export function updateEdgeTarget(
  spec: AgentSpecDoc,
  edgeIndex: number,
  branchIndex: number | null,
  target: string,
  isDefault = false,
): void {
  const graph = ensureGraph(spec)
  const edge = graph.edges?.[edgeIndex]
  if (!edge || !target) return
  if (isDefault) {
    edge.default = target
    return
  }
  if (branchIndex !== null && Array.isArray(edge.to)) {
    edge.to = edge.to.map((b, idx) => (idx === branchIndex ? { ...b, to: target } : b))
  } else {
    edge.to = target
  }
}

/** 更新边的起点（条件分支共享同一条 edge，改 from 会影响该 edge 的所有分支）。 */
export function updateEdgeSource(spec: AgentSpecDoc, edgeIndex: number, source: string): void {
  const graph = ensureGraph(spec)
  const edge = graph.edges?.[edgeIndex]
  if (!edge || !source || !nodeExists(spec, source)) return
  edge.from = source
}

/** 更新线条显示类型（bezier 为默认；smoothstep / straight / step）。 */
export function updateEdgeType(spec: AgentSpecDoc, edgeIndex: number, type: string): void {
  const graph = ensureGraph(spec)
  const edge = graph.edges?.[edgeIndex]
  if (!edge) return
  const normalized = normalizeFlowEdgeType(type)
  if (normalized === DEFAULT_FLOW_EDGE_TYPE) delete edge.type
  else edge.type = normalized
}

/** 更新 START → entry 入口边的线条显示类型。 */
export function updateEntryEdgeType(spec: AgentSpecDoc, type: string): void {
  const graph = ensureGraph(spec)
  const normalized = normalizeFlowEdgeType(type)
  if (normalized === DEFAULT_FLOW_EDGE_TYPE) delete graph.entry_edge_type
  else graph.entry_edge_type = normalized
}

/** 拖拽连线端点重连：更新 source/target。 */
export function reconnectEdge(
  spec: AgentSpecDoc,
  edgeIndex: number,
  branchIndex: number | null,
  source: string,
  target: string,
  isDefault = false,
): boolean {
  if (!source || !target || source === target) return false
  if (!nodeExists(spec, source) || !nodeExists(spec, target)) return false
  updateEdgeSource(spec, edgeIndex, source)
  updateEdgeTarget(spec, edgeIndex, branchIndex, target, isDefault)
  return true
}
