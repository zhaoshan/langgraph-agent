import type { ModuleProps } from './types'

const inputCls = 'rounded-md border border-[var(--line)] bg-white px-2 py-1 text-[12px]'

export default function RuntimeModule({ spec, update }: ModuleProps) {
  const rt = spec.runtime ?? {}
  const setRt = (patch: Record<string, unknown>) => update((d) => { d.runtime = { ...(d.runtime ?? {}), ...patch } })
  return (
    <div className="rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4">
      <h2 className="mb-3 text-[14px] font-semibold">运行设置</h2>
      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        <label className="flex flex-col gap-1 text-[12px] text-[var(--ink-2)]">
          durability
          <select className={inputCls} value={rt.durability ?? 'async'} onChange={(e) => setRt({ durability: e.target.value })}>
            {['async', 'sync', 'exit'].map((d) => <option key={d} value={d}>{d}</option>)}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-[12px] text-[var(--ink-2)]">
          recursion_limit
          <input className={inputCls} type="number" value={rt.recursion_limit ?? ''} onChange={(e) => setRt({ recursion_limit: e.target.value === '' ? null : Number(e.target.value) })} />
        </label>
        <label className="flex flex-col gap-1 text-[12px] text-[var(--ink-2)]">
          run_timeout_seconds
          <input className={inputCls} type="number" value={rt.run_timeout_seconds ?? 120} onChange={(e) => setRt({ run_timeout_seconds: Number(e.target.value) })} />
        </label>
        <label className="flex flex-col gap-1 text-[12px] text-[var(--ink-2)]">
          max_concurrency
          <input className={inputCls} type="number" value={rt.max_concurrency ?? 4} onChange={(e) => setRt({ max_concurrency: Number(e.target.value) })} />
        </label>
      </div>
    </div>
  )
}
