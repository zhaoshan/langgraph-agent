import { JsonTextarea } from '../../../shared/ui/JsonTextarea'
import type { ModuleProps } from './types'

export default function GuardrailsModule({ spec, update }: ModuleProps) {
  const guardrails = (spec.guardrails ?? {}) as Record<string, unknown>
  const contextSchema = ((spec.state?.context_schema ?? { fields: [] }) as Record<string, unknown>)
  const metadata = (spec.metadata ?? {}) as Record<string, unknown>
  return (
    <div className="min-h-0 flex-1 overflow-y-auto bg-[var(--bg)] p-4">
      <div className="flex w-full max-w-[820px] flex-col gap-4 self-start">
        <section className="rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4">
          <h2 className="mb-1 text-[15px] font-semibold text-[var(--ink)]">输入/输出护栏（guardrails）</h2>
          <p className="mb-3 text-[13px] leading-relaxed text-[var(--muted)]">
            input/output 护栏规则（moderation / prompt_injection / pii / forbidden_phrases）。运行时尚无护栏执行器，当前配置会随 Spec 保存并在后续阶段生效。
          </p>
          <JsonTextarea value={guardrails} onChange={(v) => update((d) => { d.guardrails = (v as Record<string, unknown>) ?? {} })} rows={12} />
        </section>
        <section className="rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4">
          <h2 className="mb-1 text-[15px] font-semibold text-[var(--ink)]">上下文 Schema（state.context_schema）</h2>
          <p className="mb-3 text-[13px] leading-relaxed text-[var(--muted)]">
            定义线程级上下文变量字段（如 tenant_id / user_id / channel / locale）；编译时生成 LangGraph context_schema。
          </p>
          <JsonTextarea value={contextSchema} onChange={(v) => update((d) => { d.state = { ...(d.state ?? { channels: [] }), context_schema: (v as Record<string, unknown>) ?? {} } })} rows={8} />
        </section>
        <section className="rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4">
          <h2 className="mb-1 text-[15px] font-semibold text-[var(--ink)]">元数据（metadata）</h2>
          <JsonTextarea value={metadata} onChange={(v) => update((d) => { d.metadata = (v as Record<string, unknown>) ?? {} })} rows={4} />
        </section>
      </div>
    </div>
  )
}
