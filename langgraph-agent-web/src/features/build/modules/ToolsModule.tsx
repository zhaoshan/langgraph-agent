import { useEffect, useMemo, useState } from 'react'

import type { AgentSpecDoc, ToolDef } from '../../../shared/api/types'
import { JsonTextarea } from '../../../shared/ui/JsonTextarea'
import { F, Select, Switch, TextInput, inputCls } from '../../../shared/ui/fields'
import {
  listBuiltinTools,
  listPlatformTools,
  resolveAgentTools,
  type BuiltinTool,
  type PlatformTool,
  type ToolRefInfo,
} from '../../platform'
import type { ModuleProps } from './types'

const TOOL_TYPES = ['builtin', 'http', 'mcp', 'skill']

function uniqueToolId(base: string, tools: ToolDef[]): string {
  const clean = base.replace(/[^A-Za-z0-9_.:-]+/g, '_') || 'tool'
  if (!tools.some((t) => t.id === clean)) return clean
  let i = 2
  while (tools.some((t) => t.id === `${clean}_${i}`)) i += 1
  return `${clean}_${i}`
}

export default function ToolsModule({ spec, update, agentId }: ModuleProps) {
  const tools = spec.tools ?? []
  const [newId, setNewId] = useState('')
  const [selectedId, setSelectedId] = useState(tools[0]?.id ?? '')
  const [search, setSearch] = useState('')
  const [platformTools, setPlatformTools] = useState<PlatformTool[]>([])
  const [builtinTools, setBuiltinTools] = useState<BuiltinTool[]>([])
  const [refInfo, setRefInfo] = useState<Record<string, ToolRefInfo>>({})
  const [resolvedSpec, setResolvedSpec] = useState<AgentSpecDoc | null>(null)
  const [refFindings, setRefFindings] = useState<string[]>([])
  const [addPlatformId, setAddPlatformId] = useState('')
  const [addBuiltinId, setAddBuiltinId] = useState('')

  useEffect(() => {
    if (tools.length && !tools.some((t) => t.id === selectedId)) setSelectedId(tools[0].id)
    if (!tools.length && selectedId) setSelectedId('')
  }, [tools, selectedId])

  useEffect(() => {
    let alive = true
    void listPlatformTools()
      .then((res) => {
        if (!alive) return
        const list = (res.tools ?? []).filter((t) => t.enabled !== false)
        setPlatformTools(list)
        setAddPlatformId((prev) => prev || list[0]?.id || '')
      })
      .catch(() => { /* 忽略：未配置平台工具时仍可编辑内联工具 */ })
    void listBuiltinTools()
      .then((res) => {
        if (!alive) return
        setBuiltinTools(res.tools ?? [])
        setAddBuiltinId((prev) => prev || res.tools?.[0]?.id || '')
      })
      .catch(() => { /* ignore */ })
    return () => { alive = false }
  }, [])

  const hasRefs = useMemo(() => tools.some((t) => Boolean(t.ref)), [tools])
  useEffect(() => {
    if (!agentId || !hasRefs) {
      setRefInfo({})
      setResolvedSpec(null)
      setRefFindings([])
      return
    }
    let alive = true
    void resolveAgentTools(agentId)
      .then((res) => {
        if (!alive) return
        setRefInfo(Object.fromEntries((res.tool_refs ?? []).map((r) => [r.id, r])))
        setResolvedSpec(res.spec)
        setRefFindings((res.findings ?? []).map((f) => `${f.code}: ${f.message}`))
      })
      .catch(() => { if (alive) { setRefInfo({}); setResolvedSpec(null) } })
    return () => { alive = false }
  }, [agentId, hasRefs, tools])

  const current = tools.find((t) => t.id === selectedId)
  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase()
    if (!q) return tools
    return tools.filter((t) => t.id.toLowerCase().includes(q) || (t.name ?? '').toLowerCase().includes(q))
  }, [tools, search])

  const updateTool = (patch: Record<string, unknown>) => {
    if (!current) return
    update((d) => {
      const target = (d.tools ?? []).find((t) => t.id === current.id)
      if (target) Object.assign(target, patch)
    })
  }

  const syncRefs = () => {
    // resolve 预览在 tools 变化时自动刷新
  }

  const addPlatformRef = () => {
    const p = platformTools.find((x) => x.id === addPlatformId)
    if (!p) return
    const id = uniqueToolId(p.id, tools)
    update((d) => {
      d.tools = [...(d.tools ?? []), { id, name: p.name, ref: p.id, ref_version: p.version }]
    })
    setSelectedId(id)
  }

  const addBuiltin = () => {
    const b = builtinTools.find((x) => x.id === addBuiltinId)
    if (!b) return
    const id = uniqueToolId(b.id, tools)
    update((d) => {
      d.tools = [...(d.tools ?? []), { ...structuredClone(b), id }]
    })
    setSelectedId(id)
  }

  const addCustom = () => {
    const id = newId.trim()
    if (!id || tools.some((t) => t.id === id)) return
    update((d) => {
      d.tools = [
        ...(d.tools ?? []),
        { id, name: id, description: '', type: 'http', config: {}, input_schema: { type: 'object', properties: {} }, consequential: false, approval_required: false },
      ]
    })
    setSelectedId(id)
    setNewId('')
  }

  const upgradeRef = () => {
    if (!current?.ref) return
    const info = refInfo[current.id]
    const target = info?.latest_version
    if (!target) return
    update((d) => {
      const targetTool = (d.tools ?? []).find((t) => t.id === current.id)
      if (targetTool) targetTool.ref_version = target
    })
    syncRefs()
  }

  const detachRef = () => {
    if (!current?.ref) return
    const resolvedTool = resolvedSpec?.tools?.find((t) => t.id === current.id)
    if (!resolvedTool) return
    update((d) => {
      const idx = (d.tools ?? []).findIndex((t) => t.id === current.id)
      if (idx >= 0) {
        const copyTool: Record<string, unknown> = { ...structuredClone(resolvedTool) }
        delete copyTool.ref
        delete copyTool.ref_version
        delete copyTool.overrides
        d.tools = (d.tools ?? []).map((t, i) => (i === idx ? (copyTool as ToolDef) : t))
      }
    })
  }

  return (
    <div className="flex min-h-0 flex-1 overflow-hidden">
      <div className="flex w-[300px] flex-none flex-col border-r border-[var(--line)] bg-[var(--surface)]">
        <div className="flex flex-none flex-col gap-2 border-b border-[var(--line)] p-3">
          <div className="flex items-center justify-between">
            <span className="text-[13px] font-semibold text-[var(--ink)]">工具</span>
            <span className="rounded-full bg-[var(--bg)] px-1.5 text-[10px] text-[var(--muted)]">{tools.length}</span>
          </div>
          <input className={`${inputCls} h-[28px] text-[12px]`} placeholder="搜索工具 id / 名称" value={search} onChange={(e) => setSearch(e.target.value)} />
        </div>
        <div className="flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto p-2">
          {filtered.map((t) => {
            const active = t.id === current?.id
            const info = refInfo[t.id]
            return (
              <button
                key={t.id}
                data-testid={`tool-item-${t.id}`}
                className={`flex flex-col gap-0.5 rounded-lg border px-2.5 py-2 text-left text-[12px] transition-colors ${
                  active ? 'border-[var(--primary-line)] bg-[var(--primary-weak)]' : 'border-transparent hover:border-[var(--line)] hover:bg-[var(--bg)]'
                }`}
                onClick={() => setSelectedId(t.id)}
              >
                <div className="flex items-center gap-1.5">
                  <span className={`min-w-0 flex-1 truncate font-mono text-[11px] font-medium ${active ? 'text-[var(--primary)]' : 'text-[var(--ink)]'}`}>{t.id}</span>
                  {t.ref ? (
                    <span className="flex-none rounded bg-[var(--primary-weak)] px-1 text-[10px] text-[var(--primary)]">
                      平台 v{t.ref_version ?? info?.latest_version ?? '?'}
                      {info?.update_available ? ' ↑' : ''}
                    </span>
                  ) : (
                    <span className="flex-none rounded bg-[var(--bg)] px-1 text-[10px] text-[var(--muted)]">{t.type || 'builtin'}</span>
                  )}
                </div>
                <div className="truncate text-[11px] text-[var(--muted)]">
                  {t.ref ? `引用 ${String(t.ref)}${t.overrides ? ' · 含覆盖' : ''}` : (t.description || t.name || '无描述')}
                </div>
              </button>
            )
          })}
          {!filtered.length ? <div className="px-2 py-3 text-[12px] text-[var(--muted)]">暂无工具</div> : null}
          {refFindings.length ? (
            <div className="mt-1 rounded-md border border-rose-200 bg-rose-50 p-2 text-[11px] text-rose-700" data-testid="tool-ref-findings">
              {refFindings.map((f, i) => <div key={i}>{f}</div>)}
            </div>
          ) : null}
        </div>
        <div className="flex flex-none flex-col gap-2 border-t border-[var(--line)] p-3">
          <div className="flex gap-1.5">
            <select data-testid="platform-tool-select" className={`${inputCls} h-[28px] min-w-0 flex-1 text-[11px]`} value={addPlatformId} disabled={!platformTools.length} onChange={(e) => setAddPlatformId(e.target.value)}>
              {!platformTools.length ? <option value="">暂无平台工具</option> : null}
              {platformTools.map((p) => <option key={p.id} value={p.id}>{p.name || p.id} v{p.version}</option>)}
            </select>
            <button data-testid="add-platform-tool" className="h-[28px] flex-none rounded-md border border-[var(--primary-line)] bg-[var(--primary-weak)] px-2 text-[11px] font-medium text-[var(--primary)] disabled:opacity-50" disabled={!addPlatformId} onClick={addPlatformRef}>引用平台</button>
          </div>
          <div className="flex gap-1.5">
            <select data-testid="builtin-tool-select" className={`${inputCls} h-[28px] min-w-0 flex-1 text-[11px]`} value={addBuiltinId} disabled={!builtinTools.length} onChange={(e) => setAddBuiltinId(e.target.value)}>
              {!builtinTools.length ? <option value="">暂无系统预置</option> : null}
              {builtinTools.map((b) => <option key={b.id} value={b.id}>{b.name || b.id}</option>)}
            </select>
            <button data-testid="add-builtin-tool" className="h-[28px] flex-none rounded-md border border-[var(--line)] px-2 text-[11px] disabled:opacity-50" disabled={!addBuiltinId} onClick={addBuiltin}>添加预置</button>
          </div>
          <div className="flex gap-1.5">
            <input className={`${inputCls} h-[28px] min-w-0 flex-1 text-[12px]`} placeholder="自定义工具 id" value={newId} onChange={(e) => setNewId(e.target.value)} />
            <button data-testid="add-custom-tool" className="h-[28px] flex-none rounded-md bg-[var(--primary)] px-2 text-[12px] font-medium text-white disabled:opacity-50" disabled={!newId.trim() || tools.some((t) => t.id === newId.trim())} onClick={addCustom}>添加自定义</button>
          </div>
        </div>
      </div>

      <div className="min-w-0 flex-1 overflow-y-auto bg-[var(--bg)] p-4">
        {current ? (
          current.ref ? (
            <div className="flex flex-col gap-3 rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4" data-testid="tool-ref-inspector">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="font-mono text-[13px] font-semibold text-[var(--ink)]">{current.id}</div>
                  <div className="mt-0.5 text-[11px] text-[var(--muted)]">平台工具引用（发布时固化为当前 Agent 版本快照；平台更新不会自动影响本 Agent）</div>
                </div>
                <div className="flex flex-none items-center gap-2">
                  {refInfo[current.id]?.update_available ? (
                    <button data-testid="upgrade-tool-ref" className="rounded-md bg-[var(--primary)] px-2 py-1 text-[12px] font-medium text-white" onClick={upgradeRef}>
                      升级到 v{refInfo[current.id]?.latest_version}
                    </button>
                  ) : null}
                  <button data-testid="detach-tool-ref" className="text-[12px] text-[var(--primary)] hover:underline" disabled={!resolvedSpec} onClick={detachRef}>转为自定义副本</button>
                  <button className="text-[12px] text-rose-600 hover:underline" onClick={() => update((d) => { d.tools = (d.tools ?? []).filter((t) => t.id !== current.id) })}>删除</button>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3 rounded-lg border border-[var(--line)] bg-[var(--bg)] p-3 text-[12px]">
                <div><div className="text-[11px] text-[var(--muted)]">平台工具</div><div className="font-mono">{String(current.ref)}</div></div>
                <div><div className="text-[11px] text-[var(--muted)]">固定版本</div><div className="font-mono">v{current.ref_version ?? refInfo[current.id]?.resolved_version ?? 'latest'}</div></div>
                <div><div className="text-[11px] text-[var(--muted)]">解析版本</div><div className="font-mono">v{refInfo[current.id]?.resolved_version ?? '—'}</div></div>
                <div><div className="text-[11px] text-[var(--muted)]">最新版本</div><div className="font-mono">v{refInfo[current.id]?.latest_version ?? '—'}</div></div>
              </div>
              {refInfo[current.id]?.update_available ? (
                <div className="rounded-md border border-amber-200 bg-[var(--warning-weak)] px-3 py-2 text-[12px] text-[var(--warning)]">
                  平台工具已发布新版本 v{refInfo[current.id]?.latest_version}（当前固定 v{current.ref_version ?? refInfo[current.id]?.resolved_version}），点击「升级到 v...」并保存/发布后生效。
                </div>
              ) : null}
              <F label="覆盖配置（overrides）" hint="仅允许覆盖 name/description/config/input_schema/timeout_seconds/retry/consequential/approval_required">
                <JsonTextarea
                  value={current.overrides ?? {}}
                  onChange={(v) => updateTool({ overrides: v && typeof v === 'object' && Object.keys(v as object).length ? v : undefined })}
                  rows={4}
                />
              </F>
            </div>
          ) : (
            <div className="flex flex-col gap-3 rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4" data-testid="tool-custom-inspector">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="font-mono text-[13px] font-semibold text-[var(--ink)]">{current.id}</div>
                  <div className="mt-0.5 text-[11px] text-[var(--muted)]">Agent 内联自定义工具（随当前 Agent 版本一起发布；业务自有 HTTP 服务在此维护）</div>
                </div>
                <button className="text-[12px] text-rose-600 hover:underline" onClick={() => update((d) => { d.tools = (d.tools ?? []).filter((t) => t.id !== current.id) })}>删除工具</button>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <F label="名称">
                  <TextInput value={current.name ?? ''} onChange={(v) => updateTool({ name: v })} />
                </F>
                <F label="类型">
                  <Select value={current.type ?? 'builtin'} onChange={(v) => updateTool({ type: v })} options={TOOL_TYPES.map((t) => ({ value: t, label: t }))} />
                </F>
              </div>
              <F label="描述" hint="模型据此判断何时调用">
                <TextInput value={current.description ?? ''} onChange={(v) => updateTool({ description: v })} />
              </F>
              <div className="grid grid-cols-2 items-end gap-3">
                <F label="timeout_seconds">
                  <TextInput type="number" value={String(current.timeout_seconds ?? '')} onChange={(v) => updateTool({ timeout_seconds: v === '' ? null : Number(v) })} />
                </F>
                <div className="flex flex-col gap-1.5">
                  <Switch checked={Boolean(current.consequential)} onChange={(v) => updateTool({ consequential: v })} label="敏感操作（consequential）" />
                  <Switch checked={Boolean(current.approval_required)} onChange={(v) => updateTool({ approval_required: v })} label="需要审批（人工 interrupt）" />
                </div>
              </div>
              <F label="retry" hint="JSON：{max_retries, backoff_ms}">
                <JsonTextarea value={current.retry ?? {}} onChange={(v) => updateTool({ retry: v && typeof v === 'object' && Object.keys(v as object).length ? v : null })} rows={3} />
              </F>
              <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
                <F label="config" hint="JSON">
                  <JsonTextarea value={current.config ?? {}} onChange={(v) => updateTool({ config: (v as Record<string, unknown>) ?? {} })} rows={6} />
                </F>
                <F label="input_schema" hint="JSON Schema">
                  <JsonTextarea value={current.input_schema ?? {}} onChange={(v) => updateTool({ input_schema: (v as Record<string, unknown>) ?? {} })} rows={6} />
                </F>
              </div>
            </div>
          )
        ) : (
          <div className="text-[13px] text-[var(--muted)]">暂无工具，可从平台工具引用、添加系统预置或新建自定义工具。</div>
        )}
      </div>
    </div>
  )
}
