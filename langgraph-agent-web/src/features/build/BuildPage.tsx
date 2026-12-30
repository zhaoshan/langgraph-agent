import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'

import type { Finding } from '../../shared/api/types'
import { useBuildStore } from './buildStore'
import BasicsModule from './modules/BasicsModule'
import GraphModule from './modules/GraphModule'
import PromptsModule from './modules/PromptsModule'
import RulesModule from './modules/RulesModule'
import RuntimeModule from './modules/RuntimeModule'
import StateModule from './modules/StateModule'
import ToolsModule from './modules/ToolsModule'

const MODULES = [
  { key: 'basics', label: '基础信息 / 模型' },
  { key: 'prompts', label: '系统提示 & 模板' },
  { key: 'graph', label: '图编排（节点/边）' },
  { key: 'state', label: '状态通道 State' },
  { key: 'rules', label: '规则（Router）' },
  { key: 'tools', label: '工具 Tools' },
  { key: 'runtime', label: '运行设置' },
] as const

type ModuleKey = (typeof MODULES)[number]['key']

function FindingList({ title, findings }: { title: string; findings: Finding[] }) {
  if (!findings.length) return null
  return (
    <div className="rounded-lg border border-amber-200 bg-amber-50 p-2 text-[12px]" data-testid="findings-panel">
      <div className="mb-1 font-semibold text-amber-800">{title}（{findings.length}）</div>
      <ul className="flex max-h-40 flex-col gap-1 overflow-auto">
        {findings.map((f, i) => (
          <li key={i} className={f.severity === 'error' ? 'text-rose-700' : 'text-amber-800'}>
            [{f.severity}] {f.code} @ {f.path} — {f.message}
          </li>
        ))}
      </ul>
    </div>
  )
}

export default function BuildPage() {
  const { agentId } = useParams<{ agentId: string }>()
  const store = useBuildStore()
  const [module, setModule] = useState<ModuleKey>('basics')
  const [confirmPublish, setConfirmPublish] = useState(false)

  useEffect(() => {
    if (agentId) void useBuildStore.getState().load(agentId)
    return () => useBuildStore.getState().reset()
  }, [agentId])

  if (store.loading) return <div className="p-6 text-[13px] text-[var(--muted)]">加载中…</div>
  if (store.error && !store.detail) return <div className="p-6 text-[13px] text-rose-600">{store.error}</div>

  const name = store.detail?.name ?? store.spec.agent?.name ?? agentId ?? ''
  const hasUnpublished = store.dirty || Boolean(store.detail?.has_unpublished_changes)

  return (
    <div className="flex h-full flex-col">
      <header className="flex flex-wrap items-center gap-2 border-b border-[var(--line)] bg-[var(--surface)] px-4 py-2.5">
        <Link to="/" className="text-[12px] text-[var(--ink-2)] hover:underline">← Agents</Link>
        <span className="text-[14px] font-semibold">{name}</span>
        {hasUnpublished ? (
          <span data-testid="unpublished-badge" className="rounded-full bg-amber-100 px-2 py-0.5 text-[11px] text-amber-800">
            有未发布更改
          </span>
        ) : null}
        <span className="ml-auto flex flex-wrap items-center gap-2">
          <button className="rounded-md border border-[var(--line)] px-2.5 py-1 text-[12px]" disabled={store.busy} onClick={() => void store.validate()}>
            校验
          </button>
          <button className="rounded-md border border-[var(--line)] px-2.5 py-1 text-[12px]" disabled={store.busy} onClick={() => void store.audit()}>
            静态审计
          </button>
          <button className="rounded-md border border-indigo-300 bg-indigo-50 px-2.5 py-1 text-[12px] text-indigo-700" disabled={store.busy} onClick={() => void store.saveDraft()}>
            保存草稿
          </button>
          {confirmPublish ? (
            <span className="flex items-center gap-1">
              <button
                className="rounded-md bg-indigo-600 px-2.5 py-1 text-[12px] text-white"
                disabled={store.busy}
                onClick={() => { setConfirmPublish(false); void store.publish() }}
              >
                确认发布
              </button>
              <button className="rounded-md border border-[var(--line)] px-2 py-1 text-[12px]" onClick={() => setConfirmPublish(false)}>取消</button>
            </span>
          ) : (
            <button className="rounded-md bg-indigo-600 px-2.5 py-1 text-[12px] text-white" disabled={store.busy} onClick={() => setConfirmPublish(true)}>
              发布新版本
            </button>
          )}
          <Link to={`/agents/${agentId}/playground`} className="rounded-md border border-[var(--line)] px-2.5 py-1 text-[12px]">试跑</Link>
        </span>
      </header>

      <div className="flex flex-col gap-2 px-4 pt-3">
        {store.message ? <div className="rounded-md bg-emerald-50 px-3 py-1.5 text-[12px] text-emerald-700" data-testid="build-message">{store.message}</div> : null}
        {store.error ? <div className="rounded-md bg-rose-50 px-3 py-1.5 text-[12px] text-rose-700" data-testid="build-error">{store.error}</div> : null}
        <FindingList title="校验 findings" findings={store.findings} />
        <FindingList title="静态审计 findings" findings={store.auditFindings} />
      </div>

      <div className="flex min-h-0 flex-1 gap-4 p-4">
        <nav className="w-44 flex-none">
          <div className="flex flex-col gap-1 rounded-xl border border-[var(--line)] bg-[var(--surface)] p-2">
            {MODULES.map((m) => (
              <button
                key={m.key}
                data-testid={`module-${m.key}`}
                className={`rounded-md px-2.5 py-1.5 text-left text-[12px] ${module === m.key ? 'bg-indigo-50 font-medium text-indigo-700' : 'text-[var(--ink-2)] hover:bg-slate-100'}`}
                onClick={() => setModule(m.key)}
              >
                {m.label}
              </button>
            ))}
          </div>
          <div className="mt-3 rounded-xl border border-[var(--line)] bg-[var(--surface)] p-2 text-[11px] text-[var(--muted)]">
            <div>版本：{store.detail?.published?.version ?? '未发布'}</div>
            <div className="mt-1 break-all font-mono">draft: {(store.baseHash || '').slice(0, 12)}</div>
          </div>
        </nav>
        <section className="min-w-0 flex-1">
          {module === 'basics' ? <BasicsModule spec={store.spec} update={store.update} /> : null}
          {module === 'prompts' ? <PromptsModule spec={store.spec} update={store.update} /> : null}
          {module === 'graph' ? <GraphModule spec={store.spec} update={store.update} /> : null}
          {module === 'state' ? <StateModule spec={store.spec} update={store.update} /> : null}
          {module === 'rules' ? <RulesModule spec={store.spec} update={store.update} /> : null}
          {module === 'tools' ? <ToolsModule spec={store.spec} update={store.update} /> : null}
          {module === 'runtime' ? <RuntimeModule spec={store.spec} update={store.update} /> : null}
        </section>
      </div>
    </div>
  )
}
