import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'

import { ApiError } from '../../shared/api/client'
import type { AgentDetail, RunRecord, Session, VersionList } from '../../shared/api/types'
import { getAgent, listAgentThreads, listThreadRuns, listVersions } from './api'

function errText(e: unknown): string {
  if (e instanceof ApiError) return `${e.code}: ${e.message}`
  return e instanceof Error ? e.message : String(e)
}

export default function AgentOverviewPage() {
  const { agentId = '' } = useParams<{ agentId: string }>()
  const [detail, setDetail] = useState<AgentDetail | null>(null)
  const [versions, setVersions] = useState<VersionList | null>(null)
  const [recentRuns, setRecentRuns] = useState<Array<RunRecord & { thread_id: string }>>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    if (!agentId) return
    setLoading(true)
    try {
      const [d, v, threadsRes] = await Promise.all([
        getAgent(agentId),
        listVersions(agentId),
        listAgentThreads(agentId).catch(() => ({ threads: [] as Session[] })),
      ])
      setDetail(d)
      setVersions(v)
      const threads = (threadsRes.threads ?? []).slice(0, 5)
      const runsResults = await Promise.allSettled(threads.map((t) => listThreadRuns(t.thread_id)))
      const runs: Array<RunRecord & { thread_id: string }> = []
      runsResults.forEach((r, idx) => {
        if (r.status !== 'fulfilled') return
        for (const run of r.value.runs ?? []) runs.push({ ...run, thread_id: run.thread_id || threads[idx].thread_id })
      })
      runs.sort((a, b) => (b.created_at || '').localeCompare(a.created_at || ''))
      setRecentRuns(runs.slice(0, 5))
      setError('')
    } catch (e) {
      setError(errText(e))
    } finally {
      setLoading(false)
    }
  }, [agentId])

  useEffect(() => { void load() }, [load])

  if (loading) return <div className="p-6 text-[14px] text-[var(--muted)]">加载 Agent 概览…</div>
  if (error && !detail) return <div role="alert" className="p-6 text-[14px] text-rose-600">加载失败：{error}</div>

  const publishedVersion = detail?.published?.version ?? detail?.published_version ?? null
  const versionList = versions?.versions ?? []

  return (
    <div className="mx-auto flex max-w-[980px] flex-col gap-4 p-6" data-testid="agent-overview">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h1 className="text-[19px] font-semibold text-[var(--ink)]">{detail?.name || agentId}</h1>
          <p className="mt-1 text-[14px] leading-relaxed text-[var(--ink-2)]">{detail?.description || '暂无描述'}</p>
          {(detail?.tags ?? []).length ? (
            <div className="mt-2 flex flex-wrap gap-1">
              {(detail?.tags ?? []).map((tag) => <span key={tag} className="rounded-full border border-[var(--line)] px-2 py-0.5 text-[12px] text-[var(--muted)]">{tag}</span>)}
            </div>
          ) : null}
        </div>
        <div className="flex flex-none flex-wrap gap-2">
          <Link to={`/agents/${agentId}/build`} data-testid="overview-go-build" className="inline-flex h-[32px] items-center rounded-md bg-[var(--primary)] px-3 text-[13px] font-medium text-white">继续编排</Link>
          <Link to={`/agents/${agentId}/playground`} className="inline-flex h-[32px] items-center rounded-md border border-[var(--line-strong)] px-3 text-[13px] text-[var(--ink-2)] hover:bg-[var(--bg)]">试跑</Link>
          <Link to={`/agents/${agentId}/versions`} className="inline-flex h-[32px] items-center rounded-md border border-[var(--line-strong)] px-3 text-[13px] text-[var(--ink-2)] hover:bg-[var(--bg)]">版本与发布</Link>
        </div>
      </header>

      <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
        <div className="rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4">
          <div className="text-[12px] text-[var(--muted)]">已发布版本</div>
          <div className="mt-1 text-[21px] font-semibold text-[var(--ink)]">{publishedVersion ? `v${publishedVersion}` : '未发布'}</div>
          <div className="mt-1 text-[12px] text-[var(--muted)]">{detail?.published?.published_at ? `发布于 ${detail.published.published_at}` : '发布后可被正式会话引用'}</div>
        </div>
        <div className="rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4">
          <div className="text-[12px] text-[var(--muted)]">草稿状态</div>
          <div className="mt-1 text-[21px] font-semibold text-[var(--ink)]">{detail?.has_unpublished_changes ? '有未发布更改' : '已同步'}</div>
          <div className="mt-1 truncate font-mono text-[12px] text-[var(--muted)]">{(detail?.draft_spec_hash || '').slice(0, 16) || '—'}</div>
        </div>
        <div className="rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4">
          <div className="text-[12px] text-[var(--muted)]">历史版本</div>
          <div className="mt-1 text-[21px] font-semibold text-[var(--ink)]">{versionList.length}</div>
          <div className="mt-1 text-[12px] text-[var(--muted)]">支持版本差异对比与回滚</div>
        </div>
      </div>

      <section className="rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4">
        <div className="mb-2 flex items-center justify-between">
          <h2 className="text-[14px] font-semibold text-[var(--ink)]">最近版本</h2>
          <Link to={`/agents/${agentId}/versions`} className="text-[13px] text-[var(--primary)] hover:underline">查看全部 →</Link>
        </div>
        <div className="flex flex-col gap-1" data-testid="overview-versions">
          {versionList.slice(0, 5).map((v) => (
            <div key={v.version} className="flex items-center gap-2 rounded-md bg-[var(--bg)] px-2.5 py-1.5 text-[13px]">
              <span className="font-mono font-medium">v{v.version}</span>
              {v.is_current ? <span className="rounded-full bg-emerald-100 px-1.5 py-0.5 text-[11px] text-emerald-700">当前</span> : null}
              <span className="min-w-0 flex-1 truncate font-mono text-[12px] text-[var(--muted)]">{v.spec_hash}</span>
              <span className="text-[12px] text-[var(--muted)]">{v.created_at}</span>
            </div>
          ))}
          {!versionList.length ? <div className="text-[13px] text-[var(--muted)]">暂无已发布版本，可在「构建」中完成校验后发布。</div> : null}
        </div>
      </section>

      <section className="rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4" data-testid="overview-recent-runs">
        <div className="mb-2 flex items-center justify-between">
          <h2 className="text-[14px] font-semibold text-[var(--ink)]">最近运行</h2>
          <Link to={`/agents/${agentId}/playground`} className="text-[13px] text-[var(--primary)] hover:underline">去试跑 →</Link>
        </div>
        <div className="flex flex-col gap-1">
          {recentRuns.map((run) => (
            <div key={`${run.thread_id}-${run.run_id}`} className="flex flex-wrap items-center gap-2 rounded-md bg-[var(--bg)] px-2.5 py-1.5 text-[13px]">
              <span className="font-mono text-[12px] font-medium">{run.run_id}</span>
              <span className="font-mono text-[11px] text-[var(--muted)]">thread={run.thread_id}</span>
              <span className={`rounded-full px-1.5 py-0.5 text-[11px] ${
                run.status === 'success' ? 'bg-emerald-50 text-emerald-700'
                  : run.status === 'error' || run.status === 'timeout' ? 'bg-rose-50 text-rose-700'
                    : run.status === 'interrupted' ? 'bg-[var(--warning-weak)] text-[var(--warning)]'
                      : 'bg-[var(--surface)] text-[var(--ink-2)]'
              }`}>{run.status}</span>
              <span className="ml-auto text-[12px] text-[var(--muted)]">{run.created_at}</span>
            </div>
          ))}
          {!recentRuns.length ? <div className="text-[13px] text-[var(--muted)]">暂无运行记录，点击「去试跑」发起第一次运行。</div> : null}
        </div>
      </section>
    </div>
  )
}
