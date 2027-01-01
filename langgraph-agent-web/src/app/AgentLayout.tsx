import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, Outlet, useLocation, useNavigate, useParams } from 'react-router-dom'

import { ApiError } from '../shared/api/client'
import type { AgentDetail, AgentSummary } from '../shared/api/types'
import { getAgent, listAgents } from '../features/agents/api'

const TABS = [
  { key: 'overview', label: '概览', en: 'Overview' },
  { key: 'build', label: '构建', en: 'Build' },
  { key: 'playground', label: '试跑', en: 'Playground' },
  { key: 'versions', label: '版本', en: 'Versions' },
  { key: 'eval', label: '评测', en: 'Eval' },
] as const

const tabCls = 'relative flex h-[36px] flex-none cursor-pointer items-center gap-1.5 px-3 text-[14px] transition-colors'
const activeTabCls = `${tabCls} font-medium text-[var(--primary)] after:absolute after:inset-x-2 after:bottom-0 after:h-[2px] after:rounded-full after:bg-[var(--primary)]`
const idleTabCls = `${tabCls} text-[var(--ink-2)] hover:text-[var(--ink)]`

function errText(e: unknown): string {
  if (e instanceof ApiError) return `${e.code}: ${e.message}`
  return e instanceof Error ? e.message : String(e)
}

function AgentSwitcher({ currentId, currentName, currentTab }: { currentId: string; currentName: string; currentTab: string }) {
  const [open, setOpen] = useState(false)
  const [agents, setAgents] = useState<AgentSummary[]>([])
  const [search, setSearch] = useState('')
  const [loading, setLoading] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  const navigate = useNavigate()

  useEffect(() => {
    if (!open) return
    let alive = true
    setLoading(true)
    void listAgents()
      .then((res) => { if (alive) setAgents(res.agents ?? []) })
      .catch(() => { if (alive) setAgents([]) })
      .finally(() => { if (alive) setLoading(false) })
    const onDown = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', onDown)
    return () => { alive = false; document.removeEventListener('mousedown', onDown) }
  }, [open])

  const filtered = agents.filter((a) => !search.trim() || a.name.toLowerCase().includes(search.trim().toLowerCase()) || a.agent_id.includes(search.trim()))

  return (
    <div className="relative" ref={ref}>
      <button
        type="button"
        data-testid="agent-switcher"
        className="flex h-[30px] cursor-pointer items-center gap-1 rounded-md border border-[var(--line)] bg-[var(--surface)] px-2.5 text-[13px] text-[var(--ink-2)] hover:bg-[var(--bg)]"
        aria-haspopup="listbox"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        <span>切换 Agent</span>
        <span className="text-[11px] text-[var(--muted)]">▾</span>
      </button>
      {open ? (
        <div className="absolute left-0 top-[calc(100%+6px)] z-50 flex w-[300px] flex-col gap-2 rounded-xl border border-[var(--line)] bg-[var(--surface)] p-2 shadow-xl" data-testid="agent-switcher-menu" role="listbox">
          <input
            autoFocus
            className="h-[30px] rounded-md border border-[var(--line-strong)] bg-white px-2.5 text-[13px] outline-none focus:border-[var(--primary)]"
            placeholder="搜索 Agent 名称 / ID"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <div className="flex max-h-[280px] flex-col gap-0.5 overflow-y-auto">
            {filtered.map((a) => {
              const active = a.agent_id === currentId
              return (
                <button
                  key={a.agent_id}
                  type="button"
                  role="option"
                  aria-selected={active}
                  data-testid={`agent-switch-${a.agent_id}`}
                  className={`flex cursor-pointer flex-col items-start gap-0.5 rounded-md px-2.5 py-2 text-left text-[13px] ${active ? 'bg-[var(--primary-weak)] text-[var(--primary)]' : 'hover:bg-[var(--bg)]'}`}
                  onClick={() => {
                    setOpen(false)
                    if (!active) navigate(currentTab === 'overview' ? `/agents/${a.agent_id}` : `/agents/${a.agent_id}/${currentTab}`)
                  }}
                >
                  <span className="flex w-full items-center gap-2">
                    <span className="min-w-0 flex-1 truncate font-medium">{a.name || a.agent_id}</span>
                    {a.published_version ? <span className="flex-none rounded-full border border-[var(--line)] px-1.5 text-[11px] text-[var(--muted)]">v{a.published_version}</span> : null}
                  </span>
                  <span className="w-full truncate font-mono text-[11px] text-[var(--muted)]">{a.agent_id}</span>
                </button>
              )
            })}
            {loading ? <div className="px-2 py-3 text-[13px] text-[var(--muted)]">加载中…</div> : null}
            {!loading && !filtered.length ? <div className="px-2 py-3 text-[13px] text-[var(--muted)]">无匹配 Agent</div> : null}
          </div>
          <div className="border-t border-[var(--line)] px-1 pt-1 text-[12px] text-[var(--muted)]">当前：{currentName}</div>
        </div>
      ) : null}
    </div>
  )
}

export default function AgentLayout() {
  const { agentId = '' } = useParams<{ agentId: string }>()
  const location = useLocation()
  const [detail, setDetail] = useState<AgentDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [dirty, setDirty] = useState(false)

  const loadDetail = useCallback(async () => {
    if (!agentId) return
    try {
      const d = await getAgent(agentId)
      setDetail(d)
      setError('')
      window.dispatchEvent(new CustomEvent('agent-visited', { detail: { agent_id: agentId, name: d.name || agentId } }))
    } catch (e) {
      setError(errText(e))
    } finally {
      setLoading(false)
    }
  }, [agentId])

  useEffect(() => {
    setLoading(true)
    setDetail(null)
    setDirty(false)
    void loadDetail()
  }, [agentId, loadDetail])

  useEffect(() => {
    const onDirty = (ev: Event) => {
      const data = (ev as CustomEvent<{ agentId?: string; dirty?: boolean }>).detail
      if (!data || data.agentId === agentId) setDirty(Boolean(data?.dirty))
    }
    const onUpdated = () => { void loadDetail() }
    window.addEventListener('agent-dirty-changed', onDirty)
    window.addEventListener('agent-detail-updated', onUpdated)
    return () => {
      window.removeEventListener('agent-dirty-changed', onDirty)
      window.removeEventListener('agent-detail-updated', onUpdated)
    }
  }, [agentId, loadDetail])

  const tab = location.pathname.split('/')[3] || 'overview'
  const currentTab = TABS.some((t) => t.key === tab) ? tab : 'overview'
  const name = detail?.name || agentId
  const publishedVersion = detail?.published?.version ?? detail?.published_version ?? null
  const hasUnpublished = dirty || Boolean(detail?.has_unpublished_changes)
  const tabLabel = TABS.find((t) => t.key === currentTab)?.label ?? '概览'
  const backHref = (() => {
    try { return sessionStorage.getItem('langgraph_agents_last_url') || '/' } catch { return '/' }
  })()

  useEffect(() => {
    document.title = detail ? `${tabLabel} · ${name} · Agent Studio` : 'Agent Studio'
  }, [detail, tabLabel, name])

  return (
    <div className="flex h-full min-h-0 flex-col bg-[var(--bg)]">
      <header className="flex h-[48px] flex-none items-center gap-3 border-b border-[var(--line)] bg-[var(--surface)] px-4" data-testid="agent-context-bar">
        <Link to={backHref} className="flex h-[30px] flex-none cursor-pointer items-center gap-1 rounded-md border border-[var(--line)] px-2 text-[13px] text-[var(--ink-2)] hover:bg-[var(--bg)]" data-testid="agent-back-link">
          <span aria-hidden="true">←</span> Agents
        </Link>
        <div className="flex h-[30px] w-[30px] flex-none items-center justify-center rounded-lg bg-[var(--primary-weak)] text-[14px] font-semibold text-[var(--primary)]">
          {(name || 'A').slice(0, 1).toUpperCase()}
        </div>
        <div className="flex min-w-0 flex-col">
          <div className="flex items-center gap-2">
            <span className="truncate text-[15px] font-semibold text-[var(--ink)]" data-testid="agent-context-name">{name}</span>
            {hasUnpublished ? (
              <span data-testid="unpublished-badge" className="flex-none rounded-full bg-[var(--warning-weak)] px-2 py-0.5 text-[11px] font-medium text-[var(--warning)]">
                未发布更改
              </span>
            ) : null}
            <span className="flex-none rounded-full border border-[var(--line)] px-2 py-0.5 text-[11px] text-[var(--muted)]">
              {publishedVersion ? `v${publishedVersion}` : 'draft'}
            </span>
          </div>
          <div className="truncate text-[11px] text-[var(--muted)]">{agentId}</div>
        </div>
        <div className="ml-auto flex flex-none items-center gap-2">
          <AgentSwitcher currentId={agentId} currentName={name} currentTab={currentTab} />
        </div>
      </header>

      <nav className="flex h-[36px] flex-none items-center gap-1 overflow-x-auto border-b border-[var(--line)] bg-[var(--surface)] px-3" aria-label="Agent 工作区" data-testid="agent-tabs">
        {TABS.map((t) => {
          const active = currentTab === t.key
          return (
            <Link
              key={t.key}
              to={t.key === 'overview' ? `/agents/${agentId}` : `/agents/${agentId}/${t.key}`}
              data-testid={`agent-tab-${t.key}`}
              aria-current={active ? 'page' : undefined}
              className={active ? activeTabCls : idleTabCls}
            >
              <span>{t.label}</span>
              <span className="text-[11px] opacity-60">{t.en}</span>
            </Link>
          )
        })}
      </nav>

      <div className="min-h-0 flex-1 overflow-hidden">
        {loading && !detail ? (
          <div className="p-6 text-[14px] text-[var(--muted)]" data-testid="agent-context-loading">加载 Agent 信息…</div>
        ) : error && !detail ? (
          <div className="flex flex-col items-start gap-2 p-6 text-[14px] text-rose-600" data-testid="agent-context-error">
            <div>加载 Agent 失败：{error}</div>
            <button type="button" className="h-[28px] cursor-pointer rounded-md border border-[var(--line-strong)] px-2.5 text-[13px] text-[var(--ink-2)]" onClick={() => void loadDetail()}>重试</button>
          </div>
        ) : (
          <div className="h-full min-h-0 overflow-auto" data-testid="agent-page-content">
            <Outlet />
          </div>
        )}
      </div>
    </div>
  )
}
