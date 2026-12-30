import { useState } from 'react'

import type { ModuleProps } from './types'

const inputCls = 'rounded-md border border-[var(--line)] bg-white px-2 py-1 text-[13px]'

export default function BasicsModule({ spec, update }: ModuleProps) {
  const [newModelKey, setNewModelKey] = useState('')
  const agent = spec.agent ?? {}
  const models = spec.models ?? {}

  return (
    <div className="flex flex-col gap-5">
      <section className="rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4">
        <h2 className="mb-3 text-[14px] font-semibold">基础信息</h2>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          <label className="flex flex-col gap-1 text-[12px] text-[var(--ink-2)]">
            名称
            <input
              data-testid="agent-name"
              className={inputCls}
              value={agent.name ?? ''}
              onChange={(e) => update((d) => { d.agent = { ...(d.agent ?? {}), name: e.target.value } })}
            />
          </label>
          <label className="flex flex-col gap-1 text-[12px] text-[var(--ink-2)]">
            默认语言
            <input
              className={inputCls}
              value={agent.default_language ?? 'zh-CN'}
              onChange={(e) => update((d) => { d.agent = { ...(d.agent ?? {}), default_language: e.target.value } })}
            />
          </label>
          <label className="flex flex-col gap-1 text-[12px] text-[var(--ink-2)] md:col-span-2">
            描述
            <textarea
              className={inputCls}
              rows={2}
              value={agent.description ?? ''}
              onChange={(e) => update((d) => { d.agent = { ...(d.agent ?? {}), description: e.target.value } })}
            />
          </label>
          <label className="flex flex-col gap-1 text-[12px] text-[var(--ink-2)] md:col-span-2">
            标签（逗号分隔）
            <input
              className={inputCls}
              value={(agent.tags ?? []).join(', ')}
              onChange={(e) => update((d) => { d.agent = { ...(d.agent ?? {}), tags: e.target.value.split(',').map((s) => s.trim()).filter(Boolean) } })}
            />
          </label>
          <label className="flex flex-col gap-1 text-[12px] text-[var(--ink-2)]">
            Agent ID（只读）
            <input className={`${inputCls} bg-slate-50 font-mono`} readOnly value={agent.id ?? ''} />
          </label>
        </div>
      </section>

      <section className="rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-[14px] font-semibold">模型</h2>
          <div className="flex items-center gap-2">
            <input className={inputCls} placeholder="新模型键名（如 default）" value={newModelKey} onChange={(e) => setNewModelKey(e.target.value)} />
            <button
              className="rounded-md bg-indigo-600 px-2.5 py-1 text-[12px] text-white disabled:opacity-50"
              disabled={!newModelKey.trim() || Boolean(models[newModelKey])}
              onClick={() => {
                const key = newModelKey.trim()
                update((d) => { d.models = { ...(d.models ?? {}), [key]: { provider: 'openai', name: 'gpt-4.1-mini', temperature: 0.2, max_tokens: 2048 } } })
                setNewModelKey('')
              }}
            >
              添加模型
            </button>
          </div>
        </div>
        <div className="flex flex-col gap-2">
          {Object.entries(models).map(([key, cfg]) => (
            <div key={key} className="grid grid-cols-1 gap-2 rounded-lg border border-[var(--line)] p-2 md:grid-cols-5">
              <div className="font-mono text-[12px] text-[var(--ink-2)]">{key}</div>
              <input
                className={inputCls}
                placeholder="provider"
                value={cfg.provider ?? ''}
                onChange={(e) => update((d) => { d.models = { ...(d.models ?? {}), [key]: { ...(d.models?.[key] ?? {}), provider: e.target.value } } })}
              />
              <input
                className={inputCls}
                placeholder="model name"
                value={cfg.name ?? ''}
                onChange={(e) => update((d) => { d.models = { ...(d.models ?? {}), [key]: { ...(d.models?.[key] ?? {}), name: e.target.value } } })}
              />
              <input
                className={inputCls}
                type="number"
                placeholder="temperature"
                value={cfg.temperature ?? 0.2}
                onChange={(e) => update((d) => { d.models = { ...(d.models ?? {}), [key]: { ...(d.models?.[key] ?? {}), temperature: Number(e.target.value) } } })}
              />
              <div className="flex gap-2">
                <input
                  className={`${inputCls} w-full`}
                  type="number"
                  placeholder="max_tokens"
                  value={cfg.max_tokens ?? 2048}
                  onChange={(e) => update((d) => { d.models = { ...(d.models ?? {}), [key]: { ...(d.models?.[key] ?? {}), max_tokens: Number(e.target.value) } } })}
                />
                <button
                  className="text-[12px] text-rose-600"
                  onClick={() => update((d) => { if (d.models) delete d.models[key] })}
                >
                  删除
                </button>
              </div>
            </div>
          ))}
        </div>
      </section>
    </div>
  )
}
