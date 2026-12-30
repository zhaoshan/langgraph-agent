import { useCallback, useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'

import { ApiError } from '../../shared/api/client'
import type { AgentDetail, DiffResult, VersionList, VersionSummary } from '../../shared/api/types'
import { deleteVersion, diffAgent, getAgent, listVersions, publishAgent, rollbackAgent } from '../agents/api'

const selectCls = 'rounded-md border border-[var(--line)] bg-white px-2 py-1 text-[12px]'

function fmt(v: unknown): string {
  if (v === undefined) return '∅'
  if (typeof v === 'string') return v
  return JSON.stringify(v, null, 2)
}

export default function VersionsPage() {
  const { agentId } = useParams<{ agentId: string }>()
  const [detail, setDetail] = useState<AgentDetail | null>(null)
  const [versions, setVersions] = useState<VersionList | null>(null)
  const [diff, setDiff] = useState<DiffResult | null>(null)
  const [fromVer, setFromVer] = useState('published')
  const [toVer, setToVer] = useState('draft')
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const loadDiff = useCallback(async (from: string, to: string) => {
    if (!agentId) return
    try {
      const res = await diffAgent(agentId, from, to)
      setDiff(res)
      setError('')
    } catch (e) {
      setDiff(null)
      if (e instanceof ApiError && ['AGENT_NOT_PUBLISHED', 'VERSION_NOT_FOUND'].includes(e.code)) {
        setError('')
      } else {
        setError(e instanceof ApiError ? `${e.code}: ${e.message}` : String(e))
      }
    }
  }, [agentId])

  const load = useCallback(async () => {
    if (!agentId) return
    try {
      const [d, v] = await Promise.all([getAgent(agentId), listVersions(agentId)])
      setDetail(d)
      setVersions(v)
      await loadDiff(fromVer, toVer)
    } catch (e) {
      setError(e instanceof ApiError ? `${e.code}: ${e.message}` : String(e))
    }
  }, [agentId, fromVer, toVer, loadDiff])

  useEffect(() => {
    void load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [agentId])

  const publish = async () => {
    if (!agentId) return
    setBusy(true)
    setMessage('')
    setError('')
    try {
      const res = await publishAgent(agentId)
      setMessage(`已发布版本 ${res.version}`)
      await load()
    } catch (e) {
      setError(e instanceof ApiError ? `${e.code}: ${e.message}` : String(e))
    } finally {
      setBusy(false)
    }
  }

  const rollback = async (version: string) => {
    if (!agentId) return
    setBusy(true)
    try {
      await rollbackAgent(agentId, version)
      setMessage(`已回滚到版本 ${version}`)
      await load()
    } catch (e) {
      setError(e instanceof ApiError ? `${e.code}: ${e.message}` : String(e))
    } finally {
      setBusy(false)
    }
  }

  const removeVersion = async (version: string) => {
    if (!agentId) return
    try {
      await deleteVersion(agentId, version)
      setMessage(`已删除版本 ${version}`)
      await load()
    } catch (e) {
      setError(e instanceof ApiError ? `${e.code}: ${e.message}` : String(e))
    }
  }

  const versionOptions = versions?.versions ?? []
  const selectOpts = (allowDraft: boolean) => [
    { value: 'published', label: `published${versions?.published_version ? ` (${versions.published_version})` : ''}` },
    ...(allowDraft ? [{ value: 'draft', label: 'draft（当前草稿）' }] : []),
    ...versionOptions.map((v) => ({ value: v.version, label: `v${v.version}` })),
  ]

  return (
    <div className="mx-auto flex max-w-5xl flex-col gap-4 p-6">
      <header className="flex flex-wrap items-center gap-2">
        <div>
          <h1 className="text-[18px] font-semibold">版本与发布 · {detail?.name ?? agentId}</h1>
          <p className="text-[12px] text-[var(--ink-2)]">
            当前已发布：{versions?.published_version ? `v${versions.published_version}` : '未发布'}
            {detail?.has_unpublished_changes ? ' · 草稿有未发布更改' : ''}
          </p>
        </div>
        <button data-testid="publish-draft" className="ml-auto rounded-md bg-indigo-600 px-3 py-1.5 text-[13px] text-white disabled:opacity-50" disabled={busy} onClick={() => void publish()}>
          发布当前草稿
        </button>
      </header>
      {message ? <div data-testid="versions-message" className="rounded-md bg-emerald-50 px-3 py-1.5 text-[12px] text-emerald-700">{message}</div> : null}
      {error ? <div className="rounded-md bg-rose-50 px-3 py-1.5 text-[12px] text-rose-700">{error}</div> : null}

      <section className="rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4">
        <h2 className="mb-2 text-[14px] font-semibold">已发布版本</h2>
        <table className="w-full text-left text-[12px]">
          <thead className="text-[var(--ink-2)]">
            <tr><th className="py-1">版本</th><th>状态</th><th>spec_hash</th><th>创建时间</th><th /></tr>
          </thead>
          <tbody>
            {versionOptions.map((v: VersionSummary) => (
              <tr key={v.version} className="border-t border-[var(--line)]">
                <td className="py-1.5 font-mono">v{v.version}</td>
                <td>{v.is_current ? <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-[11px] text-emerald-700">当前</span> : v.status}</td>
                <td className="font-mono text-[11px]">{v.spec_hash.slice(0, 12)}</td>
                <td>{v.created_at}</td>
                <td className="flex gap-2 py-1.5">
                  {!v.is_current ? (
                    <button data-testid={`rollback-${v.version}`} className="text-indigo-600" disabled={busy} onClick={() => void rollback(v.version)}>回滚到此版本</button>
                  ) : null}
                  {!v.is_current ? (
                    <button className="text-rose-600" onClick={() => void removeVersion(v.version)}>删除</button>
                  ) : null}
                </td>
              </tr>
            ))}
            {!versionOptions.length ? (
              <tr><td className="py-2 text-[var(--muted)]" colSpan={5}>暂无已发布版本</td></tr>
            ) : null}
          </tbody>
        </table>
      </section>

      <section className="rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4">
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <h2 className="text-[14px] font-semibold">差异对比</h2>
          <select data-testid="diff-from" className={selectCls} value={fromVer} onChange={(e) => setFromVer(e.target.value)}>
            {selectOpts(false).map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
          </select>
          <span className="text-[12px] text-[var(--muted)]">→</span>
          <select data-testid="diff-to" className={selectCls} value={toVer} onChange={(e) => setToVer(e.target.value)}>
            {selectOpts(true).map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
          </select>
          <button data-testid="load-diff" className="rounded-md border border-[var(--line)] px-2.5 py-1 text-[12px]" onClick={() => void loadDiff(fromVer, toVer)}>
            对比
          </button>
          {diff ? <span className="text-[12px] text-[var(--ink-2)]">共 {diff.count} 处差异</span> : null}
        </div>
        <div className="flex flex-col gap-2" data-testid="diff-list">
          {diff?.changes.map((c, i) => (
            <div key={i} className="rounded-lg border border-[var(--line)] p-2 text-[12px]">
              <div className="flex items-center gap-2">
                <span className={`rounded px-1.5 py-0.5 text-[10px] ${c.kind === 'add' ? 'bg-emerald-100 text-emerald-700' : c.kind === 'remove' ? 'bg-rose-100 text-rose-700' : 'bg-amber-100 text-amber-800'}`}>{c.kind}</span>
                <span className="font-mono">{c.path}</span>
              </div>
              <div className="mt-1 grid grid-cols-1 gap-1 md:grid-cols-2">
                <pre className="overflow-auto rounded bg-rose-50 p-1 text-[11px] text-rose-800">{fmt(c.before)}</pre>
                <pre className="overflow-auto rounded bg-emerald-50 p-1 text-[11px] text-emerald-800">{fmt(c.after)}</pre>
              </div>
            </div>
          ))}
          {diff && !diff.changes.length ? <div className="text-[12px] text-[var(--muted)]">无差异</div> : null}
        </div>
      </section>
    </div>
  )
}
