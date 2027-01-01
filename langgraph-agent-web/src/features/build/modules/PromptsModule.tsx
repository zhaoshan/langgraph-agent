import { useEffect, useMemo, useState } from 'react'

import { F, TextInput, inputCls } from '../../../shared/ui/fields'
import { ensureDefaultPrompts } from '../presets'
import type { ModuleProps } from './types'

export default function PromptsModule({ spec, update }: ModuleProps) {
  const prompts = spec.prompts ?? {}
  const keys = Object.keys(prompts)
  const [selected, setSelected] = useState<string>(keys[0] ?? '')
  const [newKey, setNewKey] = useState('')
  const [search, setSearch] = useState('')

  useEffect(() => {
    if (keys.length && !keys.includes(selected)) setSelected(keys[0])
    if (!keys.length && selected) setSelected('')
  }, [keys, selected])

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase()
    if (!q) return keys
    return keys.filter((k) => k.toLowerCase().includes(q) || (prompts[k]?.name ?? '').toLowerCase().includes(q))
  }, [keys, prompts, search])

  const current = selected ? prompts[selected] : undefined
  const usedBy = (spec.graph?.nodes ?? []).filter((n) => n.prompt === selected).map((n) => n.id)

  return (
    <div className="flex min-h-0 flex-1 overflow-hidden">
      <div className="flex w-[288px] flex-none flex-col border-r border-[var(--line)] bg-[var(--surface)]">
        <div className="flex flex-none flex-col gap-2 border-b border-[var(--line)] p-3">
          <div className="flex items-center justify-between">
            <span className="text-[14px] font-semibold text-[var(--ink)]">提示词</span>
            <span className="rounded-full bg-[var(--bg)] px-1.5 text-[11px] text-[var(--muted)]">{keys.length}</span>
          </div>
          <input className={`${inputCls} h-[28px] text-[13px]`} placeholder="搜索键名 / 名称" value={search} onChange={(e) => setSearch(e.target.value)} />
        </div>
        <div className="flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto p-2">
          {filtered.map((k) => {
            const active = k === selected
            const p = prompts[k]
            return (
              <button
                key={k}
                data-testid={`prompt-item-${k}`}
                className={`flex flex-col gap-0.5 rounded-lg border px-2.5 py-2 text-left text-[13px] transition-colors ${
                  active ? 'border-[var(--primary-line)] bg-[var(--primary-weak)]' : 'border-transparent hover:border-[var(--line)] hover:bg-[var(--bg)]'
                }`}
                onClick={() => setSelected(k)}
              >
                <div className="flex items-center gap-1.5">
                  <span className={`truncate font-mono text-[12px] font-medium ${active ? 'text-[var(--primary)]' : 'text-[var(--ink)]'}`}>{k}</span>
                </div>
                <div className="truncate text-[12px] text-[var(--muted)]">{p?.name || '（未命名）'}</div>
                <div className="truncate text-[11px] text-[var(--muted)] opacity-80">{p?.template || '空模板'}</div>
              </button>
            )
          })}
          {!filtered.length ? <div className="px-2 py-3 text-[13px] text-[var(--muted)]">无匹配提示词</div> : null}
        </div>
        <div className="flex flex-none flex-col gap-2 border-t border-[var(--line)] p-3">
          <div className="flex gap-1.5">
            <input className={`${inputCls} h-[28px] min-w-0 flex-1 text-[13px]`} placeholder="新提示词键名" value={newKey} onChange={(e) => setNewKey(e.target.value)} />
            <button
              className="h-[28px] flex-none rounded-md bg-[var(--primary)] px-2 text-[13px] font-medium text-white disabled:opacity-50"
              disabled={!newKey.trim() || Boolean(prompts[newKey.trim()])}
              onClick={() => {
                const key = newKey.trim()
                update((d) => { d.prompts = { ...(d.prompts ?? {}), [key]: { name: key, template: '', variables: [] } } })
                setSelected(key)
                setNewKey('')
              }}
            >
              添加
            </button>
          </div>
          <button
            className="w-full rounded-md border border-[var(--primary-line)] bg-[var(--primary-weak)] px-2 py-1 text-[13px] font-medium text-[var(--primary)]"
            onClick={() => update((d) => { ensureDefaultPrompts(d) })}
          >
            补全默认提示词预设
          </button>
        </div>
      </div>

      <div className="min-w-0 flex-1 overflow-y-auto bg-[var(--bg)] p-4">
        {current ? (
          <div className="flex flex-col gap-3 rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4">
            <div className="flex items-start justify-between gap-2">
              <div>
                <div className="font-mono text-[14px] font-semibold text-[var(--ink)]">{selected}</div>
                <div className="mt-0.5 text-[12px] text-[var(--muted)]">
                  {usedBy.length ? `被节点使用：${usedBy.join(', ')}` : '暂未被节点引用'}
                </div>
              </div>
              <button
                className="text-[13px] text-rose-600 hover:underline"
                onClick={() => update((d) => { if (d.prompts) delete d.prompts[selected] })}
              >
                删除提示词
              </button>
            </div>
            <F label="名称" hint="仅用于展示">
              <TextInput
                value={current.name ?? ''}
                onChange={(v) => update((d) => { d.prompts = { ...(d.prompts ?? {}), [selected]: { ...(d.prompts?.[selected] ?? {}), name: v } } })}
              />
            </F>
            <F label="模板" hint="支持 {{var}} 插值">
              <TextInput
                testId="prompt-template"
                rows={14}
                mono
                value={current.template ?? ''}
                onChange={(v) => update((d) => { d.prompts = { ...(d.prompts ?? {}), [selected]: { ...(d.prompts?.[selected] ?? {}), template: v } } })}
              />
            </F>
            {Array.isArray(current.variables) && current.variables.length ? (
              <div className="flex flex-wrap items-center gap-1.5 text-[12px] text-[var(--muted)]">
                <span>变量：</span>
                {current.variables.map((v) => (
                  <span key={v} className="rounded bg-[var(--bg)] px-1.5 py-0.5 font-mono text-[var(--ink-2)]">{`{{${v}}}`}</span>
                ))}
              </div>
            ) : null}
          </div>
        ) : (
          <div className="text-[14px] text-[var(--muted)]">暂无提示词，请在左侧添加，或点击「补全默认提示词预设」。</div>
        )}
      </div>
    </div>
  )
}
