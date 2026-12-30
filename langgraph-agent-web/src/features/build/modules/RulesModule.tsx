import { useState } from 'react'

import type { BranchRule } from '../../../shared/api/types'
import type { ModuleProps } from './types'

const inputCls = 'rounded-md border border-[var(--line)] bg-white px-2 py-1 text-[12px]'

export default function RulesModule({ spec, update }: ModuleProps) {
  const nodes = spec.graph?.nodes ?? []
  const routers = nodes.filter((n) => n.type === 'router')
  const [selected, setSelected] = useState(routers[0]?.id ?? '')
  const current = routers.find((n) => n.id === selected) ?? routers[0]

  const setRules = (mutator: (rules: BranchRule[]) => BranchRule[]) => {
    if (!current) return
    update((d) => {
      const target = (d.graph?.nodes ?? []).find((n) => n.id === current.id)
      if (target) target.rules = mutator(structuredClone(target.rules ?? []))
    })
  }
  const setDefault = (value: string) => {
    if (!current) return
    update((d) => {
      const target = (d.graph?.nodes ?? []).find((n) => n.id === current.id)
      if (target) target.default = value || null
    })
  }

  if (!routers.length) {
    return <div className="rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4 text-[13px] text-[var(--muted)]">暂无 router 节点。请在图编辑器中添加 type=router 的节点。</div>
  }

  return (
    <div className="flex gap-4">
      <div className="w-52 flex-none rounded-xl border border-[var(--line)] bg-[var(--surface)] p-3">
        <div className="mb-2 text-[13px] font-semibold">Router 节点</div>
        {routers.map((r, idx) => (
          <button key={r.id} className={`block w-full rounded-md px-2 py-1 text-left text-[12px] ${r.id === current?.id ? 'bg-indigo-50 text-indigo-700' : 'hover:bg-slate-100'}`} onClick={() => setSelected(r.id)}>
            {r.title || r.id}
            {idx === 0 && !selected ? '' : ''}
          </button>
        ))}
      </div>
      {current ? (
        <div className="min-w-0 flex-1 rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4">
          <div className="mb-2 flex items-center justify-between">
            <div className="text-[13px] font-semibold">规则（{current.id}）</div>
            <button className="rounded-md bg-indigo-600 px-2 py-1 text-[12px] text-white" onClick={() => setRules((rules) => [...rules, { when: '', to: nodes[0]?.id ?? '', priority: 0 }])}>
              添加规则
            </button>
          </div>
          <div className="mb-2 flex items-center gap-2 text-[12px]">
            默认分支
            <select className={inputCls} value={current.default ?? ''} onChange={(e) => setDefault(e.target.value)}>
              <option value="">（未设置）</option>
              {nodes.map((n) => <option key={n.id} value={n.id}>{n.id}</option>)}
            </select>
          </div>
          <div className="flex flex-col gap-2">
            {(current.rules ?? []).map((rule, i) => (
              <div key={i} className="grid grid-cols-1 gap-2 rounded-lg border border-[var(--line)] p-2 md:grid-cols-12">
                <input className={`${inputCls} md:col-span-6`} placeholder="when（自然语言规则）" value={rule.when ?? ''} onChange={(e) => setRules((rules) => rules.map((r, idx) => (idx === i ? { ...r, when: e.target.value } : r)))} />
                <select className={`${inputCls} md:col-span-3`} value={rule.to ?? ''} onChange={(e) => setRules((rules) => rules.map((r, idx) => (idx === i ? { ...r, to: e.target.value } : r)))}>
                  <option value="">目标节点</option>
                  {nodes.map((n) => <option key={n.id} value={n.id}>{n.id}</option>)}
                </select>
                <input className={`${inputCls} md:col-span-2`} type="number" placeholder="priority" value={rule.priority ?? 0} onChange={(e) => setRules((rules) => rules.map((r, idx) => (idx === i ? { ...r, priority: Number(e.target.value) } : r)))} />
                <button className="text-[12px] text-rose-600 md:col-span-1" onClick={() => setRules((rules) => rules.filter((_, idx) => idx !== i))}>删除</button>
              </div>
            ))}
          </div>
        </div>
      ) : null}
    </div>
  )
}
