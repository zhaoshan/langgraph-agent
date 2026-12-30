import { Background, Controls, MiniMap, ReactFlow, type Edge, type Node } from '@xyflow/react'
import { useMemo } from 'react'

import { specToFlow, type AgentSpecLike, type NodeKind } from './graphModel'

const KIND_STYLE: Record<NodeKind | 'start', string> = {
  start: 'border-slate-400 bg-slate-50 text-slate-500',
  agent: 'border-indigo-400 bg-indigo-50 text-indigo-700',
  router: 'border-amber-400 bg-amber-50 text-amber-700',
  human: 'border-rose-400 bg-rose-50 text-rose-700',
  retrieval: 'border-emerald-400 bg-emerald-50 text-emerald-700',
  tool: 'border-teal-400 bg-teal-50 text-teal-700',
  end: 'border-slate-400 bg-slate-50 text-slate-500',
}

export function GraphCanvas({ spec }: { spec: AgentSpecLike }) {
  const base = useMemo(() => specToFlow(spec), [spec])
  const nodes: Node[] = useMemo(
    () =>
      base.nodes.map((n) => ({
        ...n,
        data: {
          ...n.data,
          label: (
            <div className="flex flex-col gap-0.5 text-left">
              <span className="text-[11px] font-semibold">{String(n.data.label)}</span>
              {n.data.kind ? (
                <span className="text-[10px] opacity-70">{String(n.data.kind)}</span>
              ) : null}
            </div>
          ),
        },
        style: {
          width: 170,
          borderRadius: 10,
          padding: '6px 8px',
          fontSize: 12,
          borderWidth: 1.5,
          borderStyle: 'solid',
          ...(KIND_STYLE[(n.data.kind as NodeKind) ?? 'start'] ? { borderColor: undefined } : {}),
        },
        className: `!${KIND_STYLE[(n.data.kind as NodeKind) ?? 'start']}`,
      })),
    [base.nodes],
  )
  const edges: Edge[] = useMemo(
    () =>
      base.edges.map((e) => ({
        ...e,
        type: 'smoothstep',
        animated: Boolean(e.label),
        labelStyle: { fontSize: 10, fill: '#5a6272' },
      })),
    [base.edges],
  )

  return (
    <div className="h-[520px] w-full overflow-hidden rounded-xl border border-[var(--line)] bg-[var(--surface)]" data-testid="graph-canvas">
      <ReactFlow nodes={nodes} edges={edges} fitView proOptions={{ hideAttribution: true }}>
        <MiniMap pannable zoomable />
        <Controls />
        <Background gap={16} size={1} />
      </ReactFlow>
    </div>
  )
}
