import { F, Select, TextInput } from '../../../shared/ui/fields'
import type { ModuleProps } from './types'

export default function RuntimeModule({ spec, update }: ModuleProps) {
  const rt = spec.runtime ?? {}
  const setRt = (patch: Record<string, unknown>) => update((d) => { d.runtime = { ...(d.runtime ?? {}), ...patch } })
  return (
    <div className="min-h-0 flex-1 overflow-y-auto bg-[var(--bg)] p-4">
      <div className="max-w-[720px] rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4">
        <h2 className="mb-1 text-[14px] font-semibold text-[var(--ink)]">运行设置</h2>
        <p className="mb-4 text-[12px] text-[var(--muted)]">Run 级执行约束；未填写时使用 runtime 默认值（环境变量 DEFAULT_RECURSION_LIMIT 等）。</p>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          <F label="durability" hint="checkpoint 写入时机">
            <Select
              value={rt.durability ?? 'async'}
              onChange={(v) => setRt({ durability: v })}
              options={['async', 'sync', 'exit'].map((d) => ({ value: d, label: d }))}
            />
          </F>
          <F label="recursion_limit" hint="图最大步数（防循环）">
            <TextInput type="number" value={String(rt.recursion_limit ?? '')} onChange={(v) => setRt({ recursion_limit: v === '' ? null : Number(v) })} />
          </F>
          <F label="run_timeout_seconds">
            <TextInput type="number" value={String(rt.run_timeout_seconds ?? 120)} onChange={(v) => setRt({ run_timeout_seconds: Number(v) })} />
          </F>
          <F label="max_concurrency">
            <TextInput type="number" value={String(rt.max_concurrency ?? 4)} onChange={(v) => setRt({ max_concurrency: Number(v) })} />
          </F>
        </div>
      </div>
    </div>
  )
}
