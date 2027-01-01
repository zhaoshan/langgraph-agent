import { useEffect, useState } from 'react'

import { JsonTextarea } from '../../../shared/ui/JsonTextarea'
import { F, Select, Switch, TextInput } from '../../../shared/ui/fields'
import type { ModuleProps } from './types'

const RETRIEVER_TYPES = ['vector', 'http', 'ragflow']

function emptyRetriever(id: string) {
  return { id, name: id, type: 'vector', config: { collection: '' }, top_k: 5, min_score: 0.3, rerank: false, global: false, status: 'active' }
}

export default function RetrieversModule({ spec, update }: ModuleProps) {
  const list = spec.retrievers ?? []
  const [selectedId, setSelectedId] = useState(String(list[0]?.id ?? ''))
  const [newId, setNewId] = useState('')
  useEffect(() => {
    if (list.length && !list.some((r) => String(r.id) === selectedId)) setSelectedId(String(list[0].id ?? ''))
    if (!list.length && selectedId) setSelectedId('')
  }, [list, selectedId])
  const current = list.find((r) => String(r.id) === selectedId)
  const updateRetriever = (patch: Record<string, unknown>) => {
    update((d) => {
      const target = d.retrievers?.find((r) => String(r.id) === selectedId)
      if (target) Object.assign(target, patch)
    })
  }
  const setList = (mutator: (rows: Array<Record<string, unknown>>) => Array<Record<string, unknown>>) => {
    update((d) => {
      d.retrievers = mutator(structuredClone(d.retrievers ?? []))
    })
  }

  return (
    <div className="flex min-h-0 flex-1 overflow-hidden">
      <div className="flex w-[288px] flex-none flex-col border-r border-[var(--line)] bg-[var(--surface)]">
        <div className="flex flex-none flex-col gap-2 border-b border-[var(--line)] p-3">
          <div className="flex items-center justify-between">
            <span className="text-[14px] font-semibold text-[var(--ink)]">检索器</span>
            <span className="rounded-full bg-[var(--bg)] px-1.5 text-[11px] text-[var(--muted)]">{list.length}</span>
          </div>
          <div className="flex gap-1.5">
            <input className="h-[28px] min-w-0 flex-1 rounded-md border border-[var(--line-strong)] bg-white px-2 text-[13px] outline-none" placeholder="检索器 id" value={newId} onChange={(e) => setNewId(e.target.value)} />
            <button type="button" data-testid="retriever-add" className="h-[28px] flex-none rounded-md bg-[var(--primary)] px-2 text-[12px] font-medium text-white disabled:opacity-50" disabled={!newId.trim() || list.some((r) => String(r.id) === newId.trim())} onClick={() => {
              const id = newId.trim()
              update((d) => { d.retrievers = [...(d.retrievers ?? []), emptyRetriever(id)] })
              setSelectedId(id); setNewId('')
            }}>＋ 添加</button>
          </div>
        </div>
        <div className="flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto p-2">
          {list.map((r) => {
            const active = String(r.id) === selectedId
            return (
              <button key={String(r.id)} type="button" data-testid={`retriever-item-${String(r.id)}`} className={`flex cursor-pointer flex-col gap-0.5 rounded-lg border px-2.5 py-2 text-left text-[13px] ${active ? 'border-[var(--primary-line)] bg-[var(--primary-weak)]' : 'border-transparent hover:border-[var(--line)] hover:bg-[var(--bg)]'}`} onClick={() => setSelectedId(String(r.id))}>
                <span className={`truncate font-mono text-[12px] font-medium ${active ? 'text-[var(--primary)]' : 'text-[var(--ink)]'}`}>{String(r.name || r.id)}</span>
                <span className="truncate text-[11px] text-[var(--muted)]">{String(r.type ?? 'vector')} · {String((r.config as Record<string, unknown> | undefined)?.collection ?? '')}</span>
              </button>
            )
          })}
          {!list.length ? <div className="px-2 py-4 text-[13px] leading-relaxed text-[var(--muted)]">暂无检索器。新增后可在 retrieval 节点和相关工具中引用。</div> : null}
        </div>
      </div>
      <div className="min-w-0 flex-1 overflow-y-auto bg-[var(--bg)] p-4">
        {current ? (
          <div className="flex w-full max-w-[820px] flex-col gap-3 self-start rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4" data-testid="retriever-inspector">
            <div className="flex items-start justify-between gap-2">
              <div>
                <div className="font-mono text-[14px] font-semibold text-[var(--ink)]">{String(current.id ?? '')}</div>
                <div className="mt-0.5 text-[12px] text-[var(--muted)]">被 retrieval 节点与 retriever 工具引用</div>
              </div>
              <button type="button" className="text-[13px] text-rose-600 hover:underline" onClick={() => { setList((rows) => rows.filter((r) => String(r.id) !== selectedId)); setSelectedId('') }}>删除</button>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <F label="名称"><TextInput value={String(current.name ?? '')} onChange={(v) => updateRetriever({ name: v })} /></F>
              <F label="类型"><Select value={String(current.type ?? 'vector')} onChange={(v) => updateRetriever({ type: v })} options={RETRIEVER_TYPES.map((t) => ({ value: t, label: t }))} /></F>
              <F label="top_k"><TextInput type="number" value={String(current.top_k ?? 5)} onChange={(v) => updateRetriever({ top_k: Number(v) })} /></F>
              <F label="min_score"><TextInput type="number" value={String(current.min_score ?? 0.3)} onChange={(v) => updateRetriever({ min_score: Number(v) })} /></F>
              <div className="flex flex-col justify-end gap-1.5 pb-1">
                <Switch checked={Boolean(current.rerank)} onChange={(v) => updateRetriever({ rerank: v })} label="启用 rerank / 证据融合" />
              </div>
              <div className="flex flex-col justify-end gap-1.5 pb-1">
                <Switch checked={Boolean(current.global)} onChange={(v) => updateRetriever({ global: v })} label="全局每轮触发（global）" />
              </div>
            </div>
            <F label="config（JSON）" hint="vector：{collection}；外部检索器：端点/密钥引用等">
              <JsonTextarea value={current.config ?? {}} onChange={(v) => updateRetriever({ config: (v as Record<string, unknown>) ?? {} })} rows={8} />
            </F>
          </div>
        ) : (
          <div className="flex h-full items-center justify-center text-[14px] text-[var(--muted)]">选择左侧检索器进行配置，或新增检索器。</div>
        )}
      </div>
    </div>
  )
}
