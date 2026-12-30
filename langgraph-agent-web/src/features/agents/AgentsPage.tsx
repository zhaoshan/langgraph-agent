import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'

import { ApiError } from '../../shared/api/client'
import type { AgentSpecDoc, AgentSummary } from '../../shared/api/types'
import { createAgent, deleteAgent, listAgents } from './api'

const inputCls = 'rounded-md border border-[var(--line)] bg-white px-2 py-1.5 text-[13px]'

export default function AgentsPage() {
  const navigate = useNavigate()
  const [agents, setAgents] = useState<AgentSummary[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [importText, setImportText] = useState('')

  const reload = async () => {
    setLoading(true)
    try {
      const res = await listAgents()
      setAgents(res.agents)
      setError('')
    } catch (e) {
      setError(e instanceof ApiError ? `${e.code}: ${e.message}` : String(e))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void reload()
  }, [])

  const createNew = async () => {
    let spec: AgentSpecDoc | undefined
    if (importText.trim()) {
      try {
        spec = JSON.parse(importText) as AgentSpecDoc
      } catch {
        setError('导入 JSON 格式无效')
        return
      }
    }
    try {
      const agent = await createAgent({ name: name.trim() || '未命名 Agent', description, spec })
      navigate(`/agents/${agent.agent_id}/build`)
    } catch (e) {
      setError(e instanceof ApiError ? `${e.code}: ${e.message}` : String(e))
    }
  }

  return (
    <div className="mx-auto flex max-w-5xl flex-col gap-5 p-6">
      <header>
        <h1 className="text-[18px] font-semibold">Agents</h1>
        <p className="text-[13px] text-[var(--ink-2)]">创建 Agent（空白/导入 JSON），进入构建工作台编排与试跑。</p>
      </header>
      {error ? <div className="rounded-md bg-rose-50 px-3 py-1.5 text-[12px] text-rose-700">{error}</div> : null}

      <section className="rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4">
        <h2 className="mb-3 text-[14px] font-semibold">新建 Agent</h2>
        <div className="grid grid-cols-1 gap-2 md:grid-cols-3">
          <input className={inputCls} placeholder="名称" value={name} onChange={(e) => setName(e.target.value)} />
          <input className={`${inputCls} md:col-span-2`} placeholder="描述" value={description} onChange={(e) => setDescription(e.target.value)} />
          <textarea className={`${inputCls} font-mono text-[12px] md:col-span-3`} rows={4} placeholder="可选：粘贴 agent-spec JSON 导入（留空则创建空白草稿）" value={importText} onChange={(e) => setImportText(e.target.value)} />
        </div>
        <button data-testid="create-agent" className="mt-3 rounded-md bg-indigo-600 px-3 py-1.5 text-[13px] text-white" onClick={() => void createNew()}>
          创建并打开工作台
        </button>
      </section>

      <section className="rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4">
        <h2 className="mb-3 text-[14px] font-semibold">全部 Agents</h2>
        {loading ? <div className="text-[13px] text-[var(--muted)]">加载中…</div> : null}
        {!loading && !agents.length ? <div className="text-[13px] text-[var(--muted)]">暂无 Agent，先创建一个。</div> : null}
        <div className="flex flex-col gap-2">
          {agents.map((a) => (
            <div key={a.agent_id} className="flex flex-wrap items-center gap-3 rounded-lg border border-[var(--line)] p-3">
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2 text-[13px] font-medium">
                  {a.name || a.agent_id}
                  <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] text-[var(--ink-2)]">
                    {a.published_version ? `v${a.published_version}` : '未发布'}
                  </span>
                </div>
                <div className="truncate text-[12px] text-[var(--ink-2)]">{a.description || '—'}</div>
                <div className="font-mono text-[11px] text-[var(--muted)]">{a.agent_id}</div>
              </div>
              <Link to={`/agents/${a.agent_id}/build`} className="rounded-md border border-[var(--line)] px-2.5 py-1 text-[12px]">构建</Link>
              <Link to={`/agents/${a.agent_id}/playground`} className="rounded-md border border-[var(--line)] px-2.5 py-1 text-[12px]">试跑</Link>
              <Link to={`/agents/${a.agent_id}/versions`} className="rounded-md border border-[var(--line)] px-2.5 py-1 text-[12px]">版本</Link>
              <Link to={`/agents/${a.agent_id}/eval`} className="rounded-md border border-[var(--line)] px-2.5 py-1 text-[12px]">评测</Link>
              <button
                className="text-[12px] text-rose-600"
                onClick={async () => {
                  if (!window.confirm(`确认删除 ${a.name || a.agent_id}？`)) return
                  await deleteAgent(a.agent_id)
                  await reload()
                }}
              >
                删除
              </button>
            </div>
          ))}
        </div>
      </section>
    </div>
  )
}
