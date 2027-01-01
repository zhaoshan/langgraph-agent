import { useEffect, useRef, useState, type ReactNode } from 'react'

import type { AgentSpecDoc, BranchRule, SpecEdge, SpecNode, SupportedModel } from '../../../shared/api/types'
import { JsonTextarea } from '../../../shared/ui/JsonTextarea'
import { F, Select, Switch, TextInput, inputCls } from '../../../shared/ui/fields'
import { GraphCanvas, NODE_KIND_STYLE } from '../graph/GraphCanvas'
import type { AgentSpecLike, EdgeHandleMap, FlowEdgeType, NodeKind } from '../graph/graphModel'
import { ENTRY_EDGE_HANDLE_KEY, entryEdgeSource, isEntryEdgeId, normalizeFlowEdgeType, normalizeHandleId, parseFlowEdgeId } from '../graph/graphModel'
import {
  addNormalEdge,
  reconnectEdge,
  removeEdgeAt,
  removeNodeById,
  setEdgeDefault,
  setEntryNode,
  updateEdgeSource,
  updateEdgeTarget,
  updateEdgeType,
  updateEdgeWhen,
  updateEntryEdgeType,
} from '../graph/graphOps'
import { getLayout, saveLayout } from '../../agents/api'
import { listSupportedModels } from '../../platform'
import type { ModuleProps } from './types'

const NODE_TYPES = ['agent', 'llm', 'router', 'condition', 'human', 'tool', 'template', 'handoff', 'retrieval', 'subgraph', 'deep_agent', 'end']

const EDGE_TYPE_OPTIONS: Array<{ value: FlowEdgeType; label: string }> = [
  { value: 'bezier', label: '贝塞尔曲线（默认）' },
  { value: 'smoothstep', label: '折线曲线（smoothstep）' },
  { value: 'straight', label: '直线（straight）' },
  { value: 'step', label: '直角折线（step）' },
]

function mergeEdgeHandles(prev: EdgeHandleMap, key: string, sourceHandle?: string, targetHandle?: string): EdgeHandleMap {
  const current = prev[key] ?? {}
  const nextSource = normalizeHandleId(sourceHandle) ?? normalizeHandleId(current.sourceHandle)
  const nextTarget = normalizeHandleId(targetHandle) ?? normalizeHandleId(current.targetHandle)
  return {
    ...prev,
    [key]: {
      ...(nextSource ? { sourceHandle: nextSource } : {}),
      ...(nextTarget ? { targetHandle: nextTarget } : {}),
    },
  }
}

const DEFAULT_HUMAN_RESPONSE_SCHEMA = {
  type: 'object',
  required: ['approved'],
  properties: {
    approved: { type: 'boolean', title: '是否批准' },
    note: { type: 'string', title: '备注' },
  },
}

const PROMPT_NODE_TYPES = new Set(['agent', 'llm', 'router', 'deep_agent'])

function ToolMultiSelect({
  value,
  options,
  onChange,
  placeholder = '选择工具（可多选）',
  testId = 'tool-multiselect',
  optionPrefix = 'tool-option',
}: {
  value: string[]
  options: Array<{ id: string; type?: string }>
  onChange: (next: string[]) => void
  placeholder?: string
  testId?: string
  optionPrefix?: string
}) {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const onDown = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', onDown)
    return () => document.removeEventListener('mousedown', onDown)
  }, [open])

  const ids = [...new Set([...options.map((o) => o.id), ...value])]
  const toggle = (id: string) => {
    onChange(value.includes(id) ? value.filter((v) => v !== id) : [...value, id])
  }

  return (
    <div ref={ref} className="relative" data-testid={testId}>
      <button
        type="button"
        data-testid={`${testId}-trigger`}
        className={`${inputCls} flex min-h-[32px] w-full items-center justify-between gap-2 px-2.5 py-1 text-left`}
        onClick={() => setOpen((v) => !v)}
      >
        <span className="flex min-w-0 flex-1 flex-wrap items-center gap-1">
          {value.length ? (
            value.map((id) => (
              <span key={id} className="rounded bg-[var(--primary-weak)] px-1.5 py-0.5 font-mono text-[12px] text-[var(--primary)]">{id}</span>
            ))
          ) : (
            <span className="text-[13px] text-[var(--muted)]">{placeholder}</span>
          )}
        </span>
        <span className="flex-none text-[12px] text-[var(--muted)]">{open ? '▴' : '▾'}</span>
      </button>
      {open ? (
        <div className="absolute z-30 mt-1 max-h-56 w-full overflow-y-auto rounded-md border border-[var(--line-strong)] bg-[var(--surface)] p-1 shadow-lg" data-testid={`${testId}-menu`}>
          {ids.length === 0 ? (
            <div className="px-2 py-1.5 text-[13px] text-[var(--muted)]">暂无可选项</div>
          ) : (
            ids.map((id) => {
              const t = options.find((o) => o.id === id)
              const checked = value.includes(id)
              return (
                <label key={id} className="flex cursor-pointer items-center gap-2 rounded px-2 py-1.5 text-[13px] hover:bg-[var(--bg)]">
                  <input data-testid={`${optionPrefix}-${id}`} type="checkbox" checked={checked} onChange={() => toggle(id)} />
                  <span className="min-w-0 flex-1 truncate font-mono">{id}</span>
                  {t?.type && t.type !== 'builtin' ? <span className="flex-none text-[11px] text-[var(--muted)]">{t.type}</span> : null}
                </label>
              )
            })
          )}
        </div>
      ) : null}
    </div>
  )
}

function toSpecLike(spec: AgentSpecDoc): AgentSpecLike {
  const nodes = spec.graph?.nodes ?? []
  const edges = spec.graph?.edges ?? []
  return {
    graph: {
      entry: spec.graph?.entry ?? '',
      nodes: nodes.map((n) => ({ id: n.id, type: n.type, title: n.title, description: n.description })),
      edges: edges.map((e) => ({
        from: e.from,
        to: typeof e.to === 'string' ? e.to : Array.isArray(e.to) ? e.to.map((b) => ({ when: b.when, to: b.to ?? '' })) : undefined,
        when: e.when,
        default: e.default ?? undefined,
        type: typeof e.type === 'string' ? e.type : undefined,
      })),
      entry_edge_type: typeof spec.graph?.entry_edge_type === 'string' ? spec.graph.entry_edge_type : undefined,
    },
  }
}

/** 右侧属性面板的可折叠分组。 */
function Section({ title, defaultOpen = true, testId, children }: { title: string; defaultOpen?: boolean; testId?: string; children: ReactNode }) {
  const [open, setOpen] = useState(defaultOpen)
  return (
    <section className="rounded-lg border border-[var(--line)] bg-[var(--surface)]">
      <button
        type="button"
        className="flex w-full items-center justify-between gap-2 px-3 py-2 text-left text-[13px] font-semibold text-[var(--ink)] hover:bg-[var(--bg)]"
        onClick={() => setOpen((v) => !v)}
      >
        <span>{title}</span>
        <span className="text-[12px] font-normal text-[var(--muted)]">{open ? '收起 ⌄' : '展开 ›'}</span>
      </button>
      {open ? (
        <div className="flex flex-col gap-3 border-t border-[var(--line)] p-3" data-testid={testId}>
          {children}
        </div>
      ) : null}
    </section>
  )
}

export function EdgeBasicInfo({
  edge,
  branch,
  isDefault,
  onDelete,
}: {
  edge: SpecEdge
  branch?: BranchRule
  isDefault?: boolean
  onDelete?: () => void
}) {
  const targetLabel = isDefault ? (edge.default ?? '') : branch ? (branch.to ?? '') : typeof edge.to === 'string' ? edge.to : '(分支)'
  const title = typeof edge.title === 'string' && edge.title.trim() ? edge.title : `${edge.from} → ${targetLabel}`
  const description = typeof edge.description === 'string' ? edge.description : ''
  return (
    <div className="flex flex-none flex-col border-b border-[var(--line)] bg-[var(--bg)] p-4" data-testid="edge-basic-info">
      <div className="flex flex-col gap-1.5 rounded-lg border border-[var(--line)] bg-[var(--surface)] p-3">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <div className="text-[12px] font-medium text-[var(--muted)]">边详情</div>
            <div className="mt-0.5 break-all text-[14px] font-semibold text-[var(--ink)]">{title}</div>
          </div>
          {onDelete ? (
            <button className="flex-none text-[13px] text-rose-600 hover:underline" onClick={onDelete}>
              删除{branch ? '分支' : '边'}
            </button>
          ) : null}
        </div>
        {description ? (
          <div className="text-[13px] leading-relaxed text-[var(--ink-2)]">{description}</div>
        ) : (
          <div className="font-mono text-[12px] text-[var(--muted)]">{edge.from} → {targetLabel}</div>
        )}
      </div>
    </div>
  )
}

export default function GraphModule({ spec, update, agentId }: ModuleProps) {
  const nodes = spec.graph?.nodes ?? []
  const edges = spec.graph?.edges ?? []
  const [selectedNodeId, setSelectedNodeId] = useState(nodes[0]?.id ?? '')
  const [selectedEdgeId, setSelectedEdgeId] = useState('')
  const [positions, setPositions] = useState<Record<string, { x: number; y: number }>>({})
  const [edgeHandles, setEdgeHandles] = useState<EdgeHandleMap>({})
  const [newNode, setNewNode] = useState({ id: '', type: 'template', title: '' })
  const [addNodeOpen, setAddNodeOpen] = useState(false)
  const [inspectorOpen, setInspectorOpen] = useState(true)
  const [addEdgeTarget, setAddEdgeTarget] = useState('')
  const [confirmDeleteNode, setConfirmDeleteNode] = useState(false)
  const [modelCatalog, setModelCatalog] = useState<SupportedModel[]>([])
  const [layoutStatus, setLayoutStatus] = useState<'idle' | 'saving' | 'saved' | 'error'>('idle')

  useEffect(() => {
    let alive = true
    void listSupportedModels()
      .then((res) => {
        if (alive) setModelCatalog((res.models ?? []).filter((m) => m.enabled !== false))
      })
      .catch(() => {
        /* 模型目录不可用时仅展示已有 models 键 */
      })
    return () => { alive = false }
  }, [])

  // 画布布局：加载 graph_layouts 并在节点拖动后按顺序持久化
  const saveSeqRef = useRef(0)
  const saveChainRef = useRef<Promise<void>>(Promise.resolve())

  useEffect(() => {
    if (!agentId) return
    let alive = true
    void getLayout(agentId, 'main')
      .then((res) => {
        if (!alive) return
        const raw = (res.layout ?? {}) as Record<string, unknown>
        const source = raw.positions && typeof raw.positions === 'object' ? (raw.positions as Record<string, unknown>) : raw
        const loaded: Record<string, { x: number; y: number }> = {}
        for (const [id, value] of Object.entries(source)) {
          if (value && typeof value === 'object') {
            const pos = value as { x?: unknown; y?: unknown }
            if (typeof pos.x === 'number' && Number.isFinite(pos.x) && typeof pos.y === 'number' && Number.isFinite(pos.y)) {
              loaded[id] = { x: pos.x, y: pos.y }
            }
          }
        }
        const rawHandles = raw.edgeHandles && typeof raw.edgeHandles === 'object' && !Array.isArray(raw.edgeHandles)
          ? (raw.edgeHandles as Record<string, unknown>)
          : {}
        const loadedHandles: EdgeHandleMap = {}
        for (const [edgeId, value] of Object.entries(rawHandles)) {
          if (!value || typeof value !== 'object') continue
          const h = value as { sourceHandle?: unknown; targetHandle?: unknown }
          const sourceHandle = normalizeHandleId(h.sourceHandle)
          const targetHandle = normalizeHandleId(h.targetHandle)
          if (sourceHandle || targetHandle) {
            loadedHandles[edgeId] = {
              ...(sourceHandle ? { sourceHandle } : {}),
              ...(targetHandle ? { targetHandle } : {}),
            }
          }
        }
        setPositions(loaded)
        setEdgeHandles(loadedHandles)
        setLayoutStatus(Object.keys(loaded).length || Object.keys(loadedHandles).length ? 'saved' : 'idle')
      })
      .catch(() => {
        /* 尚无布局或加载失败：使用默认自动布局 */
      })
    return () => { alive = false }
  }, [agentId])

  const persistLayout = (nextPositions: Record<string, { x: number; y: number }>, nextHandles: EdgeHandleMap) => {
    if (!agentId) return
    const seq = ++saveSeqRef.current
    setLayoutStatus('saving')
    const layout = Object.keys(nextHandles).length
      ? { positions: nextPositions, edgeHandles: nextHandles }
      : { positions: nextPositions }
    saveChainRef.current = saveChainRef.current.then(async () => {
      try {
        await saveLayout(agentId, 'main', layout)
        if (seq === saveSeqRef.current) setLayoutStatus('saved')
      } catch {
        if (seq === saveSeqRef.current) setLayoutStatus('error')
      }
    })
  }

  useEffect(() => {
    if (selectedNodeId === '__start__') return
    if (nodes.length && !nodes.some((n) => n.id === selectedNodeId)) setSelectedNodeId(nodes[0].id)
    if (!nodes.length && selectedNodeId) setSelectedNodeId('')
  }, [nodes, selectedNodeId])

  // 自动选择默认目标节点，避免「添加边」一直处于禁用态；目标不合法时回退到第一个候选。
  useEffect(() => {
    const candidates = nodes.filter((n) => n.id !== selectedNodeId)
    if (!candidates.length) {
      if (addEdgeTarget) setAddEdgeTarget('')
      return
    }
    if (!addEdgeTarget || !candidates.some((n) => n.id === addEdgeTarget)) {
      setAddEdgeTarget(candidates[0].id)
    }
  }, [nodes, selectedNodeId, addEdgeTarget])

  useEffect(() => {
    setConfirmDeleteNode(false)
  }, [selectedNodeId, selectedEdgeId])

  const node = nodes.find((n) => n.id === selectedNodeId)
  const entryEdgeSelected = Boolean(selectedEdgeId && isEntryEdgeId(selectedEdgeId))
  const entryEdgeTarget = entryEdgeSelected ? entryEdgeSource(selectedEdgeId) : ''
  const edgeRef = selectedEdgeId ? parseFlowEdgeId(selectedEdgeId) : null
  const edge = edgeRef ? edges[edgeRef.edgeIndex] : undefined
  const branch = edge && edgeRef && edgeRef.branchIndex !== null && Array.isArray(edge.to) ? edge.to[edgeRef.branchIndex] : undefined
  const isEntry = node ? spec.graph?.entry === node.id : false
  const isPseudoNode = selectedNodeId === '__start__'
  const edgeFlowType = normalizeFlowEdgeType(typeof edge?.type === 'string' ? edge.type : undefined)
  const entryEdgeType = normalizeFlowEdgeType(typeof spec.graph?.entry_edge_type === 'string' ? spec.graph.entry_edge_type : undefined)

  const resetNodePosition = (id: string) => {
    const next = { ...positions }
    delete next[id]
    setPositions(next)
    persistLayout(next, edgeHandles)
  }

  const updateNode = (patch: Partial<SpecNode>) => {
    update((d) => {
      const target = (d.graph?.nodes ?? []).find((n) => n.id === selectedNodeId)
      if (target) Object.assign(target, patch)
    })
  }

  const addNode = () => {
    const id = newNode.id.trim()
    if (!id || nodes.some((n) => n.id === id)) return
    update((d) => {
      d.graph = d.graph ?? { entry: '', nodes: [], edges: [] }
      const nodeType = newNode.type || 'template'
      d.graph.nodes = [
        ...(d.graph.nodes ?? []),
        {
          id,
          type: nodeType,
          title: newNode.title || id,
          ...(nodeType === 'human' ? { response_schema: structuredClone(DEFAULT_HUMAN_RESPONSE_SCHEMA) } : {}),
        },
      ]
      if (!d.graph.entry) d.graph.entry = id
    })
    setSelectedNodeId(id)
    setSelectedEdgeId('')
    setAddEdgeTarget('')
    setNewNode({ id: '', type: 'template', title: '' })
    setAddNodeOpen(false)
    setInspectorOpen(true)
  }

  const addEdgeFromNode = () => {
    if (!node || !addEdgeTarget) return
    const existingIdx = edges.findIndex((e) => e.from === node.id && e.to === addEdgeTarget && !e.when)
    if (existingIdx >= 0) {
      // 边已存在：直接定位到该边进行编辑
      setSelectedEdgeId(`ge:${existingIdx}:s`)
      return
    }
    const newIndex = edges.length
    update((d) => { addNormalEdge(d, node.id, addEdgeTarget) })
    setSelectedEdgeId(`ge:${newIndex}:s`)
  }

  const deleteNode = () => {
    if (!node) return
    update((d) => removeNodeById(d, node.id))
    setSelectedNodeId('')
    setConfirmDeleteNode(false)
  }

  const catalogModelPatch = (m: SupportedModel): Record<string, unknown> => {
    const patch: Record<string, unknown> = {
      provider: m.provider,
      name: m.name,
      temperature: m.default_temperature,
      max_tokens: m.default_max_tokens,
    }
    if (m.base_url) patch.base_url = m.base_url
    if (m.secret_ref) patch.secret_ref = m.secret_ref
    return patch
  }

  /** 节点模型选择：已有组键直接引用；选择系统模型时自动复用/创建 spec.models 键并绑定。 */
  const selectNodeModel = (value: string) => {
    if (!value.startsWith('catalog:')) {
      updateNode({ model: value || null })
      return
    }
    const catalogId = value.slice('catalog:'.length)
    const m = modelCatalog.find((item) => item.id === catalogId)
    if (!m) return
    const matchKey = Object.entries(spec.models ?? {}).find(([, cfg]) => (
      cfg.provider === m.provider &&
      cfg.name === m.name &&
      (cfg.base_url ?? '') === (m.base_url ?? '') &&
      (cfg.secret_ref ?? '') === (m.secret_ref ?? '')
    ))?.[0]
    update((d) => {
      d.models = d.models ?? {}
      let key = matchKey
      if (!key) {
        const base = (m.name.split('/').pop() || m.id).toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '') || 'model'
        let candidate = base
        let n = 2
        while (d.models[candidate]) {
          candidate = `${base}_${n}`
          n += 1
        }
        key = candidate
        d.models[candidate] = catalogModelPatch(m)
      }
      const target = (d.graph?.nodes ?? []).find((n) => n.id === selectedNodeId)
      if (target) target.model = key ?? null
    })
  }

  const setRouterRules = (mutator: (rules: BranchRule[]) => BranchRule[]) => {
    if (!node) return
    update((d) => {
      const target = (d.graph?.nodes ?? []).find((n) => n.id === node.id)
      if (target) target.rules = mutator(structuredClone(target.rules ?? []))
    })
  }

  const selectNode = (id: string) => {
    setSelectedNodeId(id)
    setSelectedEdgeId('')
    setAddEdgeTarget('')
    setInspectorOpen(true)
  }

  const selectEdge = (id: string) => {
    setSelectedEdgeId(id)
    setInspectorOpen(true)
  }

  const edgesJson = (
    <Section title="高级：直接编辑 edges JSON" defaultOpen={false}>
      <JsonTextarea
        testId="edges-json"
        value={edges}
        onChange={(v) => update((d) => { d.graph = d.graph ?? { entry: '', nodes: [], edges: [] }; d.graph.edges = Array.isArray(v) ? (v as SpecEdge[]) : [] })}
        rows={8}
      />
    </Section>
  )

  return (
    <div className="flex min-h-0 flex-1 overflow-hidden">
      {/* 画布（画布内提供新建节点与属性面板收起入口） */}
      <div className="relative flex min-w-0 flex-1 flex-col overflow-hidden bg-[var(--bg)] p-3">
        <div className="relative min-h-0 flex-1">
          <GraphCanvas
            spec={toSpecLike(spec)}
            selectedNodeId={selectedNodeId}
            selectedEdgeId={selectedEdgeId}
            positions={positions}
            edgeHandles={edgeHandles}
            onSelectNode={(id) => selectNode(id)}
            onSelectEdge={(id) => selectEdge(id)}
            onConnect={(source, target, sourceHandle, targetHandle) => {
              const canAdd = source !== target
                && nodes.some((n) => n.id === source)
                && nodes.some((n) => n.id === target)
                && !edges.some((e) => e.from === source && e.to === target && !e.when)
              const newEdgeId = `ge:${edges.length}:s`
              update((d) => { addNormalEdge(d, source, target) })
              if (canAdd) {
                const nextHandles = mergeEdgeHandles(edgeHandles, newEdgeId, sourceHandle, targetHandle)
                setEdgeHandles(nextHandles)
                persistLayout(positions, nextHandles)
              }
              setSelectedEdgeId('')
            }}
            onNodeDragStop={(id, pos) => {
              const next = { ...positions, [id]: pos }
              setPositions(next)
              persistLayout(next, edgeHandles)
            }}
            onReconnect={(edgeId, source, target, sourceHandle, targetHandle) => {
              if (isEntryEdgeId(edgeId)) {
                if (source === '__start__' && nodes.some((n) => n.id === target)) {
                  update((d) => { setEntryNode(d, target) })
                  const nextHandles = mergeEdgeHandles(edgeHandles, ENTRY_EDGE_HANDLE_KEY, sourceHandle, targetHandle)
                  setEdgeHandles(nextHandles)
                  persistLayout(positions, nextHandles)
                }
                return
              }
              const ref = parseFlowEdgeId(edgeId)
              if (!ref) return
              update((d) => { reconnectEdge(d, ref.edgeIndex, ref.branchIndex, source, target, Boolean(ref.isDefault)) })
              const nextHandles = mergeEdgeHandles(edgeHandles, edgeId, sourceHandle, targetHandle)
              setEdgeHandles(nextHandles)
              persistLayout(positions, nextHandles)
            }}
          />

          <div className="pointer-events-none absolute inset-x-3 top-3 z-10 flex items-start justify-between gap-2">
            <div className="pointer-events-auto flex flex-col items-start gap-1.5">
              <button
                data-testid="open-add-node"
                className="flex h-[30px] items-center gap-1 rounded-md border border-[var(--line-strong)] bg-[var(--surface)] px-2.5 text-[13px] font-medium text-[var(--ink-2)] shadow-sm hover:bg-[var(--bg)]"
                onClick={() => setAddNodeOpen((v) => !v)}
              >
                ＋ 新建节点
              </button>
              {addNodeOpen ? (
                <div className="flex w-[228px] flex-col gap-2 rounded-xl border border-[var(--line)] bg-[var(--surface)] p-3 shadow-lg" data-testid="canvas-add-node-form">
                  <div className="text-[13px] font-semibold text-[var(--ink)]">新建节点</div>
                  <input
                    className={`${inputCls} h-[30px] text-[13px]`}
                    placeholder="节点 id"
                    value={newNode.id}
                    onChange={(e) => setNewNode({ ...newNode, id: e.target.value })}
                  />
                  <select className={`${inputCls} h-[30px] text-[13px]`} value={newNode.type} onChange={(e) => setNewNode({ ...newNode, type: e.target.value })}>
                    {NODE_TYPES.map((t) => (
                      <option key={t} value={t}>{t}</option>
                    ))}
                  </select>
                  <input
                    className={`${inputCls} h-[30px] text-[13px]`}
                    placeholder="标题（可选）"
                    value={newNode.title}
                    onChange={(e) => setNewNode({ ...newNode, title: e.target.value })}
                  />
                  <div className="flex items-center justify-end gap-1.5">
                    <button
                      className="h-[28px] rounded-md border border-[var(--line-strong)] px-2 text-[13px] text-[var(--ink-2)]"
                      onClick={() => { setAddNodeOpen(false); setNewNode({ id: '', type: 'template', title: '' }) }}
                    >
                      取消
                    </button>
                    <button
                      data-testid="canvas-add-node-submit"
                      className="h-[28px] rounded-md bg-[var(--primary)] px-2.5 text-[13px] font-medium text-white disabled:opacity-50"
                      disabled={!newNode.id.trim() || nodes.some((n) => n.id === newNode.id.trim())}
                      onClick={addNode}
                    >
                      添加节点
                    </button>
                  </div>
                </div>
              ) : null}
            </div>
            <div className="pointer-events-auto flex items-center gap-1.5">
              {layoutStatus !== 'idle' ? (
                <span
                  data-testid="layout-status"
                  className={`rounded-md bg-[var(--surface)]/95 px-2 py-1 text-[12px] shadow-sm ${
                    layoutStatus === 'error' ? 'text-rose-600' : layoutStatus === 'saved' ? 'text-emerald-700' : 'text-[var(--muted)]'
                  }`}
                >
                  {layoutStatus === 'saving' ? '布局保存中…' : layoutStatus === 'saved' ? '布局已保存' : '布局保存失败'}
                </span>
              ) : null}
              <span className="hidden rounded-md bg-[var(--surface)]/90 px-2 py-1 text-[12px] text-[var(--muted)] shadow-sm md:inline">
                拖拽连接点创建边 · 点击节点可添加边
              </span>
              <button
                data-testid="toggle-inspector"
                className="flex h-[30px] items-center rounded-md border border-[var(--line-strong)] bg-[var(--surface)] px-2.5 text-[13px] font-medium text-[var(--ink-2)] shadow-sm hover:bg-[var(--bg)]"
                onClick={() => setInspectorOpen((v) => !v)}
              >
                {inspectorOpen ? '收起属性面板 ›' : '‹ 展开属性面板'}
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* 右侧属性面板（可收起；头部固定，内容区滚动） */}
      {inspectorOpen ? (
        <div className="flex w-[380px] flex-none flex-col overflow-hidden border-l border-[var(--line)] bg-[var(--bg)]" data-testid="graph-inspector">
          {entryEdgeSelected ? (
            <>
              <div className="flex flex-none flex-col border-b border-[var(--line)] bg-[var(--bg)] p-4" data-testid="edge-basic-info">
                <div className="flex flex-col gap-1.5 rounded-lg border border-[var(--line)] bg-[var(--surface)] p-3">
                  <div className="text-[12px] font-medium text-[var(--muted)]">入口边详情</div>
                  <div className="break-all text-[14px] font-semibold text-[var(--ink)]">START → {entryEdgeTarget || '（未设置）'}</div>
                  <div className="text-[12px] text-[var(--muted)]">由 graph.entry 自动生成；拖动端点或修改目标可调整入口节点。</div>
                </div>
              </div>
              <div className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto p-4" data-testid="edge-inspector">
                <Section title="入口边属性">
                  <F label="线条类型" hint="START → 入口节点的连线样式">
                    <Select
                      testId="entry-edge-type"
                      value={entryEdgeType}
                      onChange={(v) => update((d) => updateEntryEdgeType(d, v))}
                      options={EDGE_TYPE_OPTIONS}
                    />
                  </F>
                  <F label="入口节点" tip="graph.entry：START 边指向的节点">
                    <Select
                      testId="entry-edge-target"
                      value={entryEdgeTarget}
                      onChange={(v) => update((d) => { setEntryNode(d, v) })}
                      options={nodes.map((n) => ({ value: n.id, label: n.title ? `${n.title}（${n.id}）` : n.id }))}
                    />
                  </F>
                </Section>
              </div>
            </>
          ) : edge && edgeRef ? (
            <>
              <EdgeBasicInfo
                edge={edge}
                branch={branch}
                isDefault={Boolean(edgeRef.isDefault)}
                onDelete={() => {
                  update((d) => {
                    if (edgeRef.isDefault) setEdgeDefault(d, edgeRef.edgeIndex, '')
                    else removeEdgeAt(d, edgeRef.edgeIndex, edgeRef.branchIndex)
                  })
                  setSelectedEdgeId('')
                }}
              />
              <div className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto p-4" data-testid="edge-inspector">
                <div className="flex flex-col gap-3" key={`edge-${selectedEdgeId}`}>
                  <Section title="边属性">
                    <F label="线条类型" hint="画布中的连线样式">
                      <Select
                        testId="edge-type"
                        value={edgeFlowType}
                        onChange={(v) => update((d) => updateEdgeType(d, edgeRef.edgeIndex, v))}
                        options={EDGE_TYPE_OPTIONS}
                      />
                    </F>
                    <div className="grid grid-cols-2 gap-2">
                      <F label="起点节点" hint="拖动端点或下拉调整方向">
                        <Select
                          testId="edge-source"
                          value={edge.from}
                          onChange={(v) => update((d) => updateEdgeSource(d, edgeRef.edgeIndex, v))}
                          options={nodes.map((n) => ({ value: n.id, label: n.title ? `${n.title}（${n.id}）` : n.id }))}
                        />
                      </F>
                      <F label={edgeRef.isDefault ? '默认分支目标' : '目标节点'} hint="拖动端点或下拉调整方向">
                        <Select
                          testId="edge-target"
                          value={edgeRef.isDefault ? (edge.default ?? '') : branch ? (branch.to ?? '') : typeof edge.to === 'string' ? edge.to : ''}
                          onChange={(v) => update((d) => updateEdgeTarget(d, edgeRef.edgeIndex, edgeRef.branchIndex, v, Boolean(edgeRef.isDefault)))}
                          options={[
                            ...(edgeRef.isDefault || branch || typeof edge.to === 'string' ? [] : [{ value: '', label: '（分支）' }]),
                            ...nodes.map((n) => ({ value: n.id, label: n.title ? `${n.title}（${n.id}）` : n.id })),
                          ]}
                        />
                      </F>
                    </div>
                    {!edgeRef.isDefault ? (
                      <F label="条件表达式 when" hint="留空 = 固定边" tip="安全表达式，例如 state.intent == 'account'">
                        <TextInput
                          testId="edge-when"
                          mono
                          value={branch ? (branch.when ?? '') : (edge.when ?? '')}
                          onChange={(v) => update((d) => updateEdgeWhen(d, edgeRef.edgeIndex, edgeRef.branchIndex, v))}
                        />
                      </F>
                    ) : null}
                    {!edgeRef.isDefault && (branch || edge.default) ? (
                      <F label="默认分支目标 default" tip="条件边与 Router 节点的兜底目标节点">
                        <Select
                          testId="edge-default"
                          value={edge.default ?? ''}
                          onChange={(v) => update((d) => setEdgeDefault(d, edgeRef.edgeIndex, v))}
                          options={[{ value: '', label: '（无）' }, ...nodes.map((n) => ({ value: n.id, label: n.id }))]}
                        />
                      </F>
                    ) : null}
                  </Section>
                  {edgesJson}
                </div>
              </div>
            </>
          ) : isPseudoNode ? (
            <>
              <div className="flex flex-none flex-col border-b border-[var(--line)] bg-[var(--bg)] p-4" data-testid="node-basic-info">
                <div className="flex w-full flex-col gap-2.5 rounded-lg border border-[var(--line)] bg-[var(--surface)] p-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[12px] font-medium text-[var(--muted)]">虚拟起点</span>
                    <button data-testid="reset-pseudo-position" className="text-[13px] text-[var(--primary)] hover:underline" onClick={() => resetNodePosition(selectedNodeId)}>重置位置</button>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-[14px] font-semibold text-[var(--ink)]">START</span>
                    <span className="rounded border px-1.5 py-0.5 text-[12px]" style={{ borderColor: NODE_KIND_STYLE.start.border, background: NODE_KIND_STYLE.start.bg, color: NODE_KIND_STYLE.start.color }}>{selectedNodeId}</span>
                  </div>
                  <div className="text-[13px] leading-relaxed text-[var(--ink-2)]">
                    画布虚拟起点，可拖动调整位置；其出边由 graph.entry 决定，可在入口边检查器或下方选择入口节点。流程终点由 type=end 的节点表示。
                  </div>
                </div>
              </div>
              <div className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto p-4" data-testid="pseudo-node-inspector">
                <Section title="入口设置">
                  <F label="入口节点" hint="graph.entry">
                    <Select
                      testId="pseudo-entry-target"
                      value={spec.graph?.entry ?? ''}
                      onChange={(v) => update((d) => { setEntryNode(d, v) })}
                      options={[{ value: '', label: '（未设置）' }, ...nodes.map((n) => ({ value: n.id, label: n.title ? `${n.title}（${n.id}）` : n.id }))]}
                    />
                  </F>
                </Section>
              </div>
            </>
          ) : node ? (
            <>
              {/* 顶部固定区：节点基本信息 + 标题 + 入口提示/删除 + 添加边 */}
              <div className="flex flex-none border-b border-[var(--line)] bg-[var(--bg)] p-4" data-testid="node-basic-info">
                <div className="flex w-full flex-col gap-2.5 rounded-lg border border-[var(--line)] bg-[var(--surface)] p-3">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[12px] font-medium text-[var(--muted)]">节点信息</span>
                  <div className="flex items-center gap-2">
                    <button
                      data-testid="set-entry"
                      className="rounded-md border border-amber-300 bg-[var(--warning-weak)] px-2 py-0.5 text-[12px] font-medium text-[var(--warning)] disabled:opacity-80"
                      disabled={isEntry}
                      onClick={() => update((d) => setEntryNode(d, node.id))}
                    >
                      {isEntry ? '当前入口节点' : '设为入口节点'}
                    </button>
                    <button
                      data-testid="delete-node"
                      className="text-[13px] text-rose-600 hover:underline"
                      onClick={() => setConfirmDeleteNode(true)}
                    >
                      删除节点
                    </button>
                  </div>
                </div>
                {confirmDeleteNode ? (
                  <div className="flex items-center justify-between gap-2 rounded-md border border-rose-200 bg-rose-50 px-2 py-1.5 text-[13px] text-rose-700">
                    <span>确认删除节点 <span className="font-mono">{node.id}</span>？相关边也会移除。</span>
                    <span className="flex flex-none items-center gap-2">
                      <button data-testid="confirm-delete-node" className="font-medium hover:underline" onClick={deleteNode}>确认</button>
                      <button className="text-[var(--ink-2)] hover:underline" onClick={() => setConfirmDeleteNode(false)}>取消</button>
                    </span>
                  </div>
                ) : null}
                <F
                  label="节点标题"
                  labelExtra={
                    <>
                      <span className="truncate font-mono text-[12px] font-normal text-[var(--ink-2)]">(ID:{node.id})</span>
                      <span
                        className="flex-none rounded border px-1.5 py-0.5 text-[12px] font-normal"
                        style={{
                          borderColor: NODE_KIND_STYLE[node.type as NodeKind]?.border ?? NODE_KIND_STYLE.agent.border,
                          background: NODE_KIND_STYLE[node.type as NodeKind]?.bg ?? NODE_KIND_STYLE.agent.bg,
                          color: NODE_KIND_STYLE[node.type as NodeKind]?.color ?? NODE_KIND_STYLE.agent.color,
                        }}
                      >
                        {node.type}
                      </span>
                    </>
                  }
                >
                  <TextInput value={node.title ?? ''} placeholder={node.id} onChange={(v) => updateNode({ title: v })} />
                </F>
                <F label="节点描述" hint="可选，说明节点职责">
                  <TextInput rows={2} value={node.description ?? ''} onChange={(v) => updateNode({ description: v })} />
                </F>
                <div className="flex flex-col gap-1.5 border-t border-[var(--line)] pt-2">
                  <div className="text-[12px] font-medium text-[var(--ink-2)]">从该节点添加边</div>
                  <div className="flex items-center gap-1.5">
                    <select
                      data-testid="add-edge-target"
                      className={`${inputCls} h-[30px] min-w-0 flex-1 text-[13px]`}
                      value={addEdgeTarget}
                      disabled={nodes.filter((n) => n.id !== node.id).length === 0}
                      onChange={(e) => setAddEdgeTarget(e.target.value)}
                    >
                      {nodes.filter((n) => n.id !== node.id).length === 0 ? <option value="">无可连接节点</option> : null}
                      {nodes.filter((n) => n.id !== node.id).map((n) => (
                        <option key={n.id} value={n.id}>{n.title ? `${n.title}（${n.id}）` : n.id}</option>
                      ))}
                    </select>
                    <button
                      data-testid="add-edge-from-node"
                      className="h-[30px] flex-none rounded-md bg-[var(--primary)] px-2.5 text-[13px] font-medium text-white disabled:opacity-50"
                      disabled={!addEdgeTarget}
                      onClick={addEdgeFromNode}
                    >
                      添加边
                    </button>
                  </div>
                  {nodes.filter((n) => n.id !== node.id).length === 0 ? (
                    <div className="text-[12px] text-[var(--muted)]">请先在画布中新建其他节点，再添加边。</div>
                  ) : null}
                </div>
                </div>
              </div>

              {/* 滚动内容区：分组属性 */}
              <div className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto p-4" data-testid="node-inspector">
                <div className="flex flex-col gap-3" key={`node-${node.id}`}>
                  <Section title="核心配置">
                    <div className="grid grid-cols-2 gap-3">
                      <F label="类型" full>
                        <Select value={node.type} onChange={(v) => updateNode({ type: v })} options={NODE_TYPES.map((t) => ({ value: t, label: t }))} />
                      </F>
                      {PROMPT_NODE_TYPES.has(node.type) ? (
                        <>
                          <F label="模型" hint="引用 models 键名；或直接选择系统模型自动创建/复用键">
                            <Select
                              testId="node-model-select"
                              value={node.model ?? ''}
                              onChange={selectNodeModel}
                              options={[
                                { value: '', label: '（无）' },
                                ...Object.keys(spec.models ?? {}).map((m) => ({ value: m, label: m })),
                                ...modelCatalog.map((m) => ({
                                  value: `catalog:${m.id}`,
                                  label: `系统模型：${m.label}（${m.provider}/${m.name}）`,
                                })),
                              ]}
                            />
                          </F>
                          <F label="提示词引用（prompt）" hint="引用 prompts 库键名" tip="引用「系统提示 & 模板」中的提示词；llm/agent 作为系统提示，router 作为路由指令；支持 {{var}} 插值">
                            <Select
                              value={node.prompt ?? ''}
                              onChange={(v) => updateNode({ prompt: v || null })}
                              options={[{ value: '', label: '（无）' }, ...Object.keys(spec.prompts ?? {}).map((p) => ({ value: p, label: p }))]}
                            />
                          </F>
                        </>
                      ) : null}
                      <F label="工具" hint="下拉多选；仅 agent / tool 节点生效" full>
                        <ToolMultiSelect
                          value={node.tools ?? []}
                          options={(spec.tools ?? []).map((t) => ({ id: t.id, type: t.type }))}
                          onChange={(next) => updateNode({ tools: next })}
                        />
                      </F>
                      <F label="中间件" hint="下拉多选；引用「中间件」模块中的类型配置" full>
                        <ToolMultiSelect
                          testId="node-middleware-multiselect"
                          optionPrefix="middleware-option"
                          placeholder="选择中间件（可多选）"
                          value={(node.middleware ?? []) as string[]}
                          options={[...new Set([...(spec.middleware ?? []).map((m) => String(m.type)), ...((node.middleware ?? []) as string[])])].map((id) => ({ id }))}
                          onChange={(next) => updateNode({ middleware: next })}
                        />
                      </F>
                    </div>
                  </Section>

                  {node.type === 'human' ? (
                    <Section title="模板与输出">
                      <F label="人工确认提示（prompt_template）" hint="human 节点 interrupt 时展示的提示文本，支持 {{var}}">
                        <TextInput
                          rows={3}
                          mono
                          value={node.prompt_template ?? ''}
                          onChange={(v) => updateNode({ prompt_template: v })}
                        />
                      </F>
                      <div className="grid grid-cols-2 gap-3">
                        <F label="审批类型（kind）">
                          <Select
                            value={String((node as Record<string, unknown>).kind ?? 'approve')}
                            onChange={(v) => updateNode({ kind: v } as Partial<SpecNode>)}
                            options={['approve', 'review', 'collect_input', 'handoff'].map((k) => ({ value: k, label: k }))}
                          />
                        </F>
                        <F label="上下文来源（payload_from）" hint="如 messages">
                          <TextInput value={String((node as Record<string, unknown>).payload_from ?? '')} onChange={(v) => updateNode({ payload_from: v } as Partial<SpecNode>)} />
                        </F>
                      </div>
                      <F label="超时策略（on_timeout）" hint="超时后跳转的节点 id 或策略名">
                        <TextInput value={String((node as Record<string, unknown>).on_timeout ?? '')} onChange={(v) => updateNode({ on_timeout: v || null } as Partial<SpecNode>)} />
                      </F>
                      <F label="人工响应 Schema（response_schema）" hint="仅 human 节点使用；审批表单据此渲染">
                        {node.response_schema == null ? (
                          <div className="flex items-center justify-between gap-2 rounded-md border border-amber-200 bg-[var(--warning-weak)] px-2 py-1.5 text-[12px] text-[var(--warning)]">
                            <span>未配置时以下为默认预设，修改后才会写入 spec。</span>
                            <button
                              type="button"
                              data-testid="fill-default-response-schema"
                              className="flex-none font-medium hover:underline"
                              onClick={() => updateNode({ response_schema: structuredClone(DEFAULT_HUMAN_RESPONSE_SCHEMA) })}
                            >
                              填入默认审批 Schema
                            </button>
                          </div>
                        ) : null}
                        <JsonTextarea
                          value={node.response_schema ?? DEFAULT_HUMAN_RESPONSE_SCHEMA}
                          onChange={(v) => updateNode({ response_schema: (v as Record<string, unknown>) ?? null })}
                          rows={5}
                        />
                      </F>
                    </Section>
                  ) : null}

                  {node.type === 'template' ? (
                    <Section title="模板与输出">
                      <F label="输出模板（template）" hint="template 节点直接输出的文本，支持 {{var}}">
                        <TextInput
                          rows={3}
                          mono
                          value={node.template ?? ''}
                          onChange={(v) => updateNode({ template: v })}
                        />
                      </F>
                    </Section>
                  ) : null}

                  <Section title="高级参数" defaultOpen={false}>
                    <div className="grid grid-cols-2 gap-3">
                      <F label="默认分支" hint="节点 id（default）">
                        <TextInput value={node.default ?? ''} onChange={(v) => updateNode({ default: v || null })} />
                      </F>
                      <F label="最大迭代次数" hint="max_iterations">
                        <TextInput type="number" value={String(node.max_iterations ?? '')} onChange={(v) => updateNode({ max_iterations: v === '' ? null : Number(v) })} />
                      </F>
                      <F label="超时时间（秒）" hint="timeout_seconds">
                        <TextInput type="number" value={String(node.timeout_seconds ?? '')} onChange={(v) => updateNode({ timeout_seconds: v === '' ? null : Number(v) })} />
                      </F>
                    </div>
                  </Section>

                  {node.type === 'deep_agent' ? (() => {
                    const subagents = Array.isArray(node.subagents) ? (node.subagents as Array<Record<string, unknown>>) : []
                    const permissions = Array.isArray(node.permissions) ? (node.permissions as Array<Record<string, unknown>>) : []
                    const backendRaw = node.backend
                    const backendCfg = backendRaw && typeof backendRaw === 'object' ? (backendRaw as Record<string, unknown>) : {}
                    const backendType = typeof backendRaw === 'string' ? backendRaw : String(backendCfg.type || 'state')
                    const planningRaw = node.planning
                    const planningEnabled = planningRaw === false ? false : (planningRaw && typeof planningRaw === 'object' ? (planningRaw as Record<string, unknown>).enabled !== false : true)
                    const rubric = node.rubric && typeof node.rubric === 'object' ? (node.rubric as Record<string, unknown>) : null
                    const rubricCriteriaRaw = rubric?.criteria
                    const rubricCriteria = Array.isArray(rubricCriteriaRaw) ? (rubricCriteriaRaw as unknown[]).map(String) : []
                    const skillsText = Array.isArray(node.skills) ? (node.skills as unknown[]).map(String).join(', ') : ''
                    const memoryText = Array.isArray(node.memory)
                      ? (node.memory as unknown[]).map((m) => (typeof m === 'string' ? m : String((m as Record<string, unknown>)?.path || ''))).filter(Boolean).join(', ')
                      : ''
                    const updateSubagents = (mut: (list: Array<Record<string, unknown>>) => Array<Record<string, unknown>>) => {
                      updateNode({ subagents: mut(structuredClone(subagents)) })
                    }
                    const updatePermission = (idx: number, patch: Record<string, unknown>) => {
                      updateNode({ permissions: permissions.map((perm, i) => (i === idx ? { ...perm, ...patch } : perm)) })
                    }
                    return (
                      <Section title="Deep Agent 配置" testId="deep-agent-config">
                        <div className="grid grid-cols-2 gap-3">
                          <F label="文件系统后端（backend）" hint="默认 state（无宿主 FS/shell）">
                            <Select
                              testId="deep-backend-type"
                              value={backendType}
                              onChange={(v) => updateNode({
                                backend: v === 'filesystem'
                                  ? { type: 'filesystem', root_dir: String(backendCfg.root_dir ?? '') }
                                  : v,
                              })}
                              options={[
                                { value: 'state', label: 'state（thread 级，默认安全）' },
                                { value: 'store', label: 'store（LangGraph Store）' },
                                { value: 'filesystem', label: 'filesystem（受限 root_dir）' },
                                { value: 'composite', label: 'composite' },
                              ]}
                            />
                          </F>
                          <div className="flex flex-col justify-end gap-2 pb-1">
                            <Switch checked={planningEnabled} onChange={(v) => updateNode({ planning: { enabled: v } })} label="启用任务规划（planning/todo）" />
                          </div>
                        </div>
                        {backendType === 'filesystem' ? (
                          <F label="root_dir 白名单" hint="必须显式配置，禁止根目录或 ..">
                            <TextInput
                              testId="deep-backend-root-dir"
                              mono
                              value={String(backendCfg.root_dir ?? '')}
                              placeholder="如 /workspace/project"
                              onChange={(v) => updateNode({ backend: { type: 'filesystem', root_dir: v } })}
                            />
                          </F>
                        ) : null}

                        <div className="flex flex-col gap-2 border-t border-[var(--line)] pt-3">
                          <div className="flex items-center justify-between">
                            <span className="text-[13px] font-semibold text-[var(--ink)]">子 Agent（subagents）</span>
                            <button
                              type="button"
                              data-testid="deep-add-subagent"
                              className="rounded-md bg-[var(--primary)] px-2 py-1 text-[13px] font-medium text-white"
                              onClick={() => updateSubagents((list) => [...list, { name: `subagent_${list.length + 1}`, description: '', prompt: '', tools: [] }])}
                            >
                              添加子 Agent
                            </button>
                          </div>
                          {subagents.map((sub, idx) => {
                            const subTools = Array.isArray(sub.tools) ? (sub.tools as unknown[]).map(String) : []
                            return (
                              <div key={idx} className="flex flex-col gap-2 rounded-lg border border-[var(--line)] bg-[var(--bg)] p-2" data-testid={`deep-subagent-${idx}`}>
                                <div className="flex items-center justify-between text-[12px] text-[var(--muted)]">
                                  <span>子 Agent #{idx + 1}</span>
                                  <button type="button" className="text-[13px] text-rose-600" onClick={() => updateSubagents((list) => list.filter((_, i) => i !== idx))}>删除</button>
                                </div>
                                <div className="grid grid-cols-2 gap-2">
                                  <F label="名称（name）">
                                    <TextInput value={String(sub.name ?? '')} onChange={(v) => updateSubagents((list) => list.map((x, i) => (i === idx ? { ...x, name: v } : x)))} />
                                  </F>
                                  <F label="模型">
                                    <Select
                                      value={String(sub.model ?? '')}
                                      onChange={(v) => updateSubagents((list) => list.map((x, i) => (i === idx ? { ...x, model: v } : x)))}
                                      options={[{ value: '', label: '继承父节点' }, ...Object.keys(spec.models ?? {}).map((m) => ({ value: m, label: m }))]}
                                    />
                                  </F>
                                </div>
                                <F label="描述（description）" hint="主 Agent 据此决定何时委托">
                                  <TextInput value={String(sub.description ?? '')} onChange={(v) => updateSubagents((list) => list.map((x, i) => (i === idx ? { ...x, description: v } : x)))} />
                                </F>
                                <F label="提示词">
                                  <Select
                                    value={String(sub.prompt ?? '')}
                                    onChange={(v) => updateSubagents((list) => list.map((x, i) => (i === idx ? { ...x, prompt: v } : x)))}
                                    options={[{ value: '', label: '（无）' }, ...Object.keys(spec.prompts ?? {}).map((p) => ({ value: p, label: p }))]}
                                  />
                                </F>
                                <F label="工具">
                                  <ToolMultiSelect
                                    value={subTools}
                                    options={(spec.tools ?? []).map((t) => ({ id: t.id, type: t.type }))}
                                    onChange={(next) => updateSubagents((list) => list.map((x, i) => (i === idx ? { ...x, tools: next } : x)))}
                                  />
                                </F>
                              </div>
                            )
                          })}
                          {!subagents.length ? <div className="text-[13px] text-[var(--muted)]">暂无子 Agent</div> : null}
                        </div>

                        <div className="flex flex-col gap-2 border-t border-[var(--line)] pt-3">
                          <div className="flex items-center justify-between">
                            <span className="text-[13px] font-semibold text-[var(--ink)]">权限规则（permissions，first-match-wins）</span>
                            <button
                              type="button"
                              data-testid="deep-add-permission"
                              className="rounded-md bg-[var(--primary)] px-2 py-1 text-[13px] font-medium text-white"
                              onClick={() => updateNode({ permissions: [...permissions, { operations: ['read'], paths: ['/workspace/**'], mode: 'allow' }] })}
                            >
                              添加规则
                            </button>
                          </div>
                          {permissions.map((perm, idx) => {
                            const ops = Array.isArray(perm.operations) ? (perm.operations as unknown[]).map(String) : []
                            const paths = Array.isArray(perm.paths) ? (perm.paths as unknown[]).map(String) : []
                            return (
                              <div key={idx} className="flex flex-col gap-2 rounded-lg border border-[var(--line)] bg-[var(--bg)] p-2" data-testid={`deep-permission-${idx}`}>
                                <div className="flex items-center gap-3 text-[13px]">
                                  <label className="flex items-center gap-1">
                                    <input
                                      type="checkbox"
                                      checked={ops.includes('read')}
                                      onChange={(e) => {
                                        const next = e.target.checked ? [...new Set([...ops, 'read'])] : ops.filter((o) => o !== 'read')
                                        updatePermission(idx, { operations: next })
                                      }}
                                    />
                                    读
                                  </label>
                                  <label className="flex items-center gap-1">
                                    <input
                                      type="checkbox"
                                      checked={ops.includes('write')}
                                      onChange={(e) => {
                                        const next = e.target.checked ? [...new Set([...ops, 'write'])] : ops.filter((o) => o !== 'write')
                                        updatePermission(idx, { operations: next })
                                      }}
                                    />
                                    写
                                  </label>
                                  <span className="ml-auto" />
                                  <button type="button" className="text-[13px] text-rose-600" onClick={() => updateNode({ permissions: permissions.filter((_, i) => i !== idx) })}>删除</button>
                                </div>
                                <div className="grid grid-cols-[1fr_120px] gap-2">
                                  <TextInput
                                    mono
                                    placeholder="/workspace/**, /secrets/**"
                                    value={paths.join(', ')}
                                    onChange={(v) => updatePermission(idx, { paths: v.split(',').map((s) => s.trim()).filter(Boolean) })}
                                  />
                                  <Select
                                    value={String(perm.mode ?? 'allow')}
                                    onChange={(v) => updatePermission(idx, { mode: v })}
                                    options={[
                                      { value: 'allow', label: 'allow' },
                                      { value: 'deny', label: 'deny' },
                                      { value: 'interrupt', label: 'interrupt' },
                                    ]}
                                  />
                                </div>
                              </div>
                            )
                          })}
                          {!permissions.length ? <div className="text-[13px] text-[var(--muted)]">暂无权限规则（默认 allow）</div> : null}
                        </div>

                        <div className="flex flex-col gap-2 border-t border-[var(--line)] pt-3">
                          <div className="flex items-center justify-between">
                            <span className="text-[13px] font-semibold text-[var(--ink)]">Rubric 自评</span>
                            {rubric ? (
                              <button type="button" className="text-[13px] text-rose-600" onClick={() => updateNode({ rubric: null })}>移除 Rubric</button>
                            ) : (
                              <button
                                type="button"
                                data-testid="deep-add-rubric"
                                className="rounded-md bg-[var(--primary)] px-2 py-1 text-[13px] font-medium text-white"
                                onClick={() => updateNode({ rubric: { criteria: ['回答清晰'], max_iterations: 2 } })}
                              >
                                启用 Rubric
                              </button>
                            )}
                          </div>
                          {rubric ? (
                            <>
                              <F label="评审标准（每行一条）">
                                <TextInput
                                  rows={3}
                                  value={rubricCriteria.join('\n')}
                                  onChange={(v) => updateNode({ rubric: { ...rubric, criteria: v.split('\n').map((s) => s.trim()).filter(Boolean) } })}
                                />
                              </F>
                              <div className="grid grid-cols-2 gap-2">
                                <F label="最大迭代次数" hint="max_iterations">
                                  <TextInput
                                    type="number"
                                    value={String(rubric.max_iterations ?? 2)}
                                    onChange={(v) => updateNode({ rubric: { ...rubric, max_iterations: v === '' ? 0 : Number(v) } })}
                                  />
                                </F>
                                <F label="评审模型">
                                  <Select
                                    value={String(rubric.judge_model ?? '')}
                                    onChange={(v) => updateNode({ rubric: { ...rubric, judge_model: v } })}
                                    options={[{ value: '', label: '继承父节点模型' }, ...Object.keys(spec.models ?? {}).map((m) => ({ value: m, label: m }))]}
                                  />
                                </F>
                              </div>
                            </>
                          ) : null}
                        </div>

                        <div className="grid grid-cols-2 gap-2 border-t border-[var(--line)] pt-3">
                          <F label="技能（skills，逗号分隔）">
                            <TextInput
                              mono
                              value={skillsText}
                              placeholder="skl_research_writer"
                              onChange={(v) => updateNode({ skills: v.split(',').map((s) => s.trim()).filter(Boolean) })}
                            />
                          </F>
                          <F label="记忆文件（memory，逗号分隔）">
                            <TextInput
                              mono
                              value={memoryText}
                              placeholder="/workspace/AGENTS.md"
                              onChange={(v) => updateNode({ memory: v.split(',').map((s) => s.trim()).filter(Boolean) })}
                            />
                          </F>
                        </div>
                        <F label="interrupt_on" hint="工具名 → true/false/InterruptOnConfig（JSON）">
                          <JsonTextarea value={node.interrupt_on ?? {}} onChange={(v) => updateNode({ interrupt_on: (v as Record<string, unknown>) ?? {} })} rows={3} />
                        </F>
                      </Section>
                    )
                  })() : null}

                  {node.type === 'handoff' ? (
                    <Section title="转人工配置">
                      <div className="grid grid-cols-2 gap-3">
                        <F label="队列（queue）"><TextInput value={String((node as Record<string, unknown>).queue ?? '')} onChange={(v) => updateNode({ queue: v } as Partial<SpecNode>)} /></F>
                        <F label="原因（reason）"><TextInput value={String((node as Record<string, unknown>).reason ?? '')} onChange={(v) => updateNode({ reason: v } as Partial<SpecNode>)} /></F>
                      </div>
                      <F label="回复消息（message）"><TextInput rows={2} value={String((node as Record<string, unknown>).message ?? '')} onChange={(v) => updateNode({ message: v } as Partial<SpecNode>)} /></F>
                    </Section>
                  ) : null}

                  {node.type === 'retrieval' ? (() => {
                    const retrieverIds = [...new Set([...(spec.retrievers ?? []).map((r) => String(r.id)), ...((node.retrievers ?? []) as string[])])]
                    const retrieval = node as Record<string, unknown>
                    return (
                      <Section title="检索配置">
                        <F label="检索器（多选）" hint="引用「检索器」模块中的 id">
                          <ToolMultiSelect
                            testId="node-retrievers-multiselect"
                            optionPrefix="retriever-option"
                            placeholder="选择检索器（可多选）"
                            value={(node.retrievers ?? []) as string[]}
                            options={retrieverIds.map((id) => ({ id }))}
                            onChange={(next) => updateNode({ retrievers: next } as Partial<SpecNode>)}
                          />
                        </F>
                        <div className="grid grid-cols-3 gap-3">
                          <F label="查询来源（query_from）" hint="state 字段或模板">
                            <TextInput value={String(retrieval.query_from ?? 'last_user_message')} onChange={(v) => updateNode({ query_from: v } as Partial<SpecNode>)} />
                          </F>
                          <F label="top_k"><TextInput type="number" value={String(retrieval.top_k ?? '')} onChange={(v) => updateNode({ top_k: v === '' ? null : Number(v) } as Partial<SpecNode>)} /></F>
                          <F label="min_score"><TextInput type="number" value={String(retrieval.min_score ?? '')} onChange={(v) => updateNode({ min_score: v === '' ? null : Number(v) } as Partial<SpecNode>)} /></F>
                        </div>
                        <Switch checked={Boolean(retrieval.rerank)} onChange={(v) => updateNode({ rerank: v } as Partial<SpecNode>)} label="启用 rerank / 证据融合" />
                        <F label="融合配置（fusion JSON）" hint="enabled / alpha / beta / gamma / min_final_score / top_k">
                          <JsonTextarea value={retrieval.fusion ?? {}} onChange={(v) => updateNode({ fusion: v ?? null } as Partial<SpecNode>)} rows={4} />
                        </F>
                      </Section>
                    )
                  })() : null}

                  {node.type === 'condition' ? (
                    <Section title="条件配置">
                      <F label="表达式（expr）" hint="安全表达式，如 state.intent == 'account'">
                        <TextInput mono value={String((node as Record<string, unknown>).expr ?? '')} onChange={(v) => updateNode({ expr: v } as Partial<SpecNode>)} />
                      </F>
                      <F label="分支（cases JSON）" hint="[{ when, to }, ...]">
                        <JsonTextarea value={(node as Record<string, unknown>).cases ?? []} onChange={(v) => updateNode({ cases: Array.isArray(v) ? v : [] } as Partial<SpecNode>)} rows={4} />
                      </F>
                    </Section>
                  ) : null}

                  {node.type === 'subgraph' ? (
                    <Section title="子图配置">
                      <F label="子图引用（ref）" hint="引用 spec.subgraphs 中的 id">
                        <Select
                          value={String((node as Record<string, unknown>).ref ?? '')}
                          onChange={(v) => updateNode({ ref: v || null } as Partial<SpecNode>)}
                          options={[{ value: '', label: '（未选择）' }, ...(((spec.subgraphs ?? []) as Array<Record<string, unknown>>).map((sg) => ({ value: String(sg.id ?? ''), label: String(sg.id ?? '') })))]}
                        />
                      </F>
                    </Section>
                  ) : null}

                  {node.type === 'router' ? (
                    <Section title="路由规则（Router）" testId="router-rules-editor">
                      <F label="路由模式（mode）" hint="llm_rules / keyword / expr">
                        <Select
                          value={String((node as Record<string, unknown>).mode ?? 'llm_rules')}
                          onChange={(v) => updateNode({ mode: v } as Partial<SpecNode>)}
                          options={['llm_rules', 'keyword', 'expr'].map((m) => ({ value: m, label: m }))}
                        />
                      </F>
                      <div className="flex items-center justify-between">
                        <F label="默认分支" hint="未命中任何规则时">
                          <Select
                            value={node.default ?? ''}
                            onChange={(v) => updateNode({ default: v || null })}
                            options={[{ value: '', label: '（未设置）' }, ...nodes.map((n) => ({ value: n.id, label: n.id }))]}
                          />
                        </F>
                        <button
                          className="mt-5 flex-none rounded-md bg-[var(--primary)] px-2 py-1 text-[13px] font-medium text-white"
                          onClick={() => setRouterRules((rules) => [...rules, { when: '', to: nodes[0]?.id ?? '', priority: 0 }])}
                        >
                          添加规则
                        </button>
                      </div>
                      <div className="flex flex-col gap-2">
                        {(node.rules ?? []).map((rule, i) => (
                          <div key={i} className="flex flex-col gap-2 rounded-lg border border-[var(--line)] bg-[var(--bg)] p-2">
                            <div className="flex items-center justify-between text-[12px] text-[var(--muted)]">
                              <span>规则 #{i + 1}</span>
                              <button className="text-[13px] text-rose-600" onClick={() => setRouterRules((rules) => rules.filter((_, idx) => idx !== i))}>删除</button>
                            </div>
                            <TextInput
                              placeholder="when（自然语言规则）"
                              value={rule.when ?? ''}
                              onChange={(v) => setRouterRules((rules) => rules.map((r, idx) => (idx === i ? { ...r, when: v } : r)))}
                            />
                            <div className="grid grid-cols-[1fr_76px] gap-2">
                              <Select
                                value={rule.to ?? ''}
                                onChange={(v) => setRouterRules((rules) => rules.map((r, idx) => (idx === i ? { ...r, to: v } : r)))}
                                options={[{ value: '', label: '目标节点' }, ...nodes.map((n) => ({ value: n.id, label: n.id }))]}
                              />
                              <TextInput
                                type="number"
                                placeholder="优先级"
                                value={String(rule.priority ?? 0)}
                                onChange={(v) => setRouterRules((rules) => rules.map((r, idx) => (idx === i ? { ...r, priority: Number(v) } : r)))}
                              />
                            </div>
                          </div>
                        ))}
                        {!(node.rules ?? []).length ? <div className="text-[13px] text-[var(--muted)]">暂无规则：未命中时走默认分支</div> : null}
                      </div>
                    </Section>
                  ) : null}

                  {edgesJson}
                </div>
              </div>
            </>
          ) : (
            <div className="p-4 text-[13px] text-[var(--muted)]">在画布中选择节点或边进行编辑。</div>
          )}
        </div>
      ) : null}
    </div>
  )
}
