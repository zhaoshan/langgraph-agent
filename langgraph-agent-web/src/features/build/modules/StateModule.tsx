import type { StateChannel } from '../../../shared/api/types'
import type { ModuleProps } from './types'

const inputCls = 'rounded-md border border-[var(--line)] bg-white px-2 py-1 text-[12px]'

export default function StateModule({ spec, update }: ModuleProps) {
  const channels = spec.state?.channels ?? []
  const setChannels = (mutator: (list: StateChannel[]) => StateChannel[]) => {
    update((d) => {
      d.state = d.state ?? {}
      d.state.channels = mutator(structuredClone(d.state.channels ?? []))
    })
  }

  return (
    <div className="rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-[14px] font-semibold">状态通道（State Channels）</h2>
        <button
          className="rounded-md bg-indigo-600 px-2.5 py-1 text-[12px] text-white"
          onClick={() => {
            let n = channels.length + 1
            while (channels.some((c) => c.name === `channel_${n}`)) n += 1
            setChannels((list) => [...list, { name: `channel_${n}`, type: 'string', reducer: '', description: '' }])
          }}
        >
          添加通道
        </button>
      </div>
      <table className="w-full text-left text-[12px]">
        <thead className="text-[var(--ink-2)]">
          <tr>
            <th className="py-1 pr-2">名称</th>
            <th className="py-1 pr-2">类型</th>
            <th className="py-1 pr-2">Reducer</th>
            <th className="py-1 pr-2">描述</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {channels.map((ch, i) => (
            <tr key={i} className="border-t border-[var(--line)]">
              <td className="py-1 pr-2">
                <input className={inputCls} value={ch.name} onChange={(e) => setChannels((list) => list.map((c, idx) => (idx === i ? { ...c, name: e.target.value } : c)))} />
              </td>
              <td className="py-1 pr-2">
                <select className={inputCls} value={ch.type} onChange={(e) => setChannels((list) => list.map((c, idx) => (idx === i ? { ...c, type: e.target.value } : c)))}>
                  {['messages', 'string', 'number', 'integer', 'boolean', 'object', 'list', 'dict'].map((t) => <option key={t} value={t}>{t}</option>)}
                </select>
              </td>
              <td className="py-1 pr-2">
                <select className={inputCls} value={ch.reducer ?? ''} onChange={(e) => setChannels((list) => list.map((c, idx) => (idx === i ? { ...c, reducer: e.target.value } : c)))}>
                  {['', 'append', 'replace', 'merge', 'add_messages'].map((r) => <option key={r} value={r}>{r || '(default)'}</option>)}
                </select>
              </td>
              <td className="py-1 pr-2">
                <input className={`${inputCls} w-full`} value={ch.description ?? ''} onChange={(e) => setChannels((list) => list.map((c, idx) => (idx === i ? { ...c, description: e.target.value } : c)))} />
              </td>
              <td>
                <button className="text-rose-600" onClick={() => setChannels((list) => list.filter((_, idx) => idx !== i))}>删除</button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
