import { useState } from 'react'

import { ApiError } from '../../shared/api/client'
import { createAgent } from './api'
import ModalShell from './ModalShell'

const inputCls = 'h-[36px] w-full rounded-md border border-[var(--line-strong)] bg-[var(--bg)] px-2.5 text-[14px] text-[var(--ink)] outline-none focus:border-[var(--primary)]'

function errText(e: unknown): string {
  if (e instanceof ApiError) return `${e.code}: ${e.message}`
  return e instanceof Error ? e.message : String(e)
}

export default function CreateAgentModal({ onClose, onCreated }: {
  onClose: () => void
  onCreated: (agentId: string) => void
}) {
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const canCreate = name.trim().length > 0 && !busy

  const submit = async () => {
    if (!canCreate) return
    setBusy(true)
    setError('')
    try {
      const agent = await createAgent({ name: name.trim(), description: description.trim() })
      onCreated(agent.agent_id)
    } catch (e) {
      setError(errText(e))
      setBusy(false)
    }
  }

  return (
    <ModalShell
      title="新建 Agent"
      description="创建空白草稿后进入构建工作台，逐步配置提示词、图编排、状态通道与工具。"
      onClose={onClose}
      testId="create-agent-modal"
    >
      <form
        data-testid="create-agent-form"
        className="mt-4 flex flex-col gap-3.5"
        onSubmit={(e) => { e.preventDefault(); void submit() }}
      >
        <label className="flex flex-col gap-1.5 text-[14px] font-medium text-[var(--ink-2)]">
          Agent 名称 <span className="text-rose-600">*</span>
          <input
            autoFocus
            data-testid="create-agent-name"
            className={inputCls}
            placeholder="如：提前结清助手"
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1.5 text-[14px] font-medium text-[var(--ink-2)]">
          描述（可选）
          <textarea
            data-testid="create-agent-desc"
            className="min-h-[84px] w-full resize-y rounded-md border border-[var(--line-strong)] bg-[var(--bg)] p-2.5 text-[14px] text-[var(--ink)] outline-none focus:border-[var(--primary)]"
            placeholder="说明这个 Agent 的业务目标与适用场景"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
        </label>
        {error ? <div role="alert" className="rounded-md bg-rose-50 px-3 py-2 text-[13px] text-rose-700">{error}</div> : null}
        <div className="mt-1 flex items-center justify-end gap-2 border-t border-[var(--line)] pt-4">
          <button type="button" data-testid="create-agent-cancel" className="h-[34px] cursor-pointer rounded-md border border-[var(--line-strong)] px-3.5 text-[14px] text-[var(--ink-2)] hover:bg-[var(--bg)]" onClick={onClose}>取消</button>
          <button type="submit" data-testid="create-agent-submit" disabled={!canCreate} className="h-[34px] cursor-pointer rounded-md bg-[var(--primary)] px-4 text-[14px] font-medium text-white disabled:cursor-not-allowed disabled:opacity-50">
            {busy ? '创建中…' : '创建并进入构建'}
          </button>
        </div>
      </form>
    </ModalShell>
  )
}
