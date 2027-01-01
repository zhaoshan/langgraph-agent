import { useState } from 'react'

import { ApiError } from '../../shared/api/client'
import { createAgent, type AgentTemplate } from './api'
import ModalShell from './ModalShell'

function errText(e: unknown): string {
  if (e instanceof ApiError) return `${e.code}: ${e.message}`
  return e instanceof Error ? e.message : String(e)
}

export default function TemplateAgentModal({ templates, loading, loadError, onClose, onCreated }: {
  templates: AgentTemplate[]
  loading: boolean
  loadError: string
  onClose: () => void
  onCreated: (agentId: string) => void
}) {
  const [creatingId, setCreatingId] = useState('')
  const [error, setError] = useState('')

  const createFromTemplate = async (tpl: AgentTemplate) => {
    if (creatingId) return
    setCreatingId(tpl.id)
    setError('')
    try {
      const agent = await createAgent({ name: tpl.name, description: tpl.description, spec: structuredClone(tpl.spec) })
      onCreated(agent.agent_id)
    } catch (e) {
      setError(errText(e))
      setCreatingId('')
    }
  }

  return (
    <ModalShell
      title="从模板创建 Agent"
      description="预置可运行模板：创建后直接进入构建工作台，可继续修改或试跑。"
      width="w-[760px]"
      onClose={onClose}
      testId="template-agent-modal"
    >
      {error ? <div role="alert" className="mt-3 rounded-md bg-rose-50 px-3 py-2 text-[13px] text-rose-700">{error}</div> : null}
      <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2" data-testid="agent-templates">
        {loading ? <div className="text-[14px] text-[var(--muted)]">模板加载中…</div> : null}
        {!loading && loadError ? <div role="alert" className="text-[14px] text-rose-600">模板目录加载失败：{loadError}</div> : null}
        {!loading && !loadError && templates.map((tpl) => {
          const nodes = tpl.spec?.graph?.nodes?.length ?? 0
          return (
            <button
              key={tpl.id}
              type="button"
              data-testid={`agent-template-${tpl.id}`}
              disabled={creatingId !== ''}
              className="flex cursor-pointer flex-col items-start gap-2 rounded-xl border border-[var(--line)] bg-[var(--bg)] p-4 text-left transition-colors hover:border-[var(--primary-line)] hover:bg-[var(--primary-weak)]/40 disabled:opacity-60"
              onClick={() => void createFromTemplate(tpl)}
            >
              <div className="flex w-full items-center gap-2">
                <span className="min-w-0 flex-1 truncate text-[15px] font-semibold text-[var(--ink)]">{tpl.name}</span>
                <span className="flex-none rounded bg-[var(--surface)] px-1.5 py-0.5 font-mono text-[11px] text-[var(--muted)]">{tpl.id}</span>
              </div>
              <span className="text-[13px] leading-relaxed text-[var(--muted)]">{tpl.description}</span>
              <span className="mt-auto flex w-full items-center gap-2 pt-1 text-[12px] text-[var(--muted)]">
                <span>{nodes} 个节点</span>
                {(tpl.tags ?? []).map((tag) => <span key={tag} className="rounded-full border border-[var(--line)] px-1.5 py-0.5">{tag}</span>)}
                <span className="ml-auto font-medium text-[var(--primary)]">{creatingId === tpl.id ? '创建中…' : '使用模板 →'}</span>
              </span>
            </button>
          )
        })}
        {!loading && !loadError && !templates.length ? <div className="text-[14px] text-[var(--muted)]">暂无可用模板。</div> : null}
      </div>
    </ModalShell>
  )
}
