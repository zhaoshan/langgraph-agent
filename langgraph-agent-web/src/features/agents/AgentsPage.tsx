import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'

import { ApiError } from '../../shared/api/client'
import type { AgentSummary } from '../../shared/api/types'
import CreateAgentModal from './CreateAgentModal'
import ImportAgentModal from './ImportAgentModal'
import TemplateAgentModal from './TemplateAgentModal'
import { deleteAgent, listAgentTemplates, listAgents, type AgentTemplate } from './api'

const LIST_SCROLL_KEY = 'langgraph_agents_list_scroll'
const LIST_URL_KEY = 'langgraph_agents_last_url'
const PAGE_SIZE = 12

type StatusFilter = 'all' | 'published' | 'unpublished'

const STATUS_OPTIONS: Array<{ key: StatusFilter; label: string }> = [
  { key: 'all', label: '全部' },
  { key: 'published', label: '已发布' },
  { key: 'unpublished', label: '草稿' },
]

function paginationItems(current: number, total: number): Array<number | '...'> {
  if (total <= 7) return Array.from({ length: total }, (_, i) => i + 1)
  const items: Array<number | '...'> = [1]
  const start = Math.max(2, current - 1)
  const end = Math.min(total - 1, current + 1)
  if (start > 2) items.push('...')
  for (let i = start; i <= end; i += 1) items.push(i)
  if (end < total - 1) items.push('...')
  items.push(total)
  return items
}

function errText(e: unknown): string {
  if (e instanceof ApiError) return `${e.code}: ${e.message}`
  return e instanceof Error ? e.message : String(e)
}

export default function AgentsPage() {
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const q = searchParams.get('q') ?? ''
  const statusFilter = (searchParams.get('status') as StatusFilter | null) ?? 'all'
  const [agents, setAgents] = useState<AgentSummary[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [createOpen, setCreateOpen] = useState(false)
  const [importOpen, setImportOpen] = useState(false)
  const [templateOpen, setTemplateOpen] = useState(false)
  const [templates, setTemplates] = useState<AgentTemplate[]>([])
  const [templatesLoading, setTemplatesLoading] = useState(false)
  const [templatesError, setTemplatesError] = useState('')

  const reload = async () => {
    setLoading(true)
    try {
      const res = await listAgents()
      setAgents(res.agents)
      setError('')
    } catch (e) {
      setError(errText(e))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    document.title = 'Agents · Agent Studio'
  }, [])

  useEffect(() => {
    void reload()
  }, [])

  const updateFilter = (patch: { q?: string; status?: StatusFilter }) => {
    const next = new URLSearchParams(searchParams)
    if (patch.q !== undefined) {
      if (patch.q) next.set('q', patch.q)
      else next.delete('q')
    }
    if (patch.status !== undefined) {
      if (patch.status && patch.status !== 'all') next.set('status', patch.status)
      else next.delete('status')
    }
    next.delete('page')
    setSearchParams(next, { replace: true })
  }

  const updatePage = (nextPage: number) => {
    const next = new URLSearchParams(searchParams)
    if (nextPage <= 1) next.delete('page')
    else next.set('page', String(nextPage))
    setSearchParams(next, { replace: true })
    const main = document.querySelector('[data-testid="app-main"]') as HTMLElement | null
    if (main) main.scrollTop = 0
  }

  // 返回列表（从 Agent 上下文栏）时保留筛选条件与滚动位置
  useEffect(() => {
    const qs = searchParams.toString()
    try { sessionStorage.setItem(LIST_URL_KEY, qs ? `/?${qs}` : '/') } catch { /* ignore */ }
  }, [searchParams])

  useEffect(() => {
    const main = document.querySelector('[data-testid="app-main"]') as HTMLElement | null
    try {
      const saved = sessionStorage.getItem(LIST_SCROLL_KEY)
      if (saved && main) {
        const top = Number(saved)
        if (Number.isFinite(top)) requestAnimationFrame(() => { main.scrollTop = top })
      }
    } catch { /* ignore */ }
    if (!main) return
    const onScroll = () => {
      try { sessionStorage.setItem(LIST_SCROLL_KEY, String(main.scrollTop)) } catch { /* ignore */ }
    }
    main.addEventListener('scroll', onScroll, { passive: true })
    return () => main.removeEventListener('scroll', onScroll)
  }, [])

  const filteredAgents = useMemo(() => {
    const query = q.trim().toLowerCase()
    return agents.filter((a) => {
      const matchQuery = !query || [a.name, a.agent_id, a.description].some((v) => (v ?? '').toLowerCase().includes(query))
      const matchStatus = statusFilter === 'all'
        || (statusFilter === 'published' ? Boolean(a.published_version) : !a.published_version)
      return matchQuery && matchStatus
    })
  }, [agents, q, statusFilter])

  const totalPages = Math.max(1, Math.ceil(filteredAgents.length / PAGE_SIZE))
  const rawPage = Number(searchParams.get('page') ?? '1')
  const page = Math.min(Math.max(1, Number.isFinite(rawPage) ? Math.floor(rawPage) : 1), totalPages)
  const pagedAgents = filteredAgents.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE)
  const pageItems = paginationItems(page, totalPages)

  const enterAgent = (agentId: string) => {
    setCreateOpen(false)
    setImportOpen(false)
    setTemplateOpen(false)
    navigate(`/agents/${agentId}/build`)
  }

  const openTemplates = async () => {
    setTemplateOpen(true)
    setTemplatesLoading(true)
    setTemplatesError('')
    try {
      const res = await listAgentTemplates()
      setTemplates(res.templates ?? [])
    } catch (e) {
      setTemplatesError(errText(e))
    } finally {
      setTemplatesLoading(false)
    }
  }

  const removeAgent = async (agent: AgentSummary) => {
    if (!window.confirm(`确认删除 ${agent.name || agent.agent_id}？`)) return
    try {
      await deleteAgent(agent.agent_id)
      if (pagedAgents.length === 1 && page > 1) updatePage(page - 1)
      await reload()
    } catch (e) {
      setError(errText(e))
    }
  }

  return (
    <div className="min-h-full bg-[var(--bg)]">
      <div className="mx-auto max-w-[1180px] px-4 pb-12 pt-6 md:px-7 md:pt-8">
        <header className="mb-5">
          <h1 className="text-[23px] font-semibold tracking-tight text-[var(--ink)]">Agent 首页</h1>
          <p className="mt-1.5 text-[14px] leading-relaxed text-[var(--ink-2)]">
            选择要进入的 Agent（点击卡片进入构建工作台）；支持搜索、状态筛选与分页浏览，也可通过模板或 JSON 创建。
          </p>
        </header>

        <div className="mb-4 flex flex-wrap items-center gap-2.5" data-testid="agents-toolbar">
          <div className="flex h-[34px] w-full items-center gap-1.5 rounded-md border border-[var(--line-strong)] bg-[var(--surface)] px-2.5 text-[var(--muted)] sm:w-[300px]">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
              <circle cx="11" cy="11" r="7" />
              <path d="M21 21l-4.35-4.35" />
            </svg>
            <input
              data-testid="agents-search"
              className="min-w-0 flex-1 border-0 bg-transparent text-[14px] text-[var(--ink)] outline-none"
              placeholder="搜索 Agent 名称 / ID…"
              value={q}
              onChange={(e) => updateFilter({ q: e.target.value })}
            />
          </div>
          <div className="flex items-center gap-1" role="group" aria-label="状态筛选">
            {STATUS_OPTIONS.map((opt) => {
              const active = statusFilter === opt.key
              return (
                <button
                  key={opt.key}
                  type="button"
                  data-testid={`agents-status-${opt.key}`}
                  aria-pressed={active}
                  className={`h-[30px] cursor-pointer rounded-full px-2.5 text-[13px] ${
                    active ? 'bg-[var(--primary-weak)] font-medium text-[var(--primary)]' : 'text-[var(--ink-2)] hover:bg-[var(--bg)]'
                  }`}
                  onClick={() => updateFilter({ status: opt.key })}
                >
                  {opt.label}
                </button>
              )
            })}
          </div>
          <div className="ml-auto flex flex-wrap items-center gap-2">
            <span className="text-[13px] text-[var(--ink-2)]" data-testid="agents-count">
              共 <b className="font-mono text-[var(--ink)]">{filteredAgents.length}</b> 个 Agent
            </span>
            <button
              type="button"
              data-testid="agents-open-templates"
              className="inline-flex h-[34px] cursor-pointer items-center gap-1.5 rounded-md border border-[var(--primary-line)] bg-[var(--primary-weak)] px-3 text-[14px] font-medium text-[var(--primary)] hover:brightness-95"
              onClick={() => void openTemplates()}
            >
              从模板创建
            </button>
            <button
              type="button"
              data-testid="agents-open-import"
              className="inline-flex h-[34px] cursor-pointer items-center gap-1.5 rounded-md border border-[var(--line-strong)] bg-[var(--surface)] px-3 text-[14px] font-medium text-[var(--ink-2)] hover:bg-[var(--bg)]"
              onClick={() => setImportOpen(true)}
            >
              导入 JSON
            </button>
            <button
              type="button"
              data-testid="agents-open-create"
              className="inline-flex h-[34px] cursor-pointer items-center gap-1.5 rounded-md bg-[var(--primary)] px-3.5 text-[14px] font-medium text-white hover:brightness-95"
              onClick={() => setCreateOpen(true)}
            >
              ＋ 新建 Agent
            </button>
          </div>
        </div>

        {error ? (
          <div role="alert" className="mb-4 flex flex-wrap items-center gap-2 rounded-md bg-rose-50 px-3 py-2 text-[13px] text-rose-700">
            <span>加载失败：{error}</span>
            <button type="button" className="cursor-pointer font-medium underline" onClick={() => void reload()}>重试</button>
          </div>
        ) : null}

        {loading ? (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4" data-testid="agents-loading">
            {Array.from({ length: 4 }).map((_, i) => (
              <div key={i} className="h-[184px] animate-pulse rounded-xl border border-[var(--line)] bg-[var(--surface)] p-3.5">
                <div className="h-10 w-10 rounded-lg bg-[var(--bg)]" />
                <div className="mt-4 h-4 w-2/3 rounded bg-[var(--bg)]" />
                <div className="mt-2 h-3 w-1/2 rounded bg-[var(--bg)]" />
              </div>
            ))}
          </div>
        ) : !agents.length ? (
          <div className="flex flex-col items-center justify-center gap-3 rounded-xl border border-dashed border-[var(--line-strong)] bg-[var(--surface)] px-6 py-14 text-center" data-testid="agents-empty">
            <div className="grid h-12 w-12 place-items-center rounded-xl bg-[var(--primary-weak)] text-[21px] font-semibold text-[var(--primary)]">A</div>
            <div>
              <div className="text-[16px] font-semibold text-[var(--ink)]">还没有 Agent</div>
              <div className="mt-1 text-[14px] text-[var(--muted)]">从模板快速开始、导入已有 JSON，或新建一个空白 Agent。</div>
            </div>
            <div className="flex flex-wrap justify-center gap-2">
              <button type="button" className="h-[32px] cursor-pointer rounded-md bg-[var(--primary)] px-3 text-[13px] font-medium text-white" onClick={() => setCreateOpen(true)}>＋ 新建 Agent</button>
              <button type="button" className="h-[32px] cursor-pointer rounded-md border border-[var(--line-strong)] px-3 text-[13px] text-[var(--ink-2)]" onClick={() => void openTemplates()}>从模板创建</button>
              <button type="button" className="h-[32px] cursor-pointer rounded-md border border-[var(--line-strong)] px-3 text-[13px] text-[var(--ink-2)]" onClick={() => setImportOpen(true)}>导入 JSON</button>
            </div>
          </div>
        ) : !filteredAgents.length ? (
          <div className="flex flex-wrap items-center justify-center gap-2 rounded-xl border border-dashed border-[var(--line)] bg-[var(--surface)] px-6 py-12 text-[14px] text-[var(--muted)]" data-testid="agents-no-match">
            <span>没有匹配当前筛选条件的 Agent。</span>
            <button type="button" className="cursor-pointer text-[13px] font-medium text-[var(--primary)] hover:underline" onClick={() => updateFilter({ q: '', status: 'all' })}>清除筛选</button>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4" data-testid="agents-grid">
            {pagedAgents.map((a) => (
              <article
                key={a.agent_id}
                data-testid={`agent-card-${a.agent_id}`}
                role="button"
                tabIndex={0}
                aria-label={`进入 ${a.name || a.agent_id} 构建工作台`}
                className="flex h-[184px] cursor-pointer flex-col rounded-xl border border-[var(--line)] bg-[var(--surface)] p-3.5 transition hover:border-[var(--primary-line)] hover:shadow-[0_2px_12px_rgba(79,70,229,.08)] focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--primary-weak)]"
                onClick={(e) => {
                  if ((e.target as HTMLElement).closest('a,button')) return
                  navigate(`/agents/${a.agent_id}/build`)
                }}
                onKeyDown={(e) => {
                  if (e.target !== e.currentTarget) return
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault()
                    navigate(`/agents/${a.agent_id}/build`)
                  }
                }}
              >
                <div className="flex items-start gap-3">
                  <div className="grid h-8 w-8 flex-none place-items-center rounded-[9px] bg-[var(--primary-weak)] text-[15px] font-bold text-[var(--primary)]">
                    {(a.name || a.agent_id || 'A').slice(0, 1).toUpperCase()}
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <span className="truncate text-[15px] font-semibold text-[var(--ink)]">{a.name || a.agent_id}</span>
                      {a.published_version ? (
                        <span className="inline-flex h-[20px] flex-none items-center gap-1 rounded px-1.5 text-[12px] font-medium text-emerald-700">
                          <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />已发布
                        </span>
                      ) : (
                        <span className="inline-flex h-[20px] flex-none items-center gap-1 rounded bg-[var(--bg)] px-1.5 text-[12px] font-medium text-[var(--ink-2)]">
                          <span className="h-1.5 w-1.5 rounded-full bg-slate-400" />草稿
                        </span>
                      )}
                    </div>
                    <div className="mt-1 truncate font-mono text-[12px] text-[var(--muted)]">{a.agent_id}</div>
                  </div>
                  <div className="ml-auto flex-none text-right text-[12px] text-[var(--muted)]">
                    <div>当前</div>
                    <div className="font-mono text-[13px] font-medium text-[var(--ink-2)]">{a.published_version ? `v${a.published_version}` : 'draft'}</div>
                  </div>
                </div>

                <div className="mt-2 line-clamp-2 flex-1 text-[13px] leading-relaxed text-[var(--ink-2)]">
                  {a.description?.trim() || '暂无描述，点击进入构建工作台完善配置。'}
                </div>

                <div className="mt-2 flex items-center gap-2.5 border-t border-[var(--line)] pt-2 text-[12px]">
                  <Link to={`/agents/${a.agent_id}/playground`} onClick={(e) => e.stopPropagation()} className="text-[var(--ink-2)] hover:text-[var(--primary)] hover:underline">试跑</Link>
                  <Link to={`/agents/${a.agent_id}/versions`} onClick={(e) => e.stopPropagation()} className="text-[var(--ink-2)] hover:text-[var(--primary)] hover:underline">版本</Link>
                  <Link to={`/agents/${a.agent_id}/eval`} onClick={(e) => e.stopPropagation()} className="text-[var(--ink-2)] hover:text-[var(--primary)] hover:underline">评测</Link>
                  <button
                    type="button"
                    data-testid={`agent-delete-${a.agent_id}`}
                    className="cursor-pointer text-rose-600 hover:underline"
                    onClick={(e) => { e.stopPropagation(); void removeAgent(a) }}
                  >
                    删除
                  </button>
                  <span className="ml-auto flex-none font-medium text-[var(--primary)]">构建 →</span>
                </div>
              </article>
            ))}
          </div>
        )}

        {!loading && filteredAgents.length > 0 ? (
          <div className="mt-6 flex flex-wrap items-center justify-between gap-3" data-testid="agents-pagination">
            <div className="text-[13px] text-[var(--muted)]">
              共 {filteredAgents.length} 个 Agent{filteredAgents.length !== agents.length ? `（全部 ${agents.length} 个）` : ''} · 第 {page} / {totalPages} 页
            </div>
            <div className="flex items-center gap-1">
              <button
                type="button"
                data-testid="agents-page-prev"
                disabled={page <= 1}
                className="h-[30px] cursor-pointer rounded-md border border-[var(--line-strong)] bg-[var(--surface)] px-2.5 text-[13px] text-[var(--ink-2)] hover:bg-[var(--bg)] disabled:cursor-not-allowed disabled:opacity-40"
                onClick={() => updatePage(page - 1)}
              >
                上一页
              </button>
              {pageItems.map((item, idx) => item === '...' ? (
                <span key={`ellipsis-${idx}`} className="px-1 text-[13px] text-[var(--muted)]">…</span>
              ) : (
                <button
                  key={item}
                  type="button"
                  data-testid={`agents-page-${item}`}
                  aria-current={item === page ? 'page' : undefined}
                  className={`h-[30px] min-w-[30px] cursor-pointer rounded-md px-2 text-[13px] ${
                    item === page ? 'bg-[var(--primary)] font-medium text-white' : 'border border-[var(--line-strong)] bg-[var(--surface)] text-[var(--ink-2)] hover:bg-[var(--bg)]'
                  }`}
                  onClick={() => updatePage(item)}
                >
                  {item}
                </button>
              ))}
              <button
                type="button"
                data-testid="agents-page-next"
                disabled={page >= totalPages}
                className="h-[30px] cursor-pointer rounded-md border border-[var(--line-strong)] bg-[var(--surface)] px-2.5 text-[13px] text-[var(--ink-2)] hover:bg-[var(--bg)] disabled:cursor-not-allowed disabled:opacity-40"
                onClick={() => updatePage(page + 1)}
              >
                下一页
              </button>
            </div>
          </div>
        ) : null}
      </div>

      {createOpen ? <CreateAgentModal onClose={() => setCreateOpen(false)} onCreated={enterAgent} /> : null}
      {importOpen ? <ImportAgentModal onClose={() => setImportOpen(false)} onCreated={enterAgent} /> : null}
      {templateOpen ? (
        <TemplateAgentModal
          templates={templates}
          loading={templatesLoading}
          loadError={templatesError}
          onClose={() => setTemplateOpen(false)}
          onCreated={enterAgent}
        />
      ) : null}
    </div>
  )
}
