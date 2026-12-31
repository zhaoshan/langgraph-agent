import { useEffect, useMemo, useState } from 'react'

import { JsonTextarea } from '../../../shared/ui/JsonTextarea'
import { F, Select, Switch, TextInput, inputCls } from '../../../shared/ui/fields'
import type { ModuleProps } from './types'

const TOOL_TYPES = ['builtin', 'http', 'mcp', 'skill']

export default function ToolsModule({ spec, update }: ModuleProps) {
  const tools = spec.tools ?? []
  const [newId, setNewId] = useState('')
  const [selectedId, setSelectedId] = useState(tools[0]?.id ?? '')
  const [search, setSearch] = useState('')

  useEffect(() => {
    if (tools.length && !tools.some((t) => t.id === selectedId)) setSelectedId(tools[0].id)
    if (!tools.length && selectedId) setSelectedId('')
  }, [tools, selectedId])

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

  return (
    <div className="flex min-h-0 flex-1 overflow-hidden">
      <div className="flex w-[280px] flex-none flex-col border-r border-[var(--line)] bg-[var(--surface)]">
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
                  <span className="flex-none rounded bg-[var(--bg)] px-1 text-[10px] text-[var(--muted)]">{t.type || 'builtin'}</span>
                </div>
                <div className="truncate text-[11px] text-[var(--muted)]">{t.description || t.name || '无描述'}</div>
              </button>
            )
          })}
          {!filtered.length ? <div className="px-2 py-3 text-[12px] text-[var(--muted)]">暂无工具</div> : null}
        </div>
        <div className="flex flex-none gap-1.5 border-t border-[var(--line)] p-3">
          <input className={`${inputCls} h-[28px] min-w-0 flex-1 text-[12px]`} placeholder="工具 id" value={newId} onChange={(e) => setNewId(e.target.value)} />
          <button
            className="h-[28px] flex-none rounded-md bg-[var(--primary)] px-2 text-[12px] font-medium text-white disabled:opacity-50"
            disabled={!newId.trim() || tools.some((t) => t.id === newId.trim())}
            onClick={() => {
              const id = newId.trim()
              update((d) => { d.tools = [...(d.tools ?? []), { id, name: id, description: '', type: 'builtin', config: {}, input_schema: { type: 'object', properties: {} }, consequential: false, approval_required: false }] })
              setSelectedId(id)
              setNewId('')
            }}
          >
            添加
          </button>
        </div>
      </div>

      <div className="min-w-0 flex-1 overflow-y-auto bg-[var(--bg)] p-4">
        {current ? (
          <div className="flex flex-col gap-3 rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4">
            <div className="flex items-start justify-between gap-2">
              <div>
                <div className="font-mono text-[13px] font-semibold text-[var(--ink)]">{current.id}</div>
                <div className="mt-0.5 text-[11px] text-[var(--muted)]">节点通过 tools 列表按 id 引用；agent 节点由模型决定调用时机。</div>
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
            <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
              <F label="config" hint="JSON">
                <JsonTextarea value={current.config ?? {}} onChange={(v) => updateTool({ config: (v as Record<string, unknown>) ?? {} })} rows={6} />
              </F>
              <F label="input_schema" hint="JSON Schema">
                <JsonTextarea value={current.input_schema ?? {}} onChange={(v) => updateTool({ input_schema: (v as Record<string, unknown>) ?? {} })} rows={6} />
              </F>
            </div>
          </div>
        ) : (
          <div className="text-[13px] text-[var(--muted)]">暂无工具，请在左侧添加。</div>
        )}
      </div>
    </div>
  )
}
