import { useEffect, useState } from 'react'

import { JsonTextarea } from '../../../shared/ui/JsonTextarea'
import type { AgentSpecDoc, SpecEdge, SpecNode } from '../../../shared/api/types'
import { GraphCanvas } from '../graph/GraphCanvas'
import type { AgentSpecLike } from '../graph/graphModel'
import type { ModuleProps } from './types'

const inputCls = 'rounded-md border border-[var(--line)] bg-white px-2 py-1 text-[12px]'
const NODE_TYPES = ['agent', 'llm', 'router', 'condition', 'human', 'tool', 'template', 'handoff', 'retrieval', 'subgraph', 'end']

function toSpecLike(spec: AgentSpecDoc): AgentSpecLike {
  const nodes = spec.graph?.nodes ?? []
  const edges = spec.graph?.edges ?? []
  return {
    graph: {
      entry: spec.graph?.entry ?? '',
      nodes: nodes.map((n) => ({ id: n.id, type: n.type, title: n.title })),
      edges: edges.map((e) => ({
        from: e.from,
        to: typeof e.to === 'string' ? e.to : Array.isArray(e.to) ? e.to.map((b) => ({ when: b.when, to: b.to ?? '' })) : undefined,
        when: e.when,
        default: e.default ?? undefined,
      })),
    },
  }
}

function edgeText(e: SpecEdge): string {
  if (Array.isArray(e.to)) {
    return e.to.map((b) => `${b.when || '*'}-${b.to}`).join(' | ')
  }
  return `${e.from} → ${e.to ?? ''}${e.when ? ` (${e.when})` : ''}`
}

export default function GraphModule({ spec, update }: ModuleProps) {
  const nodes = spec.graph?.nodes ?? []
  const edges = spec.graph?.edges ?? []
  const [selectedId, setSelectedId] = useState(nodes[0]?.id ?? '')
  const [newNode, setNewNode] = useState({ id: '', type: 'template', title: '' })
  const [newEdge, setNewEdge] = useState({ from: '', to: '' })

  useEffect(() => {
    if (nodes.length && !nodes.some((n) => n.id === selectedId)) setSelectedId(nodes[0].id)
  }, [nodes, selectedId])

  const node = nodes.find((n) => n.id === selectedId)

  const setGraph = (mutator: (g: NonNullable<AgentSpecDoc['graph']>) => void) => {
    update((d) => {
      d.graph = d.graph ?? { entry: '', nodes: [], edges: [] }
      mutator(d.graph)
    })
  }

  const updateNode = (patch: Partial<SpecNode>) => {
    setGraph((g) => {
      const target = (g.nodes ?? []).find((n) => n.id === selectedId)
      if (target) Object.assign(target, patch)
    })
  }

  const addNode = () => {
    const id = newNode.id.trim()
    if (!id || nodes.some((n) => n.id === id)) return
    setGraph((g) => {
      g.nodes = [...(g.nodes ?? []), { id, type: newNode.type || 'template', title: newNode.title || id }]
      if (!g.entry) g.entry = id
    })
    setSelectedId(id)
    setNewNode({ id: '', type: 'template', title: '' })
  }

  const removeNode = (id: string) => {
    setGraph((g) => {
      g.nodes = (g.nodes ?? []).filter((n) => n.id !== id)
      g.edges = (g.edges ?? [])
        .filter((e) => e.from !== id)
        .map((e) => {
          if (typeof e.to === 'string') return e.to === id ? null : e
          if (Array.isArray(e.to)) {
            const kept = e.to.filter((b) => b.to !== id)
            return kept.length ? { ...e, to: kept } : null
          }
          return e
        })
        .filter((e): e is SpecEdge => e !== null)
      if (g.entry === id) g.entry = g.nodes[0]?.id ?? ''
    })
    if (selectedId === id) setSelectedId('')
  }

  const addEdge = () => {
    if (!newEdge.from || !newEdge.to) return
    setGraph((g) => {
      g.edges = [...(g.edges ?? []), { from: newEdge.from, to: newEdge.to }]
    })
    setNewEdge({ from: '', to: '' })
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex gap-4">
        <div className="min-w-0 flex-1">
          <GraphCanvas spec={toSpecLike(spec)} />
        </div>
        <div className="w-64 flex-none rounded-xl border border-[var(--line)] bg-[var(--surface)] p-3">
          <div className="mb-2 text-[13px] font-semibold">节点</div>
          <div className="mb-2 flex flex-col gap-1">
            {nodes.map((n) => (
              <button
                key={n.id}
                className={`flex items-center justify-between rounded-md px-2 py-1 text-left text-[12px] ${n.id === selectedId ? 'bg-indigo-50 text-indigo-700' : 'hover:bg-slate-100'}`}
                onClick={() => setSelectedId(n.id)}
              >
                <span className="truncate">{n.title || n.id}</span>
                <span className="ml-1 flex-none text-[10px] text-[var(--muted)]">{n.type}</span>
              </button>
            ))}
          </div>
          <div className="flex flex-col gap-1 border-t border-[var(--line)] pt-2">
            <input className={inputCls} placeholder="节点 id" value={newNode.id} onChange={(e) => setNewNode({ ...newNode, id: e.target.value })} />
            <select className={inputCls} value={newNode.type} onChange={(e) => setNewNode({ ...newNode, type: e.target.value })}>
              {NODE_TYPES.map((t) => (
                <option key={t} value={t}>{t}</option>
              ))}
            </select>
            <input className={inputCls} placeholder="标题" value={newNode.title} onChange={(e) => setNewNode({ ...newNode, title: e.target.value })} />
            <button className="rounded-md bg-indigo-600 px-2 py-1 text-[12px] text-white disabled:opacity-50" disabled={!newNode.id.trim() || nodes.some((n) => n.id === newNode.id.trim())} onClick={addNode}>
              添加节点
            </button>
          </div>
        </div>
      </div>

      {node ? (
        <div className="rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4">
          <div className="mb-3 flex items-center justify-between">
            <div className="text-[13px] font-semibold">节点检查器：<span className="font-mono">{node.id}</span></div>
            <button className="text-[12px] text-rose-600" onClick={() => removeNode(node.id)}>删除节点</button>
          </div>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            <label className="flex flex-col gap-1 text-[12px] text-[var(--ink-2)]">
              类型
              <select className={inputCls} value={node.type} onChange={(e) => updateNode({ type: e.target.value })}>
                {NODE_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
              </select>
            </label>
            <label className="flex flex-col gap-1 text-[12px] text-[var(--ink-2)]">
              标题
              <input className={inputCls} value={node.title ?? ''} onChange={(e) => updateNode({ title: e.target.value })} />
            </label>
            <label className="flex flex-col gap-1 text-[12px] text-[var(--ink-2)]">
              模型
              <select className={inputCls} value={node.model ?? ''} onChange={(e) => updateNode({ model: e.target.value || null })}>
                <option value="">（无）</option>
                {Object.keys(spec.models ?? {}).map((m) => <option key={m} value={m}>{m}</option>)}
              </select>
            </label>
            <label className="flex flex-col gap-1 text-[12px] text-[var(--ink-2)]">
              提示词
              <select className={inputCls} value={node.prompt ?? ''} onChange={(e) => updateNode({ prompt: e.target.value || null })}>
                <option value="">（无）</option>
                {Object.keys(spec.prompts ?? {}).map((p) => <option key={p} value={p}>{p}</option>)}
              </select>
            </label>
            <label className="flex flex-col gap-1 text-[12px] text-[var(--ink-2)]">
              工具（逗号分隔）
              <input className={inputCls} value={(node.tools ?? []).join(', ')} onChange={(e) => updateNode({ tools: e.target.value.split(',').map((s) => s.trim()).filter(Boolean) })} />
            </label>
            <label className="flex flex-col gap-1 text-[12px] text-[var(--ink-2)]">
              默认分支 / 路由默认（节点 id）
              <input className={inputCls} value={node.default ?? ''} onChange={(e) => updateNode({ default: e.target.value || null })} />
            </label>
            <label className="flex flex-col gap-1 text-[12px] text-[var(--ink-2)]">
              max_iterations
              <input className={inputCls} type="number" value={node.max_iterations ?? ''} onChange={(e) => updateNode({ max_iterations: e.target.value === '' ? null : Number(e.target.value) })} />
            </label>
            <label className="flex flex-col gap-1 text-[12px] text-[var(--ink-2)]">
              timeout_seconds
              <input className={inputCls} type="number" value={node.timeout_seconds ?? ''} onChange={(e) => updateNode({ timeout_seconds: e.target.value === '' ? null : Number(e.target.value) })} />
            </label>
            <label className="flex flex-col gap-1 text-[12px] text-[var(--ink-2)]">
              template / prompt_template
              <textarea className={inputCls} rows={2} value={node.template ?? node.prompt_template ?? ''} onChange={(e) => updateNode(node.type === 'template' ? { template: e.target.value } : { prompt_template: e.target.value })} />
            </label>
            <div className="flex flex-col gap-1 text-[12px] text-[var(--ink-2)] md:col-span-3">
              response_schema（human 节点 JSON）
              <JsonTextarea value={node.response_schema ?? {}} onChange={(v) => updateNode({ response_schema: (v as Record<string, unknown>) ?? null })} rows={4} />
            </div>
          </div>
        </div>
      ) : null}

      <div className="rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4">
        <div className="mb-2 flex items-center gap-3">
          <span className="text-[13px] font-semibold">入口节点</span>
          <select className={inputCls} value={spec.graph?.entry ?? ''} onChange={(e) => setGraph((g) => { g.entry = e.target.value })}>
            <option value="">（未设置）</option>
            {nodes.map((n) => <option key={n.id} value={n.id}>{n.id}</option>)}
          </select>
        </div>
        <div className="mb-2 text-[13px] font-semibold">边（条件分支可用下方 JSON 编辑）</div>
        <div className="mb-2 flex flex-col gap-1">
          {edges.map((e, i) => (
            <div key={i} className="flex items-center justify-between rounded-md bg-slate-50 px-2 py-1 text-[12px]">
              <span className="truncate font-mono">{edgeText(e)}</span>
              <button className="text-rose-600" onClick={() => setGraph((g) => { g.edges = (g.edges ?? []).filter((_, idx) => idx !== i) })}>删除</button>
            </div>
          ))}
        </div>
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <input className={inputCls} placeholder="from" value={newEdge.from} onChange={(e) => setNewEdge({ ...newEdge, from: e.target.value })} />
          <input className={inputCls} placeholder="to" value={newEdge.to} onChange={(e) => setNewEdge({ ...newEdge, to: e.target.value })} />
          <button className="rounded-md bg-indigo-600 px-2 py-1 text-[12px] text-white disabled:opacity-50" disabled={!newEdge.from || !newEdge.to} onClick={addEdge}>添加普通边</button>
        </div>
        <JsonTextarea testId="edges-json" value={edges} onChange={(v) => setGraph((g) => { g.edges = Array.isArray(v) ? (v as SpecEdge[]) : [] })} rows={6} />
      </div>
    </div>
  )
}
