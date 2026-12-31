import {
  Background,
  ConnectionLineType,
  Controls,
  MiniMap,
  Panel,
  ReactFlow,
  useEdgesState,
  useNodesState,
  type Connection,
  type Edge,
  type Node,
} from '@xyflow/react'
import { useEffect, useMemo } from 'react'

import { specToFlow, type AgentSpecLike, type NodeKind } from './graphModel'

export interface NodeKindStyle {
  border: string
  bg: string
  color: string
  label: string
}

/** 每种节点类型独立配色（含 human / handoff / router / condition 等）。 */
export const NODE_KIND_STYLE: Record<NodeKind, NodeKindStyle> = {
  start: { border: '#94a3b8', bg: '#f8fafc', color: '#64748b', label: 'START' },
  end: { border: '#64748b', bg: '#f1f5f9', color: '#475569', label: '结束' },
  agent: { border: '#818cf8', bg: '#eef2ff', color: '#4338ca', label: 'Agent' },
  llm: { border: '#60a5fa', bg: '#eff6ff', color: '#1d4ed8', label: 'LLM' },
  router: { border: '#fbbf24', bg: '#fffbeb', color: '#b45309', label: 'Router' },
  condition: { border: '#fb923c', bg: '#fff7ed', color: '#c2410c', label: '条件' },
  human: { border: '#fb7185', bg: '#fff1f2', color: '#be123c', label: '人工审批' },
  handoff: { border: '#c084fc', bg: '#faf5ff', color: '#7e22ce', label: '转人工' },
  tool: { border: '#2dd4bf', bg: '#f0fdfa', color: '#0f766e', label: '工具' },
  template: { border: '#a8a29e', bg: '#fafaf9', color: '#57534e', label: '模板' },
  retrieval: { border: '#34d399', bg: '#ecfdf5', color: '#047857', label: '检索' },
  subgraph: { border: '#e879f9', bg: '#fdf4ff', color: '#a21caf', label: '子图' },
  deep_agent: { border: '#0ea5e9', bg: '#f0f9ff', color: '#0369a1', label: 'Deep Agent' },
}

export interface GraphCanvasProps {
  spec: AgentSpecLike
  selectedNodeId?: string
  selectedEdgeId?: string
  positions?: Record<string, { x: number; y: number }>
  onSelectNode?: (nodeId: string) => void
  onSelectEdge?: (edgeId: string) => void
  onConnect?: (source: string, target: string) => void
  onNodeDragStop?: (nodeId: string, position: { x: number; y: number }) => void
  onReconnect?: (edgeId: string, source: string, target: string) => void
}

export function GraphCanvas({
  spec,
  selectedNodeId,
  selectedEdgeId,
  positions,
  onSelectNode,
  onSelectEdge,
  onConnect,
  onNodeDragStop,
  onReconnect,
}: GraphCanvasProps) {
  const base = useMemo(() => specToFlow(spec), [spec])
  const entryId = spec.graph.entry

  const builtNodes = useMemo<Node[]>(
    () =>
      base.nodes.map((n) => {
        const kind = ((n.data.kind as NodeKind) ?? 'start') as NodeKind
        const palette = NODE_KIND_STYLE[kind] ?? NODE_KIND_STYLE.agent
        const pos = positions?.[n.id] ?? n.position
        const isEntry = n.id === entryId && n.id !== '__start__' && n.id !== '__end__'
        const isSelected = n.id === selectedNodeId
        return {
          ...n,
          position: pos,
          data: {
            ...n.data,
            label: (
              <div className="flex flex-col gap-0.5 text-left" data-testid={`canvas-node-${n.id}`}>
                <span className="text-[11px] font-semibold">{String(n.data.label)}</span>
                <span className="text-[10px] opacity-70">
                  {kind}
                  {isEntry ? ' · 入口' : ''}
                </span>
              </div>
            ),
          },
          style: {
            width: 170,
            borderRadius: 10,
            padding: '6px 8px',
            fontSize: 12,
            borderWidth: isSelected ? 2.5 : 1.5,
            borderStyle: 'solid',
            borderColor: isSelected ? '#4f46e5' : palette.border,
            background: palette.bg,
            color: palette.color,
            boxShadow: isSelected ? '0 0 0 3px rgba(79,70,229,0.15)' : undefined,
          },
        }
      }),
    [base.nodes, entryId, selectedNodeId, positions],
  )

  const builtEdges = useMemo<Edge[]>(
    () =>
      base.edges.map((e) => ({
        ...e,
        type: ({ bezier: 'default', default: 'default', smoothstep: 'smoothstep', straight: 'straight', step: 'step' } as Record<string, string>)[String((e.data as { flowType?: string } | undefined)?.flowType || 'smoothstep')] ?? 'smoothstep',
        reconnectable: true,
        animated: Boolean(e.label) && e.label !== 'default',
        style: e.id === selectedEdgeId ? { stroke: '#4f46e5', strokeWidth: 2.5 } : undefined,
        labelStyle: { fontSize: 10, fill: '#5a6272' },
      })),
    [base.edges, selectedEdgeId],
  )

  const presentKinds = useMemo(() => {
    const set = new Set<NodeKind>()
    base.nodes.forEach((n) => {
      const kind = n.data?.kind as NodeKind | undefined
      if (kind && kind !== 'start') set.add(kind)
    })
    return Array.from(set)
  }, [base.nodes])

  const [nodes, setNodes, onNodesChange] = useNodesState<Node>(builtNodes)
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>(builtEdges)

  useEffect(() => {
    setNodes(builtNodes)
  }, [builtNodes, setNodes])
  useEffect(() => {
    setEdges(builtEdges)
  }, [builtEdges, setEdges])

  const handleConnect = (conn: Connection) => {
    if (!conn.source || !conn.target) return
    if (conn.source.startsWith('__') || conn.target.startsWith('__')) return
    onConnect?.(conn.source, conn.target)
  }

  return (
    <div className="h-full min-h-[420px] w-full overflow-hidden rounded-xl border border-[var(--line)] bg-[var(--surface)]" data-testid="graph-canvas">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        onNodeClick={(_, node) => {
          onSelectNode?.(node.id)
        }}
        onEdgeClick={(_, edge) => onSelectEdge?.(edge.id)}
        onConnect={handleConnect}
        onReconnect={(oldEdge, connection) => {
          if (!connection.source || !connection.target) return
          onReconnect?.(oldEdge.id, connection.source, connection.target)
        }}
        onNodeDragStop={(_, node) => {
          onNodeDragStop?.(node.id, node.position)
        }}
        fitView
        connectionRadius={28}
        connectionLineType={ConnectionLineType.SmoothStep}
        deleteKeyCode={null}
        proOptions={{ hideAttribution: true }}
      >
        <MiniMap pannable zoomable nodeColor={(node) => NODE_KIND_STYLE[((node.data?.kind as NodeKind) ?? 'start')]?.border ?? '#94a3b8'} />
        <Controls />
        <Background gap={16} size={1} />
        <Panel position="bottom-center" className="!m-2" data-testid="graph-legend">
          <div className="flex max-w-[620px] flex-wrap items-center justify-center gap-x-3 gap-y-1 rounded-lg border border-[var(--line)] bg-[var(--surface)]/95 px-2.5 py-1.5 text-[10px] text-[var(--ink-2)] shadow-sm">
            {presentKinds.map((kind) => {
              const style = NODE_KIND_STYLE[kind]
              return (
                <span key={kind} className="flex items-center gap-1" title={kind}>
                  <span className="inline-block h-[9px] w-[9px] rounded-sm border" style={{ borderColor: style.border, background: style.bg }} />
                  {style.label}
                </span>
              )
            })}
          </div>
        </Panel>
      </ReactFlow>
    </div>
  )
}
