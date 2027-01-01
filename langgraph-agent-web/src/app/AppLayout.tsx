import { useEffect, useRef, useState } from 'react'
import { Link, Outlet, useLocation, useSearchParams } from 'react-router-dom'

const NAV_STORAGE_KEY = 'langgraph_global_nav_collapsed'
const RECENT_AGENTS_KEY = 'langgraph_recent_agents'

interface RecentAgent {
  agent_id: string
  name: string
}

function readRecentAgents(): RecentAgent[] {
  try {
    const raw = localStorage.getItem(RECENT_AGENTS_KEY)
    const parsed = raw ? (JSON.parse(raw) as unknown) : []
    if (!Array.isArray(parsed)) return []
    return parsed
      .filter((x): x is RecentAgent => Boolean(x && typeof x === 'object' && typeof (x as RecentAgent).agent_id === 'string'))
      .map((x) => ({ agent_id: x.agent_id, name: x.name || x.agent_id }))
      .slice(0, 3)
  } catch {
    return []
  }
}

const RESOURCE_ITEMS = [
  { key: 'tools', label: '工具', en: 'Tools', mark: '工' },
  { key: 'knowledge', label: '知识库', en: 'Knowledge', mark: '知' },
  { key: 'mcp', label: 'MCP 服务器', en: 'MCP', mark: 'M' },
  { key: 'skills', label: '技能', en: 'Skills', mark: '技' },
  { key: 'memory', label: '长期记忆', en: 'Memory', mark: '记' },
] as const

function IconAgents() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
      <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" />
      <circle cx="9" cy="7" r="4" />
      <path d="M22 21v-2a4 4 0 0 0-3-3.87" />
      <path d="M16 3.13a4 4 0 0 1 0 7.75" />
    </svg>
  )
}

function IconChevron({ collapsed }: { collapsed: boolean }) {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true" className={collapsed ? 'rotate-180 transition-transform' : 'transition-transform'}>
      <path d="m15 18-6-6 6-6" />
    </svg>
  )
}

export default function AppLayout() {
  const location = useLocation()
  const [params] = useSearchParams()
  const isAgentRoute = /^\/agents\/[^/]+/.test(location.pathname)
  const isResourceRoute = location.pathname.startsWith('/resources')
  const activeCategory = params.get('category') || 'tools'
  const activeAgentId = decodeURIComponent(location.pathname.match(/^\/agents\/([^/]+)/)?.[1] ?? '')
  const [recentAgents, setRecentAgents] = useState<RecentAgent[]>(() => readRecentAgents())
  const prefRef = useRef<string | null>(null)
  const [collapsed, setCollapsed] = useState<boolean>(() => {
    try {
      const stored = localStorage.getItem(NAV_STORAGE_KEY)
      prefRef.current = stored
      if (stored !== null) return stored === '1'
    } catch { /* ignore */ }
    if (typeof window !== 'undefined' && window.matchMedia?.('(max-width: 1023px)').matches) return true
    return isAgentRoute
  })

  // 未手动切换过时：进入 Agent 工作区自动折叠全局导航，回到全局页展开（按设计给内容让位）
  useEffect(() => {
    if (prefRef.current !== null) return
    const narrow = typeof window !== 'undefined' && window.matchMedia?.('(max-width: 1023px)').matches
    setCollapsed(narrow || isAgentRoute)
  }, [isAgentRoute])

  useEffect(() => {
    const onVisited = (ev: Event) => {
      const detail = (ev as CustomEvent<{ agent_id?: string; name?: string }>).detail
      if (!detail?.agent_id) return
      const entry: RecentAgent = { agent_id: detail.agent_id, name: detail.name || detail.agent_id }
      setRecentAgents((prev) => {
        const next = [entry, ...prev.filter((x) => x.agent_id !== entry.agent_id)].slice(0, 3)
        try { localStorage.setItem(RECENT_AGENTS_KEY, JSON.stringify(next)) } catch { /* ignore */ }
        return next
      })
    }
    window.addEventListener('agent-visited', onVisited)
    return () => window.removeEventListener('agent-visited', onVisited)
  }, [])

  const toggle = () => {
    setCollapsed((prev) => {
      const next = !prev
      prefRef.current = next ? '1' : '0'
      try { localStorage.setItem(NAV_STORAGE_KEY, prefRef.current) } catch { /* ignore */ }
      return next
    })
  }

  const navBase = 'group flex h-[34px] cursor-pointer items-center gap-2.5 rounded-md px-2.5 text-[14px] transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--primary-weak)]'
  const navActive = `${navBase} bg-[var(--primary-weak)] font-medium text-[var(--primary)]`
  const navIdle = `${navBase} text-[var(--ink-2)] hover:bg-[var(--bg)]`
  const agentsActive = location.pathname === '/' || location.pathname.startsWith('/agents')

  return (
    <div className="flex h-full min-h-screen">
      <aside
        className={`flex flex-none flex-col border-r border-[var(--line)] bg-[var(--surface)] p-2 transition-[width] duration-150 ${collapsed ? 'w-[56px]' : 'w-[208px]'}`}
        data-testid="global-nav"
        aria-label="全局导航"
      >
        <div className={`mb-3 flex items-center gap-2 px-1 ${collapsed ? 'flex-col' : 'justify-between'}`}>
          <Link to="/" className="flex min-w-0 items-center gap-2" title="LangGraph Agent Studio">
            <span className="flex h-[26px] w-[26px] flex-none items-center justify-center rounded-md bg-[var(--primary)] text-[12px] font-bold text-white">LG</span>
            {!collapsed ? <span className="truncate text-[14px] font-semibold text-[var(--ink)]">Agent Studio</span> : null}
          </Link>
          <button
            type="button"
            data-testid="global-nav-toggle"
            aria-label={collapsed ? '展开全局导航' : '折叠全局导航'}
            title={collapsed ? '展开全局导航' : '折叠全局导航'}
            className="flex h-[26px] w-[26px] flex-none cursor-pointer items-center justify-center rounded-md text-[var(--muted)] hover:bg-[var(--bg)] hover:text-[var(--ink-2)]"
            onClick={toggle}
          >
            <IconChevron collapsed={collapsed} />
          </button>
        </div>

        <div className={`px-2 pb-1 text-[11px] font-semibold uppercase tracking-wide text-[var(--muted)] ${collapsed ? 'sr-only' : ''}`}>工作区</div>
        <nav className="flex flex-col gap-1">
          <Link
            to="/"
            className={agentsActive ? navActive : navIdle}
            title="Agents 列表"
            aria-label="Agents"
            aria-current={location.pathname === '/' ? 'page' : undefined}
            data-testid="nav-agents"
          >
            <span className="flex-none"><IconAgents /></span>
            {!collapsed ? <span className="truncate">Agents</span> : null}
          </Link>
        </nav>

        <div className={`mt-4 px-2 pb-1 text-[11px] font-semibold uppercase tracking-wide text-[var(--muted)] ${collapsed ? 'sr-only' : ''}`}>资源中心</div>
        <nav className="flex flex-col gap-1" aria-label="资源分类">
          {RESOURCE_ITEMS.map((item) => {
            const active = isResourceRoute && activeCategory === item.key
            return (
              <Link
                key={item.key}
                to={`/resources?category=${item.key}${activeAgentId ? `&from=agent:${encodeURIComponent(activeAgentId)}` : ''}`}
                className={active ? navActive : navIdle}
                title={`${item.label}（${item.en}）`}
                aria-label={item.label}
                aria-current={active ? 'page' : undefined}
                data-testid={`nav-resources-${item.key}`}
              >
                <span className={`flex h-[18px] w-[18px] flex-none items-center justify-center rounded text-[11px] font-semibold ${active ? 'bg-white/70 text-[var(--primary)]' : 'bg-[var(--bg)] text-[var(--muted)]'}`}>{item.mark}</span>
                {!collapsed ? (
                  <>
                    <span className="min-w-0 flex-1 truncate">{item.label}</span>
                    <span className="flex-none text-[11px] opacity-55">{item.en}</span>
                  </>
                ) : null}
              </Link>
            )
          })}
        </nav>

        <div className="mt-auto flex flex-col gap-1 border-t border-[var(--line)] pt-2">
          {!collapsed && recentAgents.length ? (
            <div className="flex flex-col gap-1" data-testid="recent-agents">
              <div className="px-2 text-[11px] font-semibold uppercase tracking-wide text-[var(--muted)]">最近访问</div>
              {recentAgents.map((a) => (
                <Link
                  key={a.agent_id}
                  to={`/agents/${a.agent_id}`}
                  data-testid={`recent-agent-${a.agent_id}`}
                  title={a.name}
                  className="flex min-w-0 items-center gap-2 rounded-md px-2 py-1 text-[13px] text-[var(--ink-2)] hover:bg-[var(--bg)]"
                >
                  <span className="flex h-[18px] w-[18px] flex-none items-center justify-center rounded bg-[var(--primary-weak)] text-[11px] font-semibold text-[var(--primary)]">{(a.name || 'A').slice(0, 1).toUpperCase()}</span>
                  <span className="truncate">{a.name}</span>
                </Link>
              ))}
            </div>
          ) : null}
          {!collapsed ? (
            <div className="px-2 py-1 text-[11px] leading-relaxed text-[var(--muted)]">
              全局资源与 Agent 工作区分离；进入 Agent 后使用顶部上下文栏切换。
            </div>
          ) : null}
        </div>
      </aside>
      <main className="min-w-0 flex-1 overflow-auto bg-[var(--bg)]" data-testid="app-main">
        <Outlet />
      </main>
    </div>
  )
}
