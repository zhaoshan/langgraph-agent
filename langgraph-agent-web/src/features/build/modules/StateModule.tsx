import { useEffect, useState } from 'react'

import type { StateChannel } from '../../../shared/api/types'
import { JsonTextarea } from '../../../shared/ui/JsonTextarea'
import { F, Select, TextInput, inputCls } from '../../../shared/ui/fields'
import { ensureCoreChannels } from '../presets'
import type { ModuleProps } from './types'

const TYPES = ['messages', 'string', 'number', 'integer', 'boolean', 'object', 'list', 'dict']
const REDUCERS = ['', 'append', 'replace', 'merge', 'add_messages']

export default function StateModule({ spec, update }: ModuleProps) {
  const channels = spec.state?.channels ?? []
  const [selectedName, setSelectedName] = useState(channels[0]?.name ?? '')
  const [search, setSearch] = useState('')

  useEffect(() => {
    if (channels.length && !channels.some((c) => c.name === selectedName)) setSelectedName(channels[0].name)
    if (!channels.length && selectedName) setSelectedName('')
  }, [channels, selectedName])

  const setChannels = (mutator: (list: StateChannel[]) => StateChannel[]) => {
    update((d) => {
      d.state = d.state ?? {}
      d.state.channels = mutator(structuredClone(d.state.channels ?? []))
    })
  }

  const current = channels.find((c) => c.name === selectedName)
  const currentIdx = channels.findIndex((c) => c.name === selectedName)
  const updateChannel = (patch: Partial<StateChannel>) => {
    if (currentIdx < 0) return
    setChannels((list) => list.map((c, idx) => (idx === currentIdx ? { ...c, ...patch } : c)))
  }
  const filtered = search.trim()
    ? channels.filter((c) => c.name.toLowerCase().includes(search.trim().toLowerCase()) || (c.description ?? '').toLowerCase().includes(search.trim().toLowerCase()))
    : channels

  return (
    <div className="flex min-h-0 flex-1 overflow-hidden">
      <div className="flex w-[308px] flex-none flex-col border-r border-[var(--line)] bg-[var(--surface)]">
        <div className="flex flex-none flex-col gap-2 border-b border-[var(--line)] p-3">
          <div className="flex items-center justify-between">
            <span className="text-[13px] font-semibold text-[var(--ink)]">状态通道（State Channels）</span>
            <span className="rounded-full bg-[var(--bg)] px-1.5 text-[10px] text-[var(--muted)]">{channels.length}</span>
          </div>
          <input className={`${inputCls} h-[28px] text-[12px]`} placeholder="搜索通道名 / 描述" value={search} onChange={(e) => setSearch(e.target.value)} />
          <div className="flex gap-1.5">
            <button
              className="h-[26px] flex-1 rounded-md bg-[var(--primary)] px-2 text-[11px] font-medium text-white"
              onClick={() => {
                let n = channels.length + 1
                while (channels.some((c) => c.name === `channel_${n}`)) n += 1
                const name = `channel_${n}`
                setChannels((list) => [...list, { name, type: 'string', reducer: '', description: '' }])
                setSelectedName(name)
              }}
            >
              ＋ 添加通道
            </button>
            <button
              className="h-[26px] flex-1 rounded-md border border-[var(--primary-line)] bg-[var(--primary-weak)] px-2 text-[11px] font-medium text-[var(--primary)]"
              onClick={() => update((d) => { ensureCoreChannels(d) })}
            >
              补全核心通道预设
            </button>
          </div>
        </div>
        <div className="flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto p-2">
          {filtered.map((ch) => {
            const active = ch.name === selectedName
            return (
              <button
                key={ch.name}
                data-testid={`channel-item-${ch.name}`}
                className={`flex flex-col gap-1 rounded-lg border px-2.5 py-2 text-left text-[12px] transition-colors ${
                  active ? 'border-[var(--primary-line)] bg-[var(--primary-weak)]' : 'border-transparent hover:border-[var(--line)] hover:bg-[var(--bg)]'
                }`}
                onClick={() => setSelectedName(ch.name)}
              >
                <div className="flex items-center gap-1.5">
                  <span className={`min-w-0 flex-1 truncate font-mono text-[11px] font-medium ${active ? 'text-[var(--primary)]' : 'text-[var(--ink)]'}`}>{ch.name}</span>
                  <span className="flex-none rounded bg-[var(--bg)] px-1 text-[10px] text-[var(--muted)]">{ch.type}</span>
                </div>
                <div className="flex items-center gap-1.5 text-[10px] text-[var(--muted)]">
                  {ch.reducer ? <span className="rounded border border-[var(--line)] px-1">{ch.reducer}</span> : <span>no reducer</span>}
                  <span className="min-w-0 truncate">{ch.description || '无描述'}</span>
                </div>
              </button>
            )
          })}
          {!filtered.length ? <div className="px-2 py-3 text-[12px] text-[var(--muted)]">无匹配通道</div> : null}
        </div>
      </div>

      <div className="min-w-0 flex-1 overflow-y-auto bg-[var(--bg)] p-4">
        {current ? (
          <div className="flex flex-col gap-3 rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4">
            <div className="flex items-start justify-between gap-2">
              <div>
                <div className="font-mono text-[13px] font-semibold text-[var(--ink)]">{current.name}</div>
                <div className="mt-0.5 text-[11px] text-[var(--muted)]">
                  节点返回该字段的局部更新，LangGraph 按 reducer 合并到 State。
                </div>
              </div>
              <button className="text-[12px] text-rose-600 hover:underline" onClick={() => setChannels((list) => list.filter((_, idx) => idx !== currentIdx))}>
                删除通道
              </button>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <F label="名称" hint="state 字段名">
                <TextInput
                  value={current.name}
                  onChange={(v) => {
                    const next = v
                    setChannels((list) => list.map((c, idx) => (idx === currentIdx ? { ...c, name: next } : c)))
                    setSelectedName(next)
                  }}
                />
              </F>
              <F label="类型">
                <Select value={current.type} onChange={(v) => updateChannel({ type: v })} options={TYPES.map((t) => ({ value: t, label: t }))} />
              </F>
            </div>
            <F label="Reducer" hint="多个节点写同一字段时的合并规则">
              <Select
                value={current.reducer ?? ''}
                onChange={(v) => updateChannel({ reducer: v })}
                options={REDUCERS.map((r) => ({ value: r, label: r || '(default / replace)' }))}
              />
            </F>
            <F label="描述">
              <TextInput value={current.description ?? ''} onChange={(v) => updateChannel({ description: v })} />
            </F>
            <F label="默认值" hint="JSON（null 表示未设置）">
              <JsonTextarea
                value={current.default ?? null}
                onChange={(v) => updateChannel({ default: v === null || v === undefined ? undefined : v })}
                rows={4}
              />
            </F>
          </div>
        ) : (
          <div className="text-[13px] text-[var(--muted)]">暂无状态通道，请添加或点击「补全核心通道预设」。</div>
        )}
      </div>
    </div>
  )
}
