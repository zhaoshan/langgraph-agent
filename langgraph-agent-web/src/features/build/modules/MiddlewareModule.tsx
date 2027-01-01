import { useEffect, useState } from 'react'

import { JsonTextarea } from '../../../shared/ui/JsonTextarea'
import { F, Select, Switch, inputCls } from '../../../shared/ui/fields'
import type { ModuleProps } from './types'

const MIDDLEWARE_TYPES = [
  'summarization',
  'tool_error',
  'tool_retry',
  'model_retry',
  'model_fallback',
  'model_call_limit',
  'tool_call_limit',
  'pii',
  'context_editing',
  'human_in_the_loop',
]

const PRESETS: Record<string, Record<string, unknown>> = {
  summarization: { max_tokens_before_summary: 6000, messages_to_keep: 12 },
  tool_error: {},
  tool_retry: { max_retries: 2, on_failure: 'continue' },
  model_retry: { max_retries: 2 },
  model_fallback: { fallback_model: 'default' },
  model_call_limit: { max_calls: 20 },
  tool_call_limit: { max_calls: 20 },
  pii: { mode: 'mask' },
  context_editing: {},
  human_in_the_loop: { interrupt_on: {} },
}

export default function MiddlewareModule({ spec, update }: ModuleProps) {
  const list = (spec.middleware ?? []) as Array<Record<string, unknown>>
  const [selected, setSelected] = useState(0)
  const [newType, setNewType] = useState('summarization')
  useEffect(() => {
    if (!list.length && selected !== -1) setSelected(-1)
    else if (list.length && (selected < 0 || selected >= list.length)) setSelected(0)
  }, [list.length, selected])

  const updateItem = (mutator: (item: Record<string, unknown>) => void) => {
    update((d) => {
      d.middleware = d.middleware ?? []
      const item = (d.middleware as Array<Record<string, unknown>>)[selected]
      if (item) mutator(item)
    })
  }
  const add = () => {
    update((d) => {
      d.middleware = [...(d.middleware ?? []), { type: newType, ...structuredClone(PRESETS[newType] ?? {}) }]
    })
    setSelected(list.length)
  }
  const current = selected >= 0 ? list[selected] : undefined
  const enabled = current ? current.enabled !== false : true

  return (
    <div className="flex min-h-0 flex-1 overflow-hidden">
      <div className="flex w-[288px] flex-none flex-col border-r border-[var(--line)] bg-[var(--surface)]">
        <div className="flex flex-none flex-col gap-2 border-b border-[var(--line)] p-3">
          <div className="flex items-center justify-between">
            <span className="text-[14px] font-semibold text-[var(--ink)]">中间件</span>
            <span className="rounded-full bg-[var(--bg)] px-1.5 text-[11px] text-[var(--muted)]">{list.length}</span>
          </div>
          <div className="flex gap-1.5">
            <select className={`${inputCls} h-[28px] min-w-0 flex-1 text-[12px]`} value={newType} onChange={(e) => setNewType(e.target.value)}>
              {MIDDLEWARE_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
            </select>
            <button type="button" data-testid="middleware-add" className="h-[28px] flex-none rounded-md bg-[var(--primary)] px-2 text-[12px] font-medium text-white" onClick={add}>＋ 添加</button>
          </div>
          <div className="text-[12px] leading-relaxed text-[var(--muted)]">节点在「核心配置 → 中间件」勾选引用；同类型多条配置按节点声明匹配。</div>
        </div>
        <div className="flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto p-2">
          {list.map((m, i) => (
            <button key={i} type="button" data-testid={`middleware-item-${i}`} className={`flex cursor-pointer flex-col gap-0.5 rounded-lg border px-2.5 py-2 text-left text-[13px] ${selected === i ? 'border-[var(--primary-line)] bg-[var(--primary-weak)]' : 'border-transparent hover:border-[var(--line)] hover:bg-[var(--bg)]'}`} onClick={() => setSelected(i)}>
              <span className="flex items-center gap-1.5">
                <span className={`min-w-0 flex-1 truncate font-mono text-[12px] font-medium ${selected === i ? 'text-[var(--primary)]' : 'text-[var(--ink)]'}`}>{String(m.type ?? '')}</span>
                {m.enabled === false ? <span className="rounded bg-[var(--bg)] px-1 text-[11px] text-[var(--muted)]">停用</span> : null}
              </span>
              <span className="truncate text-[11px] text-[var(--muted)]">{JSON.stringify(m)}</span>
            </button>
          ))}
          {!list.length ? <div className="px-2 py-4 text-[13px] leading-relaxed text-[var(--muted)]">暂无中间件。可按需添加 summarization、tool_retry、pii 等配置；示例 Agent 已内置 8 条中间件配置。</div> : null}
        </div>
      </div>
      <div className="min-w-0 flex-1 overflow-y-auto bg-[var(--bg)] p-4">
        {current ? (
          <div className="flex w-full max-w-[820px] flex-col gap-3 self-start rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4" data-testid="middleware-inspector">
            <div className="flex items-start justify-between gap-2">
              <div>
                <div className="font-mono text-[14px] font-semibold text-[var(--ink)]">{String(current.type ?? '')}</div>
                <div className="mt-0.5 text-[12px] text-[var(--muted)]">中间件 #{selected + 1}</div>
              </div>
              <button type="button" className="text-[13px] text-rose-600 hover:underline" onClick={() => { update((d) => { d.middleware = (d.middleware ?? []).filter((_, idx) => idx !== selected) }); setSelected(Math.max(0, selected - 1)) }}>删除</button>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <F label="类型">
                <Select value={String(current.type ?? '')} onChange={(v) => updateItem((item) => { item.type = v })} options={MIDDLEWARE_TYPES.map((t) => ({ value: t, label: t }))} />
              </F>
              <div className="flex flex-col justify-end gap-1.5 pb-1">
                <Switch checked={enabled} onChange={(v) => updateItem((item) => { item.enabled = v })} label="启用" />
              </div>
            </div>
            <F label="配置（JSON）" hint="字段随中间件类型变化，如 max_tokens_before_summary / max_retries / interrupt_on">
              <JsonTextarea value={current} onChange={(v) => update((d) => { d.middleware = (d.middleware ?? []).map((m, idx) => (idx === selected ? { ...(v as Record<string, unknown>), type: String((v as Record<string, unknown>).type ?? m.type) } : m)) })} rows={10} />
            </F>
          </div>
        ) : (
          <div className="flex h-full items-center justify-center text-[14px] text-[var(--muted)]">选择左侧中间件进行配置，或点击「添加」创建。</div>
        )}
      </div>
    </div>
  )
}
