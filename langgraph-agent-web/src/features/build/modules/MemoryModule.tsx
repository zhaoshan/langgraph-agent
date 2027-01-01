import { JsonTextarea } from '../../../shared/ui/JsonTextarea'
import type { ModuleProps } from './types'

export default function MemoryModule({ spec, update }: ModuleProps) {
  const memory = (spec.memory ?? {}) as Record<string, unknown>
  const interrupts = (spec.interrupts ?? {}) as Record<string, unknown>
  return (
    <div className="min-h-0 flex-1 overflow-y-auto bg-[var(--bg)] p-4">
      <div className="flex w-full max-w-[820px] flex-col gap-4 self-start">
        <section className="rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4">
          <h2 className="mb-1 text-[15px] font-semibold text-[var(--ink)]">长期记忆与 Checkpointer（memory）</h2>
          <p className="mb-3 text-[13px] leading-relaxed text-[var(--muted)]">
            配置短期 checkpointer（durability）、长期 Store（namespaces / ttl_days）与 long_term 记忆定义。当前工具 store_memory / memory_search 需在节点或 Agent 中显式调用；long_term 自动绑定与 TTL 清理仍在待办中。
          </p>
          <JsonTextarea value={memory} onChange={(v) => update((d) => { d.memory = (v as Record<string, unknown>) ?? {} })} rows={12} />
        </section>
        <section className="rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4">
          <h2 className="mb-1 text-[15px] font-semibold text-[var(--ink)]">人工中断默认策略（interrupts）</h2>
          <p className="mb-3 text-[13px] leading-relaxed text-[var(--muted)]">
            default_timeout_seconds / on_timeout 用于 human 审批超时策略（超时调度在阶段 4 完整落地）。
          </p>
          <JsonTextarea value={interrupts} onChange={(v) => update((d) => { d.interrupts = (v as Record<string, unknown>) ?? {} })} rows={5} />
        </section>
      </div>
    </div>
  )
}
