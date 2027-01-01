import { useCallback, useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'

import { ApiError } from '../../shared/api/client'
import type { AgentDetail, DiffResult, VersionList, VersionSummary } from '../../shared/api/types'
import { deleteVersion, diffAgent, getAgent, listVersions, publishAgent, rollbackAgent } from '../agents/api'

const selectCls = 'h-[30px] rounded-md border border-[var(--line-strong)] bg-white px-2 text-[13px]'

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
  const [selectedVersion, setSelectedVersion] = useState('')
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
      setSelectedVersion((prev) => (prev && v.versions.some((x) => x.version === prev) ? prev : v.published_version ?? v.versions[0]?.version ?? ''))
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
    setBusy(true); setMessage(''); setError('')
    try {
      const res = await publishAgent(agentId)
      setMessage(`已发布版本 ${res.version}`)
      await load()
    } catch (e) {
      setError(e instanceof ApiError ? `${e.code}: ${e.message}` : String(e))
    } finally { setBusy(false) }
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
    } finally { setBusy(false) }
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
  const selected = versionOptions.find((v) => v.version === selectedVersion)

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex flex-none flex-wrap items-center gap-2 border-b border-[var(--line)] bg-[var(--surface)] px-4 py-2.5">
        <div className="min-w-0">
          <h2 className="truncate text-[15px] font-semibold text-[var(--ink)]">版本与发布</h2>
          <p className="truncate text-[12px] text-[var(--muted)]">
            当前已发布：{versions?.published_version ? `v${versions.published_version}` : '未发布'}
            {detail?.has_unpublished_changes ? ' · 草稿有未发布更改' : ''}
          </p>
        </div>
        <button data-testid="publish-draft" className="ml-auto h-[30px] cursor-pointer rounded-md bg-[var(--primary)] px-3 text-[13px] font-medium text-white disabled:opacity-50" disabled={busy} onClick={() => void publish()}>
          发布当前草稿
        </button>
      </div>
      {message ? <div data-testid="versions-message" role="status" className="flex-none border-b border-[var(--line)] bg-emerald-50 px-4 py-2 text-[13px] text-emerald-700">{message}</div> : null}
      {error ? <div role="alert" className="flex-none border-b border-[var(--line)] bg-rose-50 px-4 py-2 text-[13px] text-rose-700">{error}</div> : null}

      <div className="flex min-h-0 flex-1 flex-col overflow-y-auto lg:flex-row lg:overflow-hidden">
        <section className="flex max-h-[42vh] w-full flex-none flex-col border-b border-[var(--line)] bg-[var(--surface)] lg:max-h-none lg:w-[320px] lg:border-b-0 lg:border-r">
          <div className="flex flex-none items-center justify-between border-b border-[var(--line)] px-3 py-2.5">
            <span className="text-[14px] font-semibold">已发布版本</span>
            <span className="rounded-full bg-[var(--bg)] px-1.5 text-[11px] text-[var(--muted)]">{versionOptions.length}</span>
          </div>
          <div className="flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto p-2" data-testid="versions-list">
            {versionOptions.map((v: VersionSummary) => (
              <div
                key={v.version}
                data-testid={`version-item-${v.version}`}
                className={`flex cursor-pointer flex-col gap-1 rounded-lg border px-2.5 py-2 text-[13px] ${selectedVersion === v.version ? 'border-[var(--primary-line)] bg-[var(--primary-weak)]' : 'border-transparent hover:border-[var(--line)] hover:bg-[var(--bg)]'}`}
                onClick={() => setSelectedVersion(v.version)}
              >
                <div className="flex items-center gap-2">
                  <span className="font-mono font-medium">v{v.version}</span>
                  {v.is_current ? <span className="rounded-full bg-emerald-100 px-1.5 py-0.5 text-[11px] text-emerald-700">当前</span> : <span className="text-[11px] text-[var(--muted)]">{v.status}</span>}
                </div>
                <div className="flex items-center gap-2 font-mono text-[11px] text-[var(--muted)]">
                  <span>{v.spec_hash.slice(0, 12)}</span><span>·</span><span>{v.created_at}</span>
                </div>
                {!v.is_current ? (
                  <div className="flex gap-3 pt-0.5 text-[12px]">
                    <button data-testid={`rollback-${v.version}`} className="cursor-pointer text-indigo-600 hover:underline" disabled={busy} onClick={(e) => { e.stopPropagation(); void rollback(v.version) }}>回滚到此版本</button>
                    <button className="cursor-pointer text-rose-600 hover:underline" onClick={(e) => { e.stopPropagation(); void removeVersion(v.version) }}>删除</button>
                  </div>
                ) : null}
              </div>
            ))}
            {!versionOptions.length ? <div className="px-2 py-4 text-[13px] text-[var(--muted)]">暂无已发布版本</div> : null}
          </div>
        </section>

        <main className="min-w-0 flex-1 overflow-y-auto bg-[var(--bg)] p-4">
          <div className="mx-auto flex max-w-[900px] flex-col gap-4">
            {selected ? (
              <section className="rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4">
                <div className="mb-3 flex items-center justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <h3 className="text-[15px] font-semibold">版本 v{selected.version}</h3>
                      {selected.is_current ? <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-[11px] text-emerald-700">当前发布</span> : <span className="rounded-full bg-[var(--bg)] px-2 py-0.5 text-[11px] text-[var(--ink-2)]">{selected.status}</span>}
                    </div>
                    <div className="mt-0.5 font-mono text-[12px] text-[var(--muted)]">spec_hash {selected.spec_hash}</div>
                  </div>
                </div>
                <div className="grid grid-cols-2 gap-3 text-[13px]">
                  <div className="rounded-lg bg-[var(--bg)] p-2.5"><div className="text-[12px] text-[var(--muted)]">版本</div><div className="mt-0.5 font-mono">{selected.version}</div></div>
                  <div className="rounded-lg bg-[var(--bg)] p-2.5"><div className="text-[12px] text-[var(--muted)]">创建时间</div><div className="mt-0.5">{selected.created_at}</div></div>
                </div>
              </section>
            ) : null}

            <section className="rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4">
              <div className="mb-3 flex flex-wrap items-center gap-2">
                <h3 className="text-[15px] font-semibold">差异对比</h3>
                <select data-testid="diff-from" className={selectCls} value={fromVer} onChange={(e) => setFromVer(e.target.value)}>
                  {selectOpts(false).map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                </select>
                <span className="text-[13px] text-[var(--muted)]">→</span>
                <select data-testid="diff-to" className={selectCls} value={toVer} onChange={(e) => setToVer(e.target.value)}>
                  {selectOpts(true).map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                </select>
                <button data-testid="load-diff" className="h-[30px] cursor-pointer rounded-md border border-[var(--line-strong)] px-2.5 text-[13px]" onClick={() => void loadDiff(fromVer, toVer)}>对比</button>
                {diff ? <span className="text-[13px] text-[var(--ink-2)]">共 {diff.count} 处差异</span> : null}
              </div>
              <div className="flex flex-col gap-2" data-testid="diff-list">
                {diff?.changes.map((c, i) => (
                  <div key={i} className="rounded-lg border border-[var(--line)] p-2 text-[13px]">
                    <div className="flex items-center gap-2">
                      <span className={`rounded px-1.5 py-0.5 text-[11px] ${c.kind === 'add' ? 'bg-emerald-100 text-emerald-700' : c.kind === 'remove' ? 'bg-rose-100 text-rose-700' : 'bg-amber-100 text-amber-800'}`}>{c.kind}</span>
                      <span className="font-mono">{c.path}</span>
                    </div>
                    <div className="mt-1 grid grid-cols-1 gap-1 md:grid-cols-2">
                      <pre className="overflow-auto rounded bg-rose-50 p-1 text-[12px] text-rose-800">{fmt(c.before)}</pre>
                      <pre className="overflow-auto rounded bg-emerald-50 p-1 text-[12px] text-emerald-800">{fmt(c.after)}</pre>
                    </div>
                  </div>
                ))}
                {diff && !diff.changes.length ? <div className="text-[13px] text-[var(--muted)]">无差异</div> : null}
              </div>
            </section>
          </div>
        </main>
      </div>
    </div>
  )
}
