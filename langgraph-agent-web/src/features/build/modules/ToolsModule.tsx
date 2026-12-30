import { useState } from 'react'

import { JsonTextarea } from '../../../shared/ui/JsonTextarea'
import type { ModuleProps } from './types'

const inputCls = 'rounded-md border border-[var(--line)] bg-white px-2 py-1 text-[12px]'

export default function ToolsModule({ spec, update }: ModuleProps) {
  const tools = spec.tools ?? []
  const [newId, setNewId] = useState('')
  const [selectedId, setSelectedId] = useState(tools[0]?.id ?? '')
  const current = tools.find((t) => t.id === selectedId) ?? tools[0]

  const updateTool = (patch: Record<string, unknown>) => {
    if (!current) return
    update((d) => {
      const target = (d.tools ?? []).find((t) => t.id === current.id)
      if (target) Object.assign(target, patch)
    })
  }

  return (
    <div className="flex gap-4">
      <div className="w-56 flex-none rounded-xl border border-[var(--line)] bg-[var(--surface)] p-3">
        <div className="mb-2 text-[13px] font-semibold">工具</div>
        <div className="mb-2 flex flex-col gap-1">
          {tools.map((t) => (
            <button key={t.id} className={`flex items-center justify-between rounded-md px-2 py-1 text-left text-[12px] ${t.id === current?.id ? 'bg-indigo-50 text-indigo-700' : 'hover:bg-slate-100'}`} onClick={() => setSelectedId(t.id)}>
              <span className="truncate font-mono">{t.id}</span>
              <span className="text-[10px] text-[var(--muted)]">{t.type || 'builtin'}</span>
            </button>
          ))}
        </div>
        <div className="flex gap-1 border-t border-[var(--line)] pt-2">
          <input className={`${inputCls} w-full`} placeholder="工具 id" value={newId} onChange={(e) => setNewId(e.target.value)} />
          <button
            className="rounded-md bg-indigo-600 px-2 py-1 text-[12px] text-white disabled:opacity-50"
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
      {current ? (
        <div className="min-w-0 flex-1 rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4">
          <div className="mb-3 flex items-center justify-between">
            <div className="font-mono text-[13px] font-semibold">{current.id}</div>
            <button className="text-[12px] text-rose-600" onClick={() => update((d) => { d.tools = (d.tools ?? []).filter((t) => t.id !== current.id) })}>删除工具</button>
          </div>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            <label className="flex flex-col gap-1 text-[12px] text-[var(--ink-2)]">
              名称
              <input className={inputCls} value={current.name ?? ''} onChange={(e) => updateTool({ name: e.target.value })} />
            </label>
            <label className="flex flex-col gap-1 text-[12px] text-[var(--ink-2)]">
              类型
              <select className={inputCls} value={current.type ?? 'builtin'} onChange={(e) => updateTool({ type: e.target.value })}>
                {['builtin', 'http', 'mcp', 'skill'].map((t) => <option key={t} value={t}>{t}</option>)}
              </select>
            </label>
            <label className="flex flex-col gap-1 text-[12px] text-[var(--ink-2)] md:col-span-2">
              描述
              <input className={inputCls} value={current.description ?? ''} onChange={(e) => updateTool({ description: e.target.value })} />
            </label>
            <label className="flex flex-col gap-1 text-[12px] text-[var(--ink-2)]">
              timeout_seconds
              <input className={inputCls} type="number" value={current.timeout_seconds ?? ''} onChange={(e) => updateTool({ timeout_seconds: e.target.value === '' ? null : Number(e.target.value) })} />
            </label>
            <div className="flex items-center gap-4 pt-5 text-[12px]">
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={Boolean(current.consequential)} onChange={(e) => updateTool({ consequential: e.target.checked })} />
                敏感操作（consequential）
              </label>
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={Boolean(current.approval_required)} onChange={(e) => updateTool({ approval_required: e.target.checked })} />
                需要审批
              </label>
            </div>
            <div className="flex flex-col gap-1 text-[12px] text-[var(--ink-2)]">
              config（JSON）
              <JsonTextarea value={current.config ?? {}} onChange={(v) => updateTool({ config: (v as Record<string, unknown>) ?? {} })} rows={5} />
            </div>
            <div className="flex flex-col gap-1 text-[12px] text-[var(--ink-2)]">
              input_schema（JSON）
              <JsonTextarea value={current.input_schema ?? {}} onChange={(v) => updateTool({ input_schema: (v as Record<string, unknown>) ?? {} })} rows={5} />
            </div>
          </div>
        </div>
      ) : (
        <div className="flex-1 rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4 text-[13px] text-[var(--muted)]">暂无工具。</div>
      )}
    </div>
  )
}
