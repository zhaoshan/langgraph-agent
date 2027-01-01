import { useEffect, useMemo, useState } from 'react'
import { useParams } from 'react-router-dom'

import { diffAgent } from '../agents/api'
import type { DiffResult, Finding } from '../../shared/api/types'
import RailResizeHandle from '../../shared/hooks/RailResizeHandle'
import { useResizableWidth } from '../../shared/hooks/useResizableWidth'
import { useBuildStore } from './buildStore'
import BasicsModule from './modules/BasicsModule'
import GraphModule from './modules/GraphModule'
import GuardrailsModule from './modules/GuardrailsModule'
import MemoryModule from './modules/MemoryModule'
import MiddlewareModule from './modules/MiddlewareModule'
import PromptsModule from './modules/PromptsModule'
import RetrieversModule from './modules/RetrieversModule'
import RuntimeModule from './modules/RuntimeModule'
import StateModule from './modules/StateModule'
import ToolsModule from './modules/ToolsModule'

interface ModuleMeta {
  key: 'basics' | 'prompts' | 'graph' | 'state' | 'tools' | 'runtime' | 'middleware' | 'retrievers' | 'memory' | 'guardrails'
  label: string
  en: string
  group: '定义' | '编排与运行' | '高级'
  tip: string
  count?: (spec: ReturnType<typeof useBuildStore.getState>['spec']) => number
}

const MODULES: ModuleMeta[] = [
  {
    key: 'basics',
    label: '基础信息',
    en: 'Basics',
    group: '定义',
    tip: 'Agent 身份与模型：名称 / 描述 / 语言 / 标签；models 为 agent、llm、router 节点提供逻辑模型引用。',
    count: (s) => Object.keys(s.models ?? {}).length,
  },
  {
    key: 'prompts',
    label: '系统提示 & 模板',
    en: 'Prompts',
    group: '定义',
    tip: '高级配置：系统提示、开场白与路由提示模板库（支持 {{var}} 插值），节点通过 prompt 键引用；可一键补全默认预设。',
    count: (s) => Object.keys(s.prompts ?? {}).length,
  },
  {
    key: 'graph',
    label: '图编排',
    en: 'Graph',
    group: '编排与运行',
    tip: 'LangGraph 图：画布拖拽连线，画布内可直接新建节点；点击节点/边在右侧属性面板（可收起，头部固定、分组折叠）编辑；入口提示/删除/标题与边详情置于顶部。',
    count: (s) => (s.graph?.nodes ?? []).length,
  },
  {
    key: 'state',
    label: '状态通道',
    en: 'State Channels',
    group: '编排与运行',
    tip: 'State 通道 = 节点共享状态字段 + reducer；控制流读取的 intent / approval / handoff 等字段需要在这里声明；messages 通常使用 add_messages。',
    count: (s) => (s.state?.channels ?? []).length,
  },
  {
    key: 'tools',
    label: '工具',
    en: 'Tools',
    group: '编排与运行',
    tip: '可被 agent / tool 节点挂载的工具：builtin（系统内置执行器）/ http（固定地址 HTTP）；敏感操作请标记 consequential 与 approval_required。',
    count: (s) => (s.tools ?? []).length,
  },
  {
    key: 'runtime',
    label: '运行设置',
    en: 'Runtime',
    group: '编排与运行',
    tip: 'Run 运行参数：durability、recursion_limit、run_timeout_seconds、max_concurrency；用于约束执行与恢复行为。',
  },
  {
    key: 'middleware',
    label: '中间件',
    en: 'Middleware',
    group: '高级',
    tip: 'summarization / tool_retry / model_fallback / pii / human_in_the_loop 等中间件配置；节点在「核心配置 → 中间件」勾选引用。',
    count: (s) => (s.middleware ?? []).length,
  },
  {
    key: 'retrievers',
    label: '检索器',
    en: 'Retrievers',
    group: '高级',
    tip: '知识库/外部检索器定义（vector/http/ragflow），供 retrieval 节点和相关工具引用。',
    count: (s) => ((s.retrievers ?? []) as unknown[]).length,
  },
  {
    key: 'memory',
    label: '记忆与中断',
    en: 'Memory',
    group: '高级',
    tip: 'memory（checkpointer/store/long_term）与 interrupts（超时策略）高级配置。',
  },
  {
    key: 'guardrails',
    label: '护栏与上下文',
    en: 'Guardrails',
    group: '高级',
    tip: '输入/输出护栏、state.context_schema 与 metadata 配置（护栏执行器后续阶段生效）。',
  },
]

type ModuleKey = ModuleMeta['key']

const GROUPS: ModuleMeta['group'][] = ['定义', '编排与运行', '高级']

function FindingList({ title, findings }: { title: string; findings: Finding[] }) {
  if (!findings.length) return null
  return (
    <div className="rounded-lg border border-amber-200 bg-amber-50 p-2 text-[13px]" data-testid="findings-panel">
      <div className="mb-1 font-semibold text-amber-800">{title}（{findings.length}）</div>
      <ul className="flex max-h-32 flex-col gap-1 overflow-auto">
        {findings.map((f, i) => (
          <li key={i} className={f.severity === 'error' ? 'text-rose-700' : 'text-amber-800'}>
            [{f.severity}] {f.code} @ {f.path} — {f.message}
          </li>
        ))}
      </ul>
    </div>
  )
}

function DiffSummary({ diff }: { diff: DiffResult }) {
  if (!diff.changes?.length) return <div className="text-[13px] text-[var(--muted)]">与已发布版本无差异。</div>
  const preview = diff.changes.slice(0, 12)
  return (
    <ul className="flex max-h-40 flex-col gap-1 overflow-auto rounded-md border border-[var(--line)] bg-[var(--bg)] p-2 text-[12px]">
      {preview.map((c, i) => (
        <li key={i} className="flex items-center gap-1.5">
          <span className="flex-none rounded bg-white px-1 font-mono text-[11px] text-[var(--ink-2)]">{c.kind}</span>
          <span className="min-w-0 truncate font-mono text-[var(--ink-2)]">{c.path}</span>
        </li>
      ))}
      {diff.changes.length > preview.length ? (
        <li className="text-[var(--muted)]">… 共 {diff.changes.length} 项变更</li>
      ) : null}
    </ul>
  )
}

export default function BuildPage() {
  const { agentId } = useParams<{ agentId: string }>()
  const store = useBuildStore()
  const [module, setModule] = useState<ModuleKey>('basics')
  const [publishOpen, setPublishOpen] = useState(false)
  const [publishVersion, setPublishVersion] = useState('')
  const [diff, setDiff] = useState<DiffResult | null>(null)
  const [diffError, setDiffError] = useState('')
  const [auditOpen, setAuditOpen] = useState(false)
  const rail = useResizableWidth('build-nav', { defaultWidth: 224, min: 180, max: 340 })

  useEffect(() => {
    if (agentId) void useBuildStore.getState().load(agentId)
    return () => useBuildStore.getState().reset()
  }, [agentId])

  useEffect(() => {
    window.dispatchEvent(new CustomEvent('agent-dirty-changed', { detail: { agentId, dirty: store.dirty } }))
  }, [agentId, store.dirty])

  useEffect(() => {
    window.dispatchEvent(new Event('agent-detail-updated'))
  }, [store.detail?.published?.version, store.detail?.name, store.detail?.has_unpublished_changes])

  const currentModule = useMemo(() => MODULES.find((m) => m.key === module) ?? MODULES[0], [module])

  if (store.loading) return <div className="p-6 text-[14px] text-[var(--muted)]">加载中…</div>
  if (store.error && !store.detail) return <div className="p-6 text-[14px] text-rose-600">{store.error}</div>

  const publishedVersion = store.detail?.published?.version ?? null

  const openPublish = async () => {
    setPublishOpen(true)
    setPublishVersion('')
    setDiff(null)
    setDiffError('')
    if (agentId && store.detail?.published) {
      try {
        setDiff(await diffAgent(agentId, 'published', 'draft'))
      } catch (e) {
        setDiffError(e instanceof Error ? e.message : String(e))
      }
    }
  }

  const confirmPublish = async () => {
    await useBuildStore.getState().publish(publishVersion.trim() || undefined)
    setPublishOpen(false)
  }

  const exportJson = () => {
    const blob = new Blob([JSON.stringify(store.spec, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${agentId ?? 'agent'}-spec.json`
    a.click()
    URL.revokeObjectURL(url)
  }

  const actionCls =
    'inline-flex h-[30px] items-center gap-1.5 rounded-md border border-[var(--line-strong)] bg-[var(--surface)] px-2.5 text-[13px] font-medium text-[var(--ink-2)] hover:bg-[var(--bg)] disabled:opacity-50'

  return (
    <div className="flex h-full min-h-0 flex-col bg-[var(--bg)]">
      <div className="flex h-[44px] flex-none items-center gap-2 border-b border-[var(--line)] bg-[var(--surface)] px-4" data-testid="build-actionbar">
        <span className="min-w-0 truncate text-[12px] text-[var(--muted)]">
          草稿哈希 {((store.baseHash || '').slice(0, 12)) || '—'}
        </span>
        <div className="ml-auto flex flex-none flex-wrap items-center justify-end gap-1.5">
          <button className={actionCls} disabled={store.busy} onClick={() => void store.validate()} title="调用 runtime 编译器校验草稿（error 会阻断发布）">
            校验
          </button>
          <button
            className={actionCls}
            disabled={store.busy}
            title="不调用 LLM 的静态审计规则检查"
            onClick={() => { setAuditOpen(true); void store.audit() }}
          >
            配置审计
          </button>
          <button className={actionCls} onClick={exportJson} title="导出当前草稿 spec JSON">
            导出 JSON
          </button>
          <button
            className="inline-flex h-[30px] items-center rounded-md border border-[var(--primary-line)] bg-[var(--primary-weak)] px-2.5 text-[13px] font-medium text-[var(--primary)] hover:brightness-95 disabled:opacity-50"
            disabled={store.busy}
            onClick={() => void store.saveDraft()}
          >
            保存草稿
          </button>
          <button
            className="inline-flex h-[30px] items-center rounded-md bg-[var(--primary)] px-2.5 text-[13px] font-medium text-white hover:brightness-95 disabled:opacity-50"
            disabled={store.busy}
            onClick={() => void openPublish()}
          >
            发布新版本
          </button>
        </div>
      </div>

      <div className="flex min-h-0 flex-1">
        <nav
          className="flex flex-none flex-col overflow-y-auto border-r border-[var(--line)] bg-[var(--surface)] p-2"
          style={{ width: rail.width }}
        >
          {GROUPS.map((group) => (
            <div key={group} className="mb-3">
              <div className="px-2 pb-1 text-[11px] font-semibold tracking-wide text-[var(--muted)] uppercase">{group}</div>
              <div className="flex flex-col gap-0.5">
                {MODULES.filter((m) => m.group === group).map((m) => {
                  const active = module === m.key
                  const count = m.count ? m.count(store.spec) : null
                  return (
                    <button
                      key={m.key}
                      data-testid={`module-${m.key}`}
                      title={m.tip}
                      className={`group flex items-center gap-2 rounded-md px-2 py-1.5 text-left text-[13px] transition-colors ${
                        active
                          ? 'bg-[var(--primary-weak)] font-medium text-[var(--primary)]'
                          : 'text-[var(--ink-2)] hover:bg-[var(--bg)]'
                      }`}
                      onClick={() => setModule(m.key)}
                    >
                      <span className="min-w-0 flex-1 truncate">
                        {m.label}
                        <span className="ml-1 text-[11px] opacity-55">{m.en}</span>
                      </span>
                      {count !== null ? (
                        <span className={`flex-none rounded-full px-1.5 text-[11px] ${active ? 'bg-white/70 text-[var(--primary)]' : 'bg-[var(--bg)] text-[var(--muted)]'}`}>
                          {count}
                        </span>
                      ) : null}
                    </button>
                  )
                })}
              </div>
            </div>
          ))}
          <div className="mt-auto rounded-lg border border-[var(--line)] bg-[var(--bg)] p-2 text-[12px] text-[var(--muted)]">
            <div className="flex items-center justify-between">
              <span>已发布</span>
              <span className="font-mono text-[var(--ink-2)]">{publishedVersion ?? '—'}</span>
            </div>
            <div className="mt-1 flex items-center justify-between">
              <span>草稿哈希</span>
              <span className="font-mono text-[var(--ink-2)]">{(store.baseHash || '').slice(0, 8) || '—'}</span>
            </div>
          </div>
        </nav>
        <RailResizeHandle {...rail} label="调整模块导航宽度" />

        <div className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden bg-[var(--surface)]">
          <div className="flex flex-none items-start gap-2 border-b border-[var(--line)] bg-[var(--surface)] px-4 py-2.5" data-testid="module-tip">
            <span className="mt-[1px] flex h-[16px] w-[16px] flex-none items-center justify-center rounded-full bg-[var(--primary-weak)] text-[11px] font-semibold text-[var(--primary)]">?</span>
            <div className="min-w-0 text-[13px] leading-relaxed text-[var(--ink-2)]">
              <span className="font-semibold text-[var(--ink)]">{currentModule.label}</span>
              <span className="ml-1 text-[12px] text-[var(--muted)]">{currentModule.en}</span>
              <span className="mx-1.5 text-[var(--muted)]">·</span>
              {currentModule.tip}
            </div>
          </div>

          {store.message || store.error || store.findings.length > 0 ? (
            <div className="flex flex-none flex-col gap-1.5 border-b border-[var(--line)] bg-[var(--bg)] px-4 py-2">
              {store.message ? <div className="rounded-md bg-emerald-50 px-3 py-1.5 text-[13px] text-emerald-700" data-testid="build-message">{store.message}</div> : null}
              {store.error ? <div className="rounded-md bg-rose-50 px-3 py-1.5 text-[13px] text-rose-700" data-testid="build-error">{store.error}</div> : null}
              <FindingList title="校验 findings" findings={store.findings} />
            </div>
          ) : null}

          <div className="flex min-h-0 flex-1 flex-col overflow-hidden">
            {module === 'basics' ? <BasicsModule spec={store.spec} update={store.update} /> : null}
            {module === 'prompts' ? <PromptsModule spec={store.spec} update={store.update} /> : null}
            {module === 'graph' ? <GraphModule spec={store.spec} update={store.update} agentId={agentId} /> : null}
            {module === 'state' ? <StateModule spec={store.spec} update={store.update} /> : null}
            {module === 'tools' ? <ToolsModule spec={store.spec} update={store.update} agentId={agentId} /> : null}
            {module === 'runtime' ? <RuntimeModule spec={store.spec} update={store.update} /> : null}
            {module === 'middleware' ? <MiddlewareModule spec={store.spec} update={store.update} /> : null}
            {module === 'retrievers' ? <RetrieversModule spec={store.spec} update={store.update} /> : null}
            {module === 'memory' ? <MemoryModule spec={store.spec} update={store.update} /> : null}
            {module === 'guardrails' ? <GuardrailsModule spec={store.spec} update={store.update} /> : null}
          </div>
        </div>
      </div>

      {publishOpen ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30 p-4" role="dialog" aria-modal="true" data-testid="publish-modal">
          <div className="flex w-full max-w-[520px] flex-col gap-3 rounded-xl border border-[var(--line)] bg-[var(--surface)] p-5 shadow-xl">
            <div>
              <div className="text-[16px] font-semibold">发布新版本</div>
              <div className="mt-0.5 text-[13px] text-[var(--muted)]">
                发布会先编译校验并切换 published 指针；进行中的 thread 保持原版本，新 thread 使用新版本。
              </div>
            </div>
            {store.detail?.published ? (
              <div className="flex flex-col gap-1.5">
                <div className="text-[13px] font-medium text-[var(--ink-2)]">相对当前已发布版本的差异</div>
                {diff ? <DiffSummary diff={diff} /> : null}
                {diffError ? <div className="text-[13px] text-rose-600">差异加载失败：{diffError}</div> : null}
              </div>
            ) : (
              <div className="rounded-md border border-[var(--line)] bg-[var(--bg)] p-2 text-[13px] text-[var(--muted)]">首次发布该 Agent（当前无已发布版本）。</div>
            )}
            <label className="flex flex-col gap-1 text-[13px] text-[var(--ink-2)]">
              版本号（留空自动递增 patch）
              <input
                className="h-[32px] rounded-md border border-[var(--line-strong)] bg-white px-2.5 text-[14px] outline-none focus:border-[var(--primary)]"
                placeholder={publishedVersion ? `如 ${publishedVersion} → 自动递增` : '如 1.0.0'}
                value={publishVersion}
                onChange={(e) => setPublishVersion(e.target.value)}
              />
            </label>
            <div className="flex items-center justify-end gap-2 pt-1">
              <button className={actionCls} onClick={() => setPublishOpen(false)}>取消</button>
              <button
                className="inline-flex h-[30px] items-center rounded-md bg-[var(--primary)] px-3 text-[13px] font-medium text-white disabled:opacity-50"
                disabled={store.busy}
                onClick={() => void confirmPublish()}
              >
                确认发布
              </button>
            </div>
          </div>
        </div>
      ) : null}

      {auditOpen ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30 p-4" role="dialog" aria-modal="true" data-testid="audit-modal">
          <div className="flex w-full max-w-[520px] flex-col gap-3 rounded-xl border border-[var(--line)] bg-[var(--surface)] p-5 shadow-xl">
            <div className="flex items-center justify-between">
              <div className="text-[16px] font-semibold">配置审计结果</div>
              <button className="text-[13px] text-[var(--ink-2)] hover:underline" onClick={() => setAuditOpen(false)}>关闭</button>
            </div>
            {store.busy ? (
              <div className="text-[13px] text-[var(--muted)]">审计中…</div>
            ) : store.auditFindings.length ? (
              <ul className="flex max-h-64 flex-col gap-1.5 overflow-auto text-[13px]">
                {store.auditFindings.map((f, i) => (
                  <li key={i} className={`rounded-md border p-2 ${f.severity === 'error' ? 'border-rose-200 bg-rose-50 text-rose-700' : 'border-amber-200 bg-amber-50 text-amber-800'}`}>
                    [{f.severity}] {f.code} @ {f.path}
                    <div className="mt-0.5 text-[12px] opacity-80">{f.message}</div>
                  </li>
                ))}
              </ul>
            ) : (
              <div className="text-[13px] text-emerald-700">未发现审计问题。</div>
            )}
          </div>
        </div>
      ) : null}
    </div>
  )
}
