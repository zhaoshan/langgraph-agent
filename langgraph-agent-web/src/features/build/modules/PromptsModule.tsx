import { useEffect, useState } from 'react'

import type { ModuleProps } from './types'

const inputCls = 'rounded-md border border-[var(--line)] bg-white px-2 py-1 text-[13px]'

export default function PromptsModule({ spec, update }: ModuleProps) {
  const prompts = spec.prompts ?? {}
  const keys = Object.keys(prompts)
  const [selected, setSelected] = useState<string>(keys[0] ?? '')
  const [newKey, setNewKey] = useState('')

  useEffect(() => {
    if (keys.length && !keys.includes(selected)) setSelected(keys[0])
    if (!keys.length && selected) setSelected('')
  }, [keys, selected])

  const current = selected ? prompts[selected] : undefined
  return (
    <div className="flex gap-4">
      <div className="w-52 flex-none rounded-xl border border-[var(--line)] bg-[var(--surface)] p-3">
        <div className="mb-2 text-[13px] font-semibold">提示词</div>
        <div className="flex flex-col gap-1">
          {keys.map((k) => (
            <button
              key={k}
              className={`rounded-md px-2 py-1 text-left text-[12px] ${k === selected ? 'bg-indigo-50 text-indigo-700' : 'hover:bg-slate-100'}`}
              onClick={() => setSelected(k)}
            >
              {k}
            </button>
          ))}
        </div>
        <div className="mt-3 flex gap-1">
          <input className={`${inputCls} w-full`} placeholder="新提示词键名" value={newKey} onChange={(e) => setNewKey(e.target.value)} />
          <button
            className="rounded-md bg-indigo-600 px-2 py-1 text-[12px] text-white disabled:opacity-50"
            disabled={!newKey.trim() || Boolean(prompts[newKey])}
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
      </div>
      <div className="min-w-0 flex-1 rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4">
        {current ? (
          <div className="flex flex-col gap-3">
            <div className="flex items-center justify-between">
              <div className="font-mono text-[13px] font-semibold">{selected}</div>
              <button
                className="text-[12px] text-rose-600"
                onClick={() => update((d) => { if (d.prompts) delete d.prompts[selected] })}
              >
                删除提示词
              </button>
            </div>
            <label className="flex flex-col gap-1 text-[12px] text-[var(--ink-2)]">
              名称
              <input
                className={inputCls}
                value={current.name ?? ''}
                onChange={(e) => update((d) => { d.prompts = { ...(d.prompts ?? {}), [selected]: { ...(d.prompts?.[selected] ?? {}), name: e.target.value } } })}
              />
            </label>
            <label className="flex flex-col gap-1 text-[12px] text-[var(--ink-2)]">
              模板（支持 {'{{var}}'} 插值）
              <textarea
                data-testid="prompt-template"
                className={`${inputCls} font-mono text-[12px]`}
                rows={12}
                value={current.template ?? ''}
                onChange={(e) => update((d) => { d.prompts = { ...(d.prompts ?? {}), [selected]: { ...(d.prompts?.[selected] ?? {}), template: e.target.value } } })}
              />
            </label>
          </div>
        ) : (
          <div className="text-[13px] text-[var(--muted)]">暂无提示词，请在左侧添加。</div>
        )}
      </div>
    </div>
  )
}
