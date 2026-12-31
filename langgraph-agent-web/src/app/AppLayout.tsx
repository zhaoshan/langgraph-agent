import { Link, Outlet, useLocation, useMatch } from 'react-router-dom'

const navItem = 'rounded-md px-3 py-1.5 text-[13px] text-[var(--ink-2)] hover:bg-slate-100'
const navActive = 'rounded-md px-3 py-1.5 text-[13px] bg-indigo-50 text-indigo-700 font-medium'

export default function AppLayout() {
  const match = useMatch('/agents/:agentId/*')
  const agentId = match?.params.agentId
  const location = useLocation()
  const cls = (active: boolean) => (active ? navActive : navItem)

  return (
    <div className="flex h-full min-h-screen">
      <aside className="flex w-56 flex-none flex-col gap-1 border-r border-[var(--line)] bg-[var(--surface)] p-3">
        <Link to="/" className="mb-3 px-2 text-[14px] font-semibold text-[var(--ink)]">
          LangGraph Agent Studio
        </Link>
        <Link to="/" className={cls(location.pathname === '/')}>
          Agent 列表
        </Link>
        <Link to="/resources" className={cls(location.pathname.startsWith('/resources'))}>
          资源管理
        </Link>
        {agentId ? (
          <>
            <div className="mt-3 px-2 text-[11px] uppercase tracking-wide text-[var(--muted)]">当前 Agent</div>
            <Link to={`/agents/${agentId}/build`} className={cls(location.pathname.endsWith('/build'))}>
              构建工作台
            </Link>
            <Link to={`/agents/${agentId}/playground`} className={cls(location.pathname.endsWith('/playground'))}>
              试跑 Playground
            </Link>
            <Link to={`/agents/${agentId}/versions`} className={cls(location.pathname.endsWith('/versions'))}>
              版本与发布
            </Link>
            <Link to={`/agents/${agentId}/eval`} className={cls(location.pathname.endsWith('/eval'))}>
              评测中心（预留）
            </Link>
          </>
        ) : null}
      </aside>
      <main className="min-w-0 flex-1 overflow-auto bg-[var(--bg)]">
        <Outlet />
      </main>
    </div>
  )
}
