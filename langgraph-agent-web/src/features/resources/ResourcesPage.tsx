import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'

import { ApiError } from '../../shared/api/client'
import { JsonTextarea } from '../../shared/ui/JsonTextarea'
import { F, Select, Switch, TextInput, inputCls } from '../../shared/ui/fields'
import {
  addKnowledgeDocument,
  createKnowledgeCollection,
  createMcpServer,
  createRegistryTool,
  createSkill,
  deleteKnowledgeCollection,
  deleteKnowledgeDocument,
  deleteMcpServer,
  deleteMemory,
  deleteRegistryTool,
  deleteSkill,
  listBuiltinTools,
  listKnowledgeCollections,
  listKnowledgeDocumentChunks,
  listKnowledgeDocuments,
  listMcpServers,
  listRegistryTools,
  listSkills,
  listToolVersions,
  searchKnowledge,
  searchMemory,
  updateMcpServer,
  updateRegistryTool,
  updateSkill,
  type BuiltinToolDef,
  type KnowledgeChunk,
  type KnowledgeCollection,
  type KnowledgeDocument,
  type KnowledgeHit,
  type McpServer,
  type MemoryItem,
  type RegistryTool,
  type SkillItem,
} from './api'

type Category = 'tools' | 'knowledge' | 'mcp' | 'skills' | 'memory'

const CATEGORIES: Array<{ key: Category; label: string; en: string; desc: string }> = [
  { key: 'tools', label: '工具', en: 'Tools', desc: '系统预置与平台工具（Agent 可引用）' },
  { key: 'knowledge', label: '知识库', en: 'Knowledge', desc: '文档切片、pgvector 检索与测试' },
  { key: 'mcp', label: 'MCP 服务器', en: 'MCP', desc: '模型上下文协议服务连接' },
  { key: 'skills', label: '技能', en: 'Skills', desc: '可复用技能定义（LLM / Script）' },
  { key: 'memory', label: '长期记忆', en: 'Memory', desc: 'LangGraph Store 命名空间浏览' },
]

const btnPrimary = 'inline-flex h-[30px] cursor-pointer items-center gap-1 rounded-md bg-[var(--primary)] px-3 text-[13px] font-medium text-white hover:brightness-95 disabled:cursor-not-allowed disabled:opacity-50'
const btnGhost = 'inline-flex h-[30px] cursor-pointer items-center gap-1 rounded-md border border-[var(--line-strong)] bg-[var(--surface)] px-2.5 text-[13px] text-[var(--ink-2)] hover:bg-[var(--bg)] disabled:opacity-50'
const btnDanger = 'inline-flex h-[30px] cursor-pointer items-center rounded-md border border-rose-200 bg-rose-50 px-2.5 text-[13px] text-rose-700 hover:bg-rose-100'
const cardCls = 'rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4'

function errText(e: unknown): string {
  if (e instanceof ApiError) return `${e.code}: ${e.message}`
  return e instanceof Error ? e.message : String(e)
}

function parseJsonObject(text: string): Record<string, unknown> {
  const trimmed = text.trim()
  if (!trimmed) return {}
  const parsed = JSON.parse(trimmed) as unknown
  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) throw new Error('必须是 JSON 对象')
  return parsed as Record<string, unknown>
}

function Badge({ children, tone = 'neutral' }: { children: React.ReactNode; tone?: 'neutral' | 'primary' | 'success' | 'warning' | 'danger' }) {
  const map = {
    neutral: 'bg-[var(--bg)] text-[var(--ink-2)]',
    primary: 'bg-[var(--primary-weak)] text-[var(--primary)]',
    success: 'bg-emerald-50 text-emerald-700',
    warning: 'bg-[var(--warning-weak)] text-[var(--warning)]',
    danger: 'bg-rose-50 text-rose-700',
  }
  return <span className={`inline-flex flex-none items-center rounded px-1.5 py-0.5 text-[11px] font-medium ${map[tone]}`}>{children}</span>
}

function Banner({ error, notice }: { error?: string; notice?: string }) {
  if (!error && !notice) return null
  return (
    <div className="flex flex-none flex-col gap-1 px-4 pt-3">
      {error ? <div className="rounded-md bg-rose-50 px-3 py-2 text-[13px] text-rose-700" role="alert" data-testid="res-error">{error}</div> : null}
      {notice ? <div className="rounded-md bg-emerald-50 px-3 py-2 text-[13px] text-emerald-700" data-testid="res-notice">{notice}</div> : null}
    </div>
  )
}

function ListPane({ title, count, search, onSearch, action, children }: {
  title: string
  count: number
  search?: string
  onSearch?: (v: string) => void
  action?: React.ReactNode
  children: React.ReactNode
}) {
  return (
    <section className="flex max-h-[42vh] w-full flex-none flex-col border-b border-[var(--line)] bg-[var(--surface)] lg:max-h-none lg:w-[340px] lg:border-b-0 lg:border-r">
      <div className="flex flex-none flex-col gap-2 border-b border-[var(--line)] p-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <span className="text-[14px] font-semibold text-[var(--ink)]">{title}</span>
            <span className="rounded-full bg-[var(--bg)] px-1.5 text-[11px] text-[var(--muted)]">{count}</span>
          </div>
          {action}
        </div>
        {onSearch ? (
          <input data-testid="resource-list-search" className={`${inputCls} h-[28px] w-full text-[13px]`} placeholder="搜索名称 / id / 描述" value={search} onChange={(e) => onSearch(e.target.value)} />
        ) : null}
      </div>
      <div className="flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto p-2">{children}</div>
    </section>
  )
}

function Workspace({ children }: { children: React.ReactNode }) {
  return <main className="min-w-0 flex-1 overflow-y-auto bg-[var(--bg)] p-4">{children}</main>
}

function EmptyWorkspace({ title, desc, children }: { title: string; desc: string; children?: React.ReactNode }) {
  return (
    <div className="flex w-full max-w-[760px] flex-col gap-4 self-start pt-2">
      <div>
        <h2 className="text-[17px] font-semibold text-[var(--ink)]">{title}</h2>
        <p className="mt-1 text-[13px] leading-relaxed text-[var(--ink-2)]">{desc}</p>
      </div>
      {children}
    </div>
  )
}

function PresetCard({ title, desc, tag, onClick }: { title: string; desc: string; tag?: string; onClick: () => void }) {
  return (
    <button type="button" className="flex flex-col items-start gap-1 rounded-xl border border-[var(--line)] bg-[var(--surface)] p-3 text-left transition-colors hover:border-[var(--primary-line)] hover:bg-[var(--primary-weak)]/40" onClick={onClick}>
      <div className="flex w-full items-center gap-2">
        <span className="text-[14px] font-medium text-[var(--ink)]">{title}</span>
        {tag ? <Badge tone="primary">{tag}</Badge> : null}
      </div>
      <span className="text-[12px] leading-relaxed text-[var(--muted)]">{desc}</span>
    </button>
  )
}

function Section({ title, extra, children }: { title: string; extra?: React.ReactNode; children: React.ReactNode }) {
  return (
    <section className={cardCls}>
      <div className="mb-3 flex items-center justify-between gap-2">
        <h3 className="text-[14px] font-semibold text-[var(--ink)]">{title}</h3>
        {extra}
      </div>
      {children}
    </section>
  )
}

function DetailHeader({ title, subtitle, badges, actions }: { title: string; subtitle?: string; badges?: React.ReactNode; actions?: React.ReactNode }) {
  return (
    <div className="mb-4 flex flex-wrap items-start justify-between gap-3 border-b border-[var(--line)] pb-3">
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="truncate text-[17px] font-semibold text-[var(--ink)]">{title}</h2>
          {badges}
        </div>
        {subtitle ? <div className="mt-0.5 font-mono text-[12px] text-[var(--muted)]">{subtitle}</div> : null}
      </div>
      {actions ? <div className="flex flex-none items-center gap-2">{actions}</div> : null}
    </div>
  )
}

export default function ResourcesPage() {
  const [params] = useSearchParams()
  const raw = params.get('category') as Category | null
  const category: Category = raw && CATEGORIES.some((c) => c.key === raw) ? raw : 'tools'
  const meta = CATEGORIES.find((c) => c.key === category) ?? CATEGORIES[0]
  const from = params.get('from') || ''
  const fromAgent = from.startsWith('agent:') ? decodeURIComponent(from.slice('agent:'.length)) : ''

  useEffect(() => {
    document.title = `资源中心 / ${meta.label} · Agent Studio`
  }, [meta.label])

  return (
    <div className="flex h-full min-h-0 flex-col bg-[var(--bg)]">
      <header className="flex h-[56px] flex-none items-center gap-3 border-b border-[var(--line)] bg-[var(--surface)] px-4">
        {fromAgent ? (
          <Link
            to={`/agents/${fromAgent}`}
            data-testid="resource-back-agent"
            className="flex h-[28px] flex-none items-center gap-1 rounded-md border border-[var(--line)] px-2 text-[12px] text-[var(--ink-2)] hover:bg-[var(--bg)]"
          >
            ← 返回 Agent {fromAgent}
          </Link>
        ) : null}
        <div className="flex min-w-0 flex-col">
          <div className="flex items-center gap-2">
            <h1 className="text-[16px] font-semibold text-[var(--ink)]">资源中心</h1>
            <span className="rounded-full bg-[var(--primary-weak)] px-2 py-0.5 text-[11px] font-medium text-[var(--primary)]">{meta.label}</span>
            <span className="rounded-full border border-[var(--line)] px-2 py-0.5 text-[11px] text-[var(--muted)]">Platform Resources</span>
          </div>
          <div className="truncate text-[12px] text-[var(--muted)]">{meta.desc}</div>
        </div>
        <div className="ml-auto hidden items-center gap-1.5 text-[12px] text-[var(--muted)] md:flex">
          <span>平台资源</span>
          <span>·</span>
          <span>Agent 通过引用 / 快照使用</span>
        </div>
      </header>
      <nav
        className="flex flex-none items-center gap-1 overflow-x-auto border-b border-[var(--line)] bg-[var(--surface)] px-3 py-1.5 lg:hidden"
        aria-label="资源分类（移动端）"
        data-testid="resource-category-mobile"
      >
        {CATEGORIES.map((c) => {
          const active = c.key === category
          return (
            <Link
              key={c.key}
              to={`/resources?category=${c.key}${from ? `&from=${encodeURIComponent(from)}` : ''}`}
              aria-current={active ? 'page' : undefined}
              data-testid={`mobile-resource-cat-${c.key}`}
              className={`flex h-[26px] flex-none items-center rounded-full border px-2.5 text-[12px] ${
                active ? 'border-[var(--primary-line)] bg-[var(--primary-weak)] font-medium text-[var(--primary)]' : 'border-[var(--line)] text-[var(--ink-2)]'
              }`}
            >
              {c.label}
            </Link>
          )
        })}
      </nav>
      <div className="flex min-h-0 flex-1">
        {category === 'tools' ? <ToolsWorkspace /> : null}
        {category === 'knowledge' ? <KnowledgeWorkspace /> : null}
        {category === 'mcp' ? <McpWorkspace /> : null}
        {category === 'skills' ? <SkillsWorkspace /> : null}
        {category === 'memory' ? <MemoryWorkspace /> : null}
      </div>
    </div>
  )
}

/* ------------------------------------------------------------------ Tools */

interface ToolFormState {
  id: string
  name: string
  description: string
  type: string
  config: string
  input_schema: string
  timeout_seconds: string
  retry: string
  consequential: boolean
  approval_required: boolean
  enabled: boolean
}

function emptyToolForm(patch: Partial<ToolFormState> = {}): ToolFormState {
  return {
    id: '',
    name: '',
    description: '',
    type: 'http',
    config: '{\n  "method": "GET",\n  "url": "https://api.example.com/items/{id}",\n  "secret_ref": "env:MY_SERVICE_TOKEN"\n}',
    input_schema: '{\n  "type": "object",\n  "properties": {}\n}',
    timeout_seconds: '10',
    retry: '{\n  "max_retries": 1,\n  "backoff_ms": 200\n}',
    consequential: false,
    approval_required: false,
    enabled: true,
    ...patch,
  }
}

function toolToForm(t: RegistryTool): ToolFormState {
  return {
    id: t.id,
    name: t.name ?? '',
    description: t.description ?? '',
    type: 'http',
    config: JSON.stringify(t.config ?? {}, null, 2),
    input_schema: JSON.stringify(t.input_schema ?? {}, null, 2),
    timeout_seconds: t.timeout_seconds == null ? '' : String(t.timeout_seconds),
    retry: JSON.stringify(t.retry ?? {}, null, 2),
    consequential: Boolean(t.consequential),
    approval_required: Boolean(t.approval_required),
    enabled: t.enabled !== false,
  }
}

function ToolsWorkspace() {
  const [tools, setTools] = useState<RegistryTool[]>([])
  const [builtins, setBuiltins] = useState<BuiltinToolDef[]>([])
  const [versions, setVersions] = useState<Array<{ version: number; created_at?: string; type?: string }>>([])
  const [search, setSearch] = useState('')
  const [selectedId, setSelectedId] = useState('')
  const [selectedBuiltinId, setSelectedBuiltinId] = useState('')
  const [mode, setMode] = useState<'detail' | 'create' | 'edit'>('detail')
  const [form, setForm] = useState<ToolFormState>(emptyToolForm())
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [confirmDelete, setConfirmDelete] = useState(false)

  const reload = useCallback(async () => {
    try {
      const res = await listRegistryTools()
      const list = res.tools ?? []
      setTools(list)
      setError('')
      setSelectedId((prev) => (prev && list.some((t) => t.id === prev) ? prev : ''))
    } catch (e) {
      setError(errText(e))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { void reload() }, [reload])
  useEffect(() => {
    void listBuiltinTools().then((r) => setBuiltins(r.tools ?? [])).catch(() => { /* ignore */ })
  }, [])

  const selected = tools.find((t) => t.id === selectedId)
  const selectedBuiltin = builtins.find((b) => b.id === selectedBuiltinId)

  useEffect(() => {
    if (!selected) { setVersions([]); return }
    let alive = true
    void listToolVersions(selected.id).then((r) => { if (alive) setVersions(r.versions ?? []) }).catch(() => { if (alive) setVersions([]) })
    return () => { alive = false }
  }, [selected])

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase()
    if (!q) return tools
    return tools.filter((t) => t.id.toLowerCase().includes(q) || (t.name ?? '').toLowerCase().includes(q) || (t.description ?? '').toLowerCase().includes(q))
  }, [tools, search])

  const filteredBuiltins = useMemo(() => {
    const q = search.trim().toLowerCase()
    if (!q) return builtins
    return builtins.filter((b) => b.id.toLowerCase().includes(q) || (b.name ?? '').toLowerCase().includes(q) || (b.description ?? '').toLowerCase().includes(q))
  }, [builtins, search])

  const openCreate = (patch: Partial<ToolFormState> = {}) => {
    setMode('create'); setSelectedId(''); setSelectedBuiltinId(''); setForm(emptyToolForm(patch)); setConfirmDelete(false); setNotice(''); setError('')
  }
  const formConfig = (() => { try { return parseJsonObject(form.config) } catch { return {} } })()
  const updateFormConfig = (patch: Record<string, unknown>) => {
    setForm((prev) => {
      let cfg: Record<string, unknown> = {}
      try { cfg = parseJsonObject(prev.config) } catch { cfg = {} }
      const next = { ...cfg, ...patch }
      for (const [k, v] of Object.entries(patch)) if (v === undefined) delete next[k]
      return { ...prev, config: JSON.stringify(next, null, 2) }
    })
  }
  const openDetail = (id: string) => { setSelectedId(id); setSelectedBuiltinId(''); setMode('detail'); setConfirmDelete(false); setNotice(''); setError('') }
  const openBuiltinDetail = (id: string) => { setSelectedBuiltinId(id); setSelectedId(''); setMode('detail'); setConfirmDelete(false); setNotice(''); setError('') }
  const openEdit = () => { if (!selected) return; setMode('edit'); setForm(toolToForm(selected)); setError('') }

  const save = async () => {
    setSaving(true); setError(''); setNotice('')
    try {
      const config = parseJsonObject(form.config)
      const inputSchema = parseJsonObject(form.input_schema)
      const retryObj = parseJsonObject(form.retry)
      const payload: Record<string, unknown> = {
        name: form.name.trim(),
        description: form.description.trim(),
        type: form.type,
        config,
        input_schema: inputSchema,
        timeout_seconds: form.timeout_seconds.trim() ? Number(form.timeout_seconds) : null,
        retry: Object.keys(retryObj).length ? retryObj : null,
        consequential: form.consequential,
        approval_required: form.approval_required,
        enabled: form.enabled,
      }
      if (mode === 'create') {
        const created = await createRegistryTool({ id: form.id.trim(), ...payload })
        await reload()
        setSelectedBuiltinId('')
        setSelectedId(created.id || form.id.trim())
        setMode('detail')
        setNotice('平台工具已创建（v1）')
      } else if (mode === 'edit' && selected) {
        const updated = await updateRegistryTool(selected.id, payload)
        await reload()
        setMode('detail')
        setNotice(`已保存，新版本 v${updated.version ?? '?'}`)
      }
    } catch (e) {
      setError(e instanceof SyntaxError ? 'JSON 字段格式无效，请检查 config / input_schema / retry' : errText(e))
    } finally {
      setSaving(false)
    }
  }

  const removeSelected = async () => {
    if (!selected) return
    try {
      await deleteRegistryTool(selected.id)
      setSelectedId(''); setSelectedBuiltinId(''); setConfirmDelete(false); setNotice('平台工具已删除')
      await reload()
    } catch (e) { setError(errText(e)) }
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-y-auto lg:flex-row lg:overflow-hidden">
      <ListPane
        title="工具"
        count={builtins.length + tools.length}
        search={search}
        onSearch={setSearch}
        action={<button type="button" data-testid="tool-new" className={btnPrimary} onClick={() => openCreate()}>＋ 新建工具</button>}
      >
        {loading ? <div className="px-2 py-3 text-[13px] text-[var(--muted)]">加载中…</div> : null}
        <div className="flex flex-col gap-1" data-testid="builtin-tools-list">
          <div className="flex items-center gap-1.5 px-1.5 pb-1 pt-1 text-[11px] font-semibold uppercase tracking-wide text-[var(--muted)]" data-testid="tool-group-builtin">
            <span>系统预置</span>
            <span className="rounded-full bg-[var(--bg)] px-1.5 text-[11px] font-normal">{filteredBuiltins.length}</span>
          </div>
          {filteredBuiltins.map((b) => (
            <button
              key={b.id}
              type="button"
              data-testid={`builtin-tool-item-${b.id}`}
              className={`flex cursor-pointer flex-col gap-1 rounded-lg border px-2.5 py-2 text-left text-[13px] transition-colors ${selectedBuiltinId === b.id && mode !== 'create' ? 'border-[var(--primary-line)] bg-[var(--primary-weak)]' : 'border-transparent hover:border-[var(--line)] hover:bg-[var(--bg)]'}`}
              onClick={() => openBuiltinDetail(b.id)}
            >
              <div className="flex items-center gap-1.5">
                <span className="min-w-0 flex-1 truncate font-medium text-[var(--ink)]">{b.name || b.id}</span>
                <Badge tone="primary">系统预置</Badge>
              </div>
              <div className="flex items-center gap-1.5 text-[12px] text-[var(--muted)]">
                <span className="truncate font-mono">{b.id}</span>
                <span>·</span><span>{b.type || 'builtin'}</span>
              </div>
            </button>
          ))}
          {builtins.length > 0 && !filteredBuiltins.length ? <div className="px-2 py-1.5 text-[12px] text-[var(--muted)]">无匹配系统预置工具</div> : null}
          {!builtins.length && !loading ? <div className="px-2 py-1.5 text-[12px] text-[var(--muted)]">暂无系统预置工具</div> : null}
        </div>
        <div className="mt-2 flex flex-col gap-1 border-t border-[var(--line)] pt-2" data-testid="platform-tools-list">
          <div className="flex items-center gap-1.5 px-1.5 pb-1 pt-1 text-[11px] font-semibold uppercase tracking-wide text-[var(--muted)]" data-testid="tool-group-platform">
            <span>平台工具</span>
            <span className="rounded-full bg-[var(--bg)] px-1.5 text-[11px] font-normal">{filtered.length}</span>
          </div>
          {filtered.map((t) => (
            <button
              key={t.id}
              type="button"
              data-testid={`tool-item-${t.id}`}
              className={`flex cursor-pointer flex-col gap-1 rounded-lg border px-2.5 py-2 text-left text-[13px] transition-colors ${selectedId === t.id && mode !== 'create' ? 'border-[var(--primary-line)] bg-[var(--primary-weak)]' : 'border-transparent hover:border-[var(--line)] hover:bg-[var(--bg)]'}`}
              onClick={() => openDetail(t.id)}
            >
              <div className="flex items-center gap-1.5">
                <span className="min-w-0 flex-1 truncate font-mono text-[12px] font-medium text-[var(--ink)]">{t.name || t.id}</span>
                <Badge tone="neutral">v{t.version ?? 1}</Badge>
              </div>
              <div className="flex items-center gap-1.5 text-[12px] text-[var(--muted)]">
                <span className="font-mono">{t.id}</span>
                <span>·</span><span>{t.type}</span>
                {t.approval_required ? <Badge tone="warning">审批</Badge> : null}
              </div>
            </button>
          ))}
          {!loading && tools.length === 0 ? <div className="px-2 py-2 text-[12px] text-[var(--muted)]">暂无平台工具，可点击上方「新建工具」创建。</div> : null}
          {!loading && tools.length > 0 && !filtered.length ? <div className="px-2 py-2 text-[12px] text-[var(--muted)]">无匹配平台工具</div> : null}
        </div>
      </ListPane>
      <Workspace>
        <Banner error={error} notice={notice} />
        {mode === 'create' || mode === 'edit' ? (
          <div className="flex w-full max-w-[820px] flex-col gap-4 self-start" data-testid="tool-form">
            <DetailHeader
              title={mode === 'create' ? '新建平台工具' : `编辑平台工具 · ${selected?.id ?? ''}`}
              subtitle={mode === 'edit' ? `当前 v${selected?.version ?? 1}，保存定义变更会自动递增版本并保留历史快照` : '保存后生成平台工具 v1，可在 Agent 工具模块中引用'}
              actions={<button type="button" className={btnGhost} onClick={() => { setMode('detail'); setError('') }}>取消</button>}
            />
            <Section title="基本信息">
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                <F label="工具 id" hint="唯一标识，创建后不可修改" full>
                  <TextInput testId="tool-form-id" mono value={form.id} readOnly={mode === 'edit'} placeholder="crm_query" onChange={(v) => setForm({ ...form, id: v })} />
                </F>
                <F label="名称">
                  <TextInput value={form.name} placeholder="CRM 客户查询" onChange={(v) => setForm({ ...form, name: v })} />
                </F>
                <F label="工具类型" hint="平台工具仅支持固定地址的 HTTP 调用；系统内置工具（含 mcp_call / skill_call）请在 Agent 构建页添加系统预置工具">
                  <div className="flex h-[36px] items-center rounded-md border border-[var(--line)] bg-[var(--bg)] px-2.5 text-[13px] text-[var(--ink-2)]" data-testid="tool-form-type-label">
                    HTTP 工具
                  </div>
                </F>
                <F label="描述" hint="说明用途与调用时机" full>
                  <TextInput value={form.description} onChange={(v) => setForm({ ...form, description: v })} />
                </F>
                <div className="flex flex-col justify-end gap-1.5">
                  <Switch checked={form.consequential} onChange={(v) => setForm({ ...form, consequential: v })} label="敏感操作（consequential）" />
                </div>
                <div className="flex flex-col justify-end gap-1.5">
                  <Switch checked={form.approval_required} onChange={(v) => setForm({ ...form, approval_required: v })} label="调用前需要人工审批" />
                </div>
              </div>
            </Section>
            <Section title="连接与调用参数">
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                <F label="超时时间（秒）">
                  <TextInput type="number" value={form.timeout_seconds} onChange={(v) => setForm({ ...form, timeout_seconds: v })} />
                </F>
                <F label="retry" hint="JSON：max_retries / backoff_ms">
                  <JsonTextarea value={(() => { try { return parseJsonObject(form.retry) } catch { return {} } })()} onChange={(v) => setForm({ ...form, retry: JSON.stringify(v, null, 2) })} rows={3} />
                </F>
                {form.type === 'http' ? (
                  <>
                    <F label="请求方法" hint="HTTP method">
                      <Select testId="tool-form-method" value={String(formConfig.method ?? 'GET')} onChange={(v) => updateFormConfig({ method: v })} options={['GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD'].map((m) => ({ value: m, label: m }))} />
                    </F>
                    <F label="请求地址" hint="支持 {param} 路径占位符；headers / secret_ref / params 在下方 config 中配置">
                      <TextInput testId="tool-form-url" mono value={String(formConfig.url ?? '')} placeholder="https://api.example.com/items/{id}" onChange={(v) => updateFormConfig({ url: v })} />
                    </F>
                  </>
                ) : null}
                <F label="config" hint="JSON；http 工具包含 method/url 及可选 headers/secret_ref/params">
                  <JsonTextarea value={(() => { try { return parseJsonObject(form.config) } catch { return {} } })()} onChange={(v) => setForm({ ...form, config: JSON.stringify(v, null, 2) })} rows={8} />
                </F>
                <F label="input_schema" hint="JSON Schema">
                  <JsonTextarea value={(() => { try { return parseJsonObject(form.input_schema) } catch { return {} } })()} onChange={(v) => setForm({ ...form, input_schema: JSON.stringify(v, null, 2) })} rows={8} />
                </F>
              </div>
            </Section>
            <div className="flex items-center justify-end gap-2">
              <button type="button" className={btnGhost} onClick={() => { setMode('detail'); setError('') }}>取消</button>
              <button type="button" data-testid="tool-save" className={btnPrimary} disabled={saving || (mode === 'create' && !form.id.trim())} onClick={() => void save()}>
                {saving ? '保存中…' : mode === 'create' ? '创建平台工具' : '保存并生成新版本'}
              </button>
            </div>
          </div>
        ) : selectedBuiltin ? (
          <div className="flex w-full max-w-[820px] flex-col gap-4 self-start" data-testid="builtin-tool-detail">
            <DetailHeader
              title={selectedBuiltin.name || selectedBuiltin.id}
              subtitle={selectedBuiltin.id}
              badges={<><Badge tone="primary">系统预置</Badge><Badge tone="neutral">{selectedBuiltin.type || 'builtin'}</Badge></>}
            />
            {selectedBuiltin.description ? <div className="text-[13px] leading-relaxed text-[var(--ink-2)]">{selectedBuiltin.description}</div> : null}
            <Section title="config">
              <pre className="max-h-64 overflow-auto rounded-md bg-[var(--bg)] p-3 font-mono text-[12px] text-[var(--ink-2)]">{JSON.stringify(selectedBuiltin.config ?? {}, null, 2)}</pre>
            </Section>
            <Section title="input_schema">
              <pre className="max-h-64 overflow-auto rounded-md bg-[var(--bg)] p-3 font-mono text-[12px] text-[var(--ink-2)]">{JSON.stringify(selectedBuiltin.input_schema ?? {}, null, 2)}</pre>
            </Section>
            <div className="text-[13px] text-[var(--muted)]">系统预置工具随 runtime 内置，无需创建即可在 Agent 中使用。</div>
          </div>
        ) : selected ? (
          <div className="flex w-full max-w-[820px] flex-col gap-4 self-start" data-testid="tool-detail">
            <DetailHeader
              title={selected.name || selected.id}
              subtitle={selected.id}
              badges={<><Badge tone="primary">{selected.type}</Badge><Badge tone="neutral">v{selected.version ?? 1}</Badge><Badge tone={selected.enabled ? 'success' : 'neutral'}>{selected.enabled ? '启用' : '停用'}</Badge></>}
              actions={
                <>
                  <button type="button" data-testid="tool-edit" className={btnGhost} onClick={openEdit}>编辑</button>
                  {confirmDelete ? (
                    <>
                      <button type="button" data-testid="tool-confirm-delete" className={btnDanger} onClick={() => void removeSelected()}>确认删除</button>
                      <button type="button" className={btnGhost} onClick={() => setConfirmDelete(false)}>取消</button>
                    </>
                  ) : (
                    <button type="button" data-testid="tool-delete" className={btnGhost} onClick={() => setConfirmDelete(true)}>删除</button>
                  )}
                </>
              }
            />
            {selected.description ? <div className="text-[13px] leading-relaxed text-[var(--ink-2)]">{selected.description}</div> : null}
            <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
              {[
                ['超时', selected.timeout_seconds != null ? `${selected.timeout_seconds}s` : '默认 10s'],
                ['重试', selected.retry ? JSON.stringify(selected.retry) : '默认'],
                ['敏感操作', selected.consequential ? '是' : '否'],
                ['需要审批', selected.approval_required ? '是' : '否'],
              ].map(([label, value]) => (
                <div key={label} className="rounded-lg border border-[var(--line)] bg-[var(--surface)] p-3">
                  <div className="text-[12px] text-[var(--muted)]">{label}</div>
                  <div className="mt-0.5 font-mono text-[13px] text-[var(--ink)]">{value}</div>
                </div>
              ))}
            </div>
            <Section title="config">
              <pre className="max-h-64 overflow-auto rounded-md bg-[var(--bg)] p-3 font-mono text-[12px] text-[var(--ink-2)]">{JSON.stringify(selected.config ?? {}, null, 2)}</pre>
            </Section>
            <Section title="input_schema">
              <pre className="max-h-64 overflow-auto rounded-md bg-[var(--bg)] p-3 font-mono text-[12px] text-[var(--ink-2)]">{JSON.stringify(selected.input_schema ?? {}, null, 2)}</pre>
            </Section>
            <Section title="版本历史">
              <div className="flex flex-col gap-1" data-testid="tool-versions">
                {versions.map((v, i) => (
                  <div key={v.version} className="flex items-center gap-2 rounded-md bg-[var(--bg)] px-2.5 py-1.5 text-[13px]">
                    <Badge tone={i === 0 ? 'primary' : 'neutral'}>v{v.version}</Badge>
                    <span className="text-[12px] text-[var(--muted)]">{v.created_at || '—'}</span>
                    {i === 0 ? <span className="ml-auto text-[12px] text-[var(--muted)]">当前版本</span> : null}
                  </div>
                ))}
                {!versions.length ? <div className="text-[13px] text-[var(--muted)]">暂无历史版本信息</div> : null}
              </div>
            </Section>
          </div>
        ) : (
          <EmptyWorkspace title="工具资源" desc="从左侧选择系统预置工具或平台工具查看详情；平台工具用于维护可被多个 Agent 引用的业务服务（HTTP/MCP 等），发布 Agent 时会固化引用版本快照。">
            <div className="flex flex-wrap gap-2">
              <button type="button" data-testid="preset-http-tool" className={btnPrimary} onClick={() => openCreate({ id: 'my_http_tool', name: '业务 HTTP 接口' })}>＋ 新建平台 HTTP 工具</button>
            </div>
            <Section title="使用说明">
              <div className="flex flex-col gap-1.5 text-[13px] leading-relaxed text-[var(--ink-2)]">
                <div>· 系统预置工具随 runtime 内置，无需创建即可在 Agent 工具模块中使用。</div>
                <div>· 平台工具支持版本化与 Agent 引用快照；点击左侧工具可查看 config、input_schema 与版本历史。</div>
                <div>· 新建平台工具后可被多个 Agent 引用，发布 Agent 时固化当前引用版本。</div>
              </div>
            </Section>
          </EmptyWorkspace>
        )}
      </Workspace>
    </div>
  )
}

/* -------------------------------------------------------------- Knowledge */

function KnowledgeWorkspace() {
  const [collections, setCollections] = useState<KnowledgeCollection[]>([])
  const [selectedId, setSelectedId] = useState('')
  const [docs, setDocs] = useState<KnowledgeDocument[]>([])
  const [selectedDocId, setSelectedDocId] = useState('')
  const [chunks, setChunks] = useState<KnowledgeChunk[]>([])
  const [chunksLoading, setChunksLoading] = useState(false)
  const [searchOpen, setSearchOpen] = useState(false)
  const [hits, setHits] = useState<KnowledgeHit[]>([])
  const [query, setQuery] = useState('')
  const [search, setSearch] = useState('')
  const [mode, setMode] = useState<'detail' | 'create'>('detail')
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [docFormOpen, setDocFormOpen] = useState(false)
  const [docTitle, setDocTitle] = useState('')
  const [docContent, setDocContent] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [confirmDelete, setConfirmDelete] = useState(false)

  const reload = useCallback(async () => {
    try {
      const res = await listKnowledgeCollections()
      const list = res.collections ?? []
      setCollections(list)
      setSelectedId((prev) => (prev && list.some((c) => c.collection_id === prev) ? prev : list[0]?.collection_id ?? ''))
      setError('')
    } catch (e) { setError(errText(e)) }
  }, [])

  useEffect(() => { void reload() }, [reload])

  const selected = collections.find((c) => c.collection_id === selectedId)

  const loadDocs = useCallback(async (cid: string) => {
    if (!cid) { setDocs([]); return }
    try { setDocs((await listKnowledgeDocuments(cid)).documents ?? []) } catch (e) { setError(errText(e)) }
  }, [])
  useEffect(() => { void loadDocs(selectedId); setHits([]); setSelectedDocId('') }, [selectedId, loadDocs])

  useEffect(() => {
    if (!docs.length) { setSelectedDocId(''); return }
    setSelectedDocId((prev) => (prev && docs.some((d) => d.document_id === prev) ? prev : docs[0].document_id))
  }, [docs])

  useEffect(() => {
    if (!selectedDocId) { setChunks([]); return }
    let alive = true
    setChunksLoading(true)
    void listKnowledgeDocumentChunks(selectedDocId)
      .then((res) => { if (alive) setChunks(res.chunks ?? []) })
      .catch((e) => { if (alive) { setChunks([]); setError(errText(e)) } })
      .finally(() => { if (alive) setChunksLoading(false) })
    return () => { alive = false }
  }, [selectedDocId])

  const filtered = collections.filter((c) => !search.trim() || c.name.toLowerCase().includes(search.trim().toLowerCase()) || c.collection_id.includes(search.trim()))

  const createCollection = async (presetDoc = false) => {
    setError(''); setNotice('')
    try {
      const col = await createKnowledgeCollection({ name: name.trim(), description: description.trim() })
      if (presetDoc) {
        await addKnowledgeDocument(col.collection_id, {
          title: '示例：产品使用指南',
          content: '这是一个示例知识文档。可在「文档」中继续导入企业知识，系统会自动切片并生成 embedding 供检索。',
        })
      }
      setName(''); setDescription(''); setMode('detail'); setSelectedId(col.collection_id)
      setNotice(presetDoc ? '已创建知识库并导入示例文档' : '知识库已创建')
      await reload()
    } catch (e) { setError(errText(e)) }
  }

  const createPreset = async () => {
    setError(''); setNotice('')
    try {
      const col = await createKnowledgeCollection({ name: '帮助中心知识库', description: '预置示例知识库，可直接导入文档并测试检索' })
      await addKnowledgeDocument(col.collection_id, {
        title: '提前结清指南',
        content: '提前结清办理流程：请在官方 APP 提交提前结清申请，并以系统显示的结清金额为准。',
      })
      setSelectedId(col.collection_id); setMode('detail')
      setNotice('已创建「帮助中心知识库」并导入示例文档')
      await reload()
    } catch (e) { setError(errText(e)) }
  }

  const addDoc = async () => {
    if (!selectedId) return
    try {
      await addKnowledgeDocument(selectedId, { title: docTitle, content: docContent })
      setDocTitle(''); setDocContent(''); setDocFormOpen(false); setNotice('文档已导入并完成切片')
      await loadDocs(selectedId); await reload()
    } catch (e) { setError(errText(e)) }
  }

  const selectedDoc = docs.find((d) => d.document_id === selectedDocId)

  const runSearch = async () => {
    if (!selectedId || !query.trim()) return
    try { setHits((await searchKnowledge(selectedId, { query: query.trim(), top_k: 5, min_score: 0.0 })).results ?? []) } catch (e) { setError(errText(e)) }
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-y-auto lg:flex-row lg:overflow-hidden">
      <ListPane
        title="知识库集合"
        count={collections.length}
        search={search}
        onSearch={setSearch}
        action={<button type="button" data-testid="knowledge-new" className={btnPrimary} onClick={() => { setMode('create'); setSelectedId(''); setName(''); setDescription(''); setError(''); setSearchOpen(false) }}>＋ 新建</button>}
      >
        {filtered.map((c) => (
          <button
            key={c.collection_id}
            type="button"
            data-testid={`knowledge-item-${c.collection_id}`}
            className={`flex cursor-pointer flex-col gap-1 rounded-lg border px-2.5 py-2 text-left text-[13px] transition-colors ${selectedId === c.collection_id && mode === 'detail' ? 'border-[var(--primary-line)] bg-[var(--primary-weak)]' : 'border-transparent hover:border-[var(--line)] hover:bg-[var(--bg)]'}`}
            onClick={() => { setSelectedId(c.collection_id); setMode('detail'); setConfirmDelete(false); setNotice(''); setSearchOpen(false) }}
          >
            <span className="truncate font-medium text-[var(--ink)]">{c.name}</span>
            <span className="truncate font-mono text-[11px] text-[var(--muted)]">{c.collection_id}</span>
          </button>
        ))}
        {!collections.length ? <div className="px-2 py-4 text-[13px] leading-relaxed text-[var(--muted)]">暂无知识库集合。可从右侧预置模板一键创建。</div> : null}
      </ListPane>
      <Workspace>
        <Banner error={error} notice={notice} />
        {mode === 'create' ? (
          <div className="flex w-full max-w-[820px] flex-col gap-4 self-start" data-testid="knowledge-form">
            <DetailHeader title="新建知识库集合" subtitle="创建后可继续导入文档或使用预置示例文档" actions={<button type="button" className={btnGhost} onClick={() => setMode('detail')}>取消</button>} />
            <Section title="集合信息">
              <div className="flex flex-col gap-3">
                <F label="名称" hint="必填">
                  <TextInput testId="knowledge-form-name" value={name} onChange={setName} placeholder="例如：产品帮助中心" />
                </F>
                <F label="描述">
                  <TextInput rows={2} value={description} onChange={setDescription} />
                </F>
              </div>
            </Section>
            <div className="flex items-center justify-end gap-2">
              <button type="button" className={btnGhost} onClick={() => setMode('detail')}>取消</button>
              <button type="button" data-testid="knowledge-create-empty" className={btnGhost} disabled={!name.trim()} onClick={() => void createCollection(false)}>创建空白集合</button>
              <button type="button" data-testid="knowledge-create-with-doc" className={btnPrimary} disabled={!name.trim()} onClick={() => void createCollection(true)}>创建并导入示例文档</button>
            </div>
          </div>
        ) : selected ? (
          <div className="flex w-full max-w-[820px] flex-col gap-4 self-start" data-testid="knowledge-detail">
            <DetailHeader
              title={selected.name}
              subtitle={selected.collection_id}
              badges={<Badge tone="primary">pgvector</Badge>}
              actions={
                <>
                  <button type="button" data-testid="knowledge-search-toggle" className={searchOpen ? btnPrimary : btnGhost} onClick={() => setSearchOpen((v) => !v)}>
                    {searchOpen ? '收起检索测试' : '检索测试'}
                  </button>
                  <button type="button" data-testid="knowledge-import-toggle" className={btnPrimary} onClick={() => setDocFormOpen((v) => !v)}>＋ 导入文档</button>
                  {confirmDelete ? (
                    <>
                      <button type="button" data-testid="knowledge-confirm-delete" className={btnDanger} onClick={() => void deleteKnowledgeCollection(selected.collection_id).then(() => { setConfirmDelete(false); setSelectedId(''); void reload() })}>确认删除</button>
                      <button type="button" className={btnGhost} onClick={() => setConfirmDelete(false)}>取消</button>
                    </>
                  ) : (
                    <button type="button" className={btnGhost} onClick={() => setConfirmDelete(true)}>删除</button>
                  )}
                </>
              }
            />
            {selected.description ? <div className="text-[13px] text-[var(--ink-2)]">{selected.description}</div> : null}
            {docFormOpen ? (
              <Section title="导入文档" extra={<button type="button" className="text-[13px] text-[var(--ink-2)]" onClick={() => setDocFormOpen(false)}>收起</button>}>
                <div className="flex flex-col gap-3">
                  <F label="标题">
                    <TextInput value={docTitle} onChange={setDocTitle} placeholder="文档标题" />
                  </F>
                  <F label="正文">
                    <TextInput rows={5} value={docContent} onChange={setDocContent} placeholder="粘贴文档内容，导入时自动切片并生成 embedding" />
                  </F>
                  <div className="flex justify-end gap-2">
                    <button type="button" className={btnGhost} onClick={() => setDocFormOpen(false)}>取消</button>
                    <button type="button" data-testid="knowledge-add-document" className={btnPrimary} disabled={!docContent.trim()} onClick={() => void addDoc()}>导入并切片</button>
                  </div>
                </div>
              </Section>
            ) : null}
            <Section title={`文档（${docs.length}）`}>
              <div className="flex flex-col gap-1" data-testid="knowledge-documents">
                {docs.map((d) => {
                  const active = d.document_id === selectedDocId
                  return (
                    <div key={d.document_id} className={`flex items-center gap-2 rounded-md border px-2.5 py-2 text-[13px] ${active ? 'border-[var(--primary-line)] bg-[var(--primary-weak)]' : 'border-transparent bg-[var(--bg)]'}`}>
                      <button type="button" data-testid={`knowledge-doc-item-${d.document_id}`} className="flex min-w-0 flex-1 cursor-pointer items-center gap-2 text-left" onClick={() => setSelectedDocId(d.document_id)}>
                        <span className={`min-w-0 flex-1 truncate font-medium ${active ? 'text-[var(--primary)]' : 'text-[var(--ink)]'}`}>{d.title}</span>
                        <Badge tone={active ? 'primary' : 'neutral'}>{d.chunk_count ?? 0} chunks</Badge>
                      </button>
                      <button type="button" className="text-[12px] text-rose-600 hover:underline" onClick={() => void deleteKnowledgeDocument(d.document_id).then(() => loadDocs(selectedId)).catch((e) => setError(errText(e)))}>删除</button>
                    </div>
                  )
                })}
                {!docs.length ? <div className="text-[13px] text-[var(--muted)]">还没有文档，点击右上角「导入文档」开始。</div> : null}
              </div>
            </Section>
            {selectedDoc ? (
              <Section title="文档详情" extra={<span className="font-mono text-[12px] text-[var(--muted)]">{selectedDoc.document_id}</span>}>
                <div className="flex flex-col gap-4" data-testid="knowledge-document-detail">
                  <div>
                    <div className="mb-1.5 flex items-center gap-2 text-[13px] font-semibold text-[var(--ink)]">
                      <span>{selectedDoc.title}</span>
                      <Badge tone="neutral">{selectedDoc.chunk_count ?? chunks.length} chunks</Badge>
                    </div>
                    <div className="text-[12px] text-[var(--muted)]">原文内容</div>
                    <pre data-testid="knowledge-document-content" className="mt-1 max-h-64 overflow-auto whitespace-pre-wrap rounded-md bg-[var(--bg)] p-3 text-[13px] leading-relaxed text-[var(--ink-2)]">{selectedDoc.content || '（无原文内容）'}</pre>
                  </div>
                  <div>
                    <div className="mb-1.5 text-[13px] font-semibold text-[var(--ink)]">切分片段（{chunks.length}）</div>
                    <div className="flex flex-col gap-2" data-testid="knowledge-document-chunks">
                      {chunksLoading ? <div className="text-[13px] text-[var(--muted)]">切片加载中…</div> : null}
                      {chunks.map((c) => (
                        <div key={c.chunk_id} className="rounded-lg border border-[var(--line)] bg-[var(--surface)] p-3 text-[13px]" data-testid={`knowledge-chunk-${c.chunk_index}`}>
                          <div className="mb-1 flex flex-wrap items-center gap-2 text-[12px] text-[var(--muted)]">
                            <Badge tone="primary">#{c.chunk_index + 1}</Badge>
                            {String((c.metadata as Record<string, unknown> | undefined)?.section ?? '') ? (
                              <span className="truncate text-[11px] text-[var(--ink-2)]">{String((c.metadata as Record<string, unknown>).section)}</span>
                            ) : null}
                            <span className="truncate font-mono text-[11px]">{c.chunk_id}</span>
                          </div>
                          <div className="whitespace-pre-wrap leading-relaxed text-[var(--ink-2)]">{c.content}</div>
                        </div>
                      ))}
                      {!chunksLoading && !chunks.length ? <div className="text-[13px] text-[var(--muted)]">暂无切片信息</div> : null}
                    </div>
                  </div>
                </div>
              </Section>
            ) : null}
          </div>
        ) : (
          <EmptyWorkspace title="知识库" desc="知识库用于 retrieval 节点和检索工具。文档导入后自动切片并写入 pgvector；可以先从预置模板开始，也可以创建空白集合。">
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              <PresetCard title="帮助中心知识库" desc="预置集合 + 示例文档（提前结清指南），创建后可直接测试检索。" tag="推荐模板" onClick={() => void createPreset()} />
              <PresetCard title="空白知识库" desc="自定义名称与描述，从零导入企业文档。" tag="自定义" onClick={() => { setMode('create'); setName(''); setDescription(''); setError('') }} />
            </div>
          </EmptyWorkspace>
        )}
      </Workspace>
      {searchOpen && selected && mode === 'detail' ? (
        <aside className="flex max-h-[42vh] w-full flex-none flex-col border-t border-[var(--line)] bg-[var(--surface)] lg:max-h-none lg:w-[360px] lg:border-l lg:border-t-0" data-testid="knowledge-search-drawer">
          <div className="flex flex-none items-start justify-between gap-2 border-b border-[var(--line)] px-3 py-2.5">
            <div className="min-w-0">
              <div className="text-[13px] font-semibold text-[var(--ink)]">检索测试</div>
              <div className="truncate text-[11px] text-[var(--muted)]">{selected.name} · {selected.collection_id}</div>
            </div>
            <button type="button" data-testid="knowledge-search-close" className={btnGhost} onClick={() => setSearchOpen(false)}>收起 ›</button>
          </div>
          <div className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto p-3">
            <div className="flex gap-2">
              <input data-testid="knowledge-query" className={`${inputCls} min-w-0 flex-1`} placeholder="输入问题，测试语义检索效果" value={query} onChange={(e) => setQuery(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') void runSearch() }} />
              <button type="button" data-testid="knowledge-search" className={btnPrimary} disabled={!query.trim()} onClick={() => void runSearch()}>检索</button>
            </div>
            <div className="flex flex-col gap-2" data-testid="knowledge-search-results">
              {hits.map((h) => (
                <div key={h.chunk_id} className="rounded-lg border border-[var(--line)] bg-[var(--surface)] p-3 text-[13px]">
                  <div className="flex flex-wrap items-center gap-2 text-[12px] text-[var(--muted)]">
                    <span className="font-medium text-[var(--ink-2)]">{h.source}</span>
                    {h.section ? <span className="truncate text-[11px]">{h.section}</span> : null}
                    <Badge tone="primary">hybrid {h.score}</Badge>
                  </div>
                  {h.vector_score != null || h.keyword_score != null ? (
                    <div className="mt-1 font-mono text-[11px] text-[var(--muted)]">
                      vector={h.vector_score ?? '—'} · keyword={h.keyword_score ?? '—'}
                    </div>
                  ) : null}
                  <div className="mt-1.5 leading-relaxed text-[var(--ink-2)]">{h.content}</div>
                </div>
              ))}
              {!hits.length ? <div className="text-[13px] text-[var(--muted)]">检索结果会展示来源、得分和命中的切片内容。</div> : null}
            </div>
          </div>
        </aside>
      ) : null}
    </div>
  )
}

/* -------------------------------------------------------------------- MCP */

interface McpFormState {
  id: string
  name: string
  description: string
  transport: string
  url: string
  command: string
  args: string
  auth_ref: string
  tools_allowlist: string
  enabled: boolean
}

function emptyMcpForm(patch: Partial<McpFormState> = {}): McpFormState {
  return { id: '', name: '', description: '', transport: 'http', url: 'https://mcp.example.com/mcp', command: '', args: '', auth_ref: 'env:MY_MCP_TOKEN', tools_allowlist: '', enabled: true, ...patch }
}

function mcpToForm(s: McpServer): McpFormState {
  return { id: s.id, name: s.name ?? '', description: s.description ?? '', transport: s.transport ?? 'http', url: s.url ?? '', command: s.command ?? '', args: (s.args ?? []).join(', '), auth_ref: s.auth_ref ?? '', tools_allowlist: (s.tools_allowlist ?? []).join(', '), enabled: s.enabled !== false }
}

function McpWorkspace() {
  const [servers, setServers] = useState<McpServer[]>([])
  const [search, setSearch] = useState('')
  const [selectedId, setSelectedId] = useState('')
  const [mode, setMode] = useState<'detail' | 'create' | 'edit'>('detail')
  const [form, setForm] = useState<McpFormState>(emptyMcpForm())
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [confirmDelete, setConfirmDelete] = useState(false)

  const reload = useCallback(async () => {
    try {
      const list = (await listMcpServers()).mcp_servers ?? []
      setServers(list); setError('')
      setSelectedId((prev) => (prev && list.some((s) => s.id === prev) ? prev : ''))
    } catch (e) { setError(errText(e)) }
  }, [])
  useEffect(() => { void reload() }, [reload])
  const selected = servers.find((s) => s.id === selectedId)
  const filtered = servers.filter((s) => !search.trim() || s.id.includes(search.trim()) || (s.name ?? '').toLowerCase().includes(search.trim().toLowerCase()))

  const save = async () => {
    setError(''); setNotice('')
    try {
      const payload = {
        name: form.name.trim(), description: form.description.trim(), transport: form.transport,
        url: form.url.trim(), command: form.command.trim(),
        args: form.args.split(',').map((x) => x.trim()).filter(Boolean),
        auth_ref: form.auth_ref.trim(),
        tools_allowlist: form.tools_allowlist.split(',').map((x) => x.trim()).filter(Boolean),
        enabled: form.enabled,
      }
      if (mode === 'create') {
        const created = await createMcpServer({ id: form.id.trim(), ...payload })
        await reload(); setSelectedId(created.id || form.id.trim()); setMode('detail'); setNotice('MCP 服务器已创建')
      } else if (selected) {
        await updateMcpServer(selected.id, payload)
        await reload(); setMode('detail'); setNotice('MCP 服务器已更新')
      }
    } catch (e) { setError(errText(e)) }
  }

  const openCreate = (patch: Partial<McpFormState>) => { setMode('create'); setSelectedId(''); setForm(emptyMcpForm(patch)); setError(''); setNotice('') }

  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-y-auto lg:flex-row lg:overflow-hidden">
      <ListPane title="MCP 服务器" count={servers.length} search={search} onSearch={setSearch} action={<button type="button" data-testid="mcp-new" className={btnPrimary} onClick={() => openCreate({})}>＋ 新建</button>}>
        {filtered.map((s) => (
          <button key={s.id} type="button" data-testid={`mcp-item-${s.id}`} className={`flex cursor-pointer flex-col gap-1 rounded-lg border px-2.5 py-2 text-left text-[13px] ${selectedId === s.id && mode !== 'create' ? 'border-[var(--primary-line)] bg-[var(--primary-weak)]' : 'border-transparent hover:border-[var(--line)] hover:bg-[var(--bg)]'}`} onClick={() => { setSelectedId(s.id); setMode('detail'); setConfirmDelete(false); setNotice('') }}>
            <span className="truncate font-medium text-[var(--ink)]">{s.name || s.id}</span>
            <span className="flex items-center gap-1.5 text-[12px] text-[var(--muted)]"><span className="font-mono">{s.id}</span><span>·</span><span>{s.transport}</span></span>
          </button>
        ))}
        {!servers.length ? <div className="px-2 py-4 text-[13px] text-[var(--muted)]">暂无 MCP 服务器，点击上方「新建」添加连接。</div> : null}
        {servers.length > 0 && !filtered.length ? <div className="px-2 py-4 text-[13px] text-[var(--muted)]">无匹配 MCP 服务器</div> : null}
      </ListPane>
      <Workspace>
        <Banner error={error} notice={notice} />
        {mode === 'create' || mode === 'edit' ? (
          <div className="flex w-full max-w-[820px] flex-col gap-4 self-start" data-testid="mcp-form">
            <DetailHeader title={mode === 'create' ? '新建 MCP 服务器' : `编辑 MCP 服务器 · ${selected?.id ?? ''}`} actions={<button type="button" className={btnGhost} onClick={() => setMode('detail')}>取消</button>} />
            <Section title="连接配置">
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                <F label="id" hint="创建后不可修改"><TextInput testId="mcp-form-id" mono value={form.id} readOnly={mode === 'edit'} onChange={(v) => setForm({ ...form, id: v })} /></F>
                <F label="名称"><TextInput value={form.name} onChange={(v) => setForm({ ...form, name: v })} /></F>
                <F label="transport"><Select value={form.transport} onChange={(v) => setForm({ ...form, transport: v })} options={['http', 'sse', 'stdio'].map((x) => ({ value: x, label: x }))} /></F>
                {form.transport === 'stdio' ? (
                  <F label="command"><TextInput value={form.command} onChange={(v) => setForm({ ...form, command: v })} /></F>
                ) : (
                  <F label="url"><TextInput mono value={form.url} onChange={(v) => setForm({ ...form, url: v })} /></F>
                )}
                <F label="auth_ref" hint="env:VAR 或 secret://... 引用"><TextInput mono value={form.auth_ref} onChange={(v) => setForm({ ...form, auth_ref: v })} /></F>
                <F label="args" hint="逗号分隔（stdio）"><TextInput value={form.args} onChange={(v) => setForm({ ...form, args: v })} /></F>
                <F label="tools_allowlist" hint="逗号分隔工具名白名单，留空=全部"><TextInput value={form.tools_allowlist} onChange={(v) => setForm({ ...form, tools_allowlist: v })} /></F>
                <F label="描述" full><TextInput value={form.description} onChange={(v) => setForm({ ...form, description: v })} /></F>
              </div>
            </Section>
            <div className="flex items-center justify-end gap-2">
              <button type="button" className={btnGhost} onClick={() => setMode('detail')}>取消</button>
              <button type="button" data-testid="mcp-save" className={btnPrimary} disabled={mode === 'create' && !form.id.trim()} onClick={() => void save()}>保存</button>
            </div>
          </div>
        ) : selected ? (
          <div className="flex w-full max-w-[820px] flex-col gap-4 self-start" data-testid="mcp-detail">
            <DetailHeader title={selected.name || selected.id} subtitle={selected.id} badges={<><Badge tone="primary">{selected.transport}</Badge><Badge tone={selected.enabled ? 'success' : 'neutral'}>{selected.enabled ? '启用' : '停用'}</Badge></>} actions={
              <>
                <button type="button" data-testid="mcp-edit" className={btnGhost} onClick={() => { setMode('edit'); setForm(mcpToForm(selected)); setError('') }}>编辑</button>
                {confirmDelete ? (<><button type="button" className={btnDanger} onClick={() => void deleteMcpServer(selected.id).then(() => { setConfirmDelete(false); setSelectedId(''); void reload() })}>确认删除</button><button type="button" className={btnGhost} onClick={() => setConfirmDelete(false)}>取消</button></>) : <button type="button" className={btnGhost} onClick={() => setConfirmDelete(true)}>删除</button>}
              </>
            } />
            {selected.description ? <div className="text-[13px] text-[var(--ink-2)]">{selected.description}</div> : null}
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              <div className={cardCls}><div className="text-[12px] text-[var(--muted)]">端点 / 命令</div><div className="mt-1 break-all font-mono text-[13px]">{selected.url || selected.command || '—'}</div></div>
              <div className={cardCls}><div className="text-[12px] text-[var(--muted)]">认证引用</div><div className="mt-1 break-all font-mono text-[13px]">{selected.auth_ref || '无'}</div></div>
              <div className={cardCls}><div className="text-[12px] text-[var(--muted)]">工具白名单</div><div className="mt-1 font-mono text-[13px]">{(selected.tools_allowlist ?? []).join(', ') || '全部'}</div></div>
              <div className={cardCls}><div className="text-[12px] text-[var(--muted)]">启动参数</div><div className="mt-1 break-all font-mono text-[13px]">{(selected.args ?? []).join(' ') || '—'}</div></div>
            </div>
          </div>
        ) : (
          <EmptyWorkspace title="MCP 服务器" desc="将外部 MCP 服务接入平台后，可通过 MCP 工具让 Agent 调用其能力。可先选择连接模板，再填写实际地址与认证引用。">
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              <PresetCard title="HTTP MCP 服务" desc="Streamable HTTP 传输，适合远程 MCP Server。" tag="模板" onClick={() => openCreate({ id: 'mcp_http', name: 'HTTP MCP', transport: 'http' })} />
              <PresetCard title="Stdio MCP 服务" desc="本地进程方式启动 MCP Server（command + args）。" tag="模板" onClick={() => openCreate({ id: 'mcp_stdio', name: 'Stdio MCP', transport: 'stdio', url: '', command: 'npx', args: '-y, @modelcontextprotocol/server-filesystem' })} />
            </div>
          </EmptyWorkspace>
        )}
      </Workspace>
    </div>
  )
}

/* ----------------------------------------------------------------- Skills */

interface SkillFormState {
  id: string
  name: string
  description: string
  mode: string
  prompt: string
  script: string
  enabled: boolean
}

function emptySkillForm(patch: Partial<SkillFormState> = {}): SkillFormState {
  return { id: '', name: '', description: '', mode: 'llm', prompt: '', script: '', enabled: true, ...patch }
}

function skillToForm(s: SkillItem): SkillFormState {
  return { id: s.id, name: s.name ?? '', description: s.description ?? '', mode: s.mode ?? 'llm', prompt: s.prompt ?? '', script: s.script ?? '', enabled: s.enabled !== false }
}

function SkillsWorkspace() {
  const [skills, setSkills] = useState<SkillItem[]>([])
  const [search, setSearch] = useState('')
  const [selectedId, setSelectedId] = useState('')
  const [mode, setMode] = useState<'detail' | 'create' | 'edit'>('detail')
  const [form, setForm] = useState<SkillFormState>(emptySkillForm())
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [confirmDelete, setConfirmDelete] = useState(false)

  const reload = useCallback(async () => {
    try {
      const list = (await listSkills()).skills ?? []
      setSkills(list); setError('')
      setSelectedId((prev) => (prev && list.some((s) => s.id === prev) ? prev : ''))
    } catch (e) { setError(errText(e)) }
  }, [])
  useEffect(() => { void reload() }, [reload])
  const selected = skills.find((s) => s.id === selectedId)
  const filtered = skills.filter((s) => !search.trim() || s.id.includes(search.trim()) || (s.name ?? '').toLowerCase().includes(search.trim().toLowerCase()) || (s.description ?? '').toLowerCase().includes(search.trim().toLowerCase()))

  const save = async () => {
    setError(''); setNotice('')
    try {
      const payload = { name: form.name.trim(), description: form.description.trim(), mode: form.mode, prompt: form.prompt, script: form.script, enabled: form.enabled }
      if (mode === 'create') {
        const created = await createSkill({ id: form.id.trim(), ...payload })
        await reload(); setSelectedId(created.id || form.id.trim()); setMode('detail'); setNotice('技能已创建')
      } else if (selected) {
        await updateSkill(selected.id, payload)
        await reload(); setMode('detail'); setNotice('技能已更新')
      }
    } catch (e) { setError(errText(e)) }
  }
  const openCreate = (patch: Partial<SkillFormState> = {}) => { setMode('create'); setSelectedId(''); setForm(emptySkillForm(patch)); setError(''); setNotice('') }

  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-y-auto lg:flex-row lg:overflow-hidden">
      <ListPane title="技能" count={skills.length} search={search} onSearch={setSearch} action={<button type="button" data-testid="skill-new" className={btnPrimary} onClick={() => openCreate()}>＋ 新建</button>}>
        {filtered.map((s) => (
          <button key={s.id} type="button" data-testid={`skill-item-${s.id}`} className={`flex cursor-pointer flex-col gap-1 rounded-lg border px-2.5 py-2 text-left text-[13px] ${selectedId === s.id && mode !== 'create' ? 'border-[var(--primary-line)] bg-[var(--primary-weak)]' : 'border-transparent hover:border-[var(--line)] hover:bg-[var(--bg)]'}`} onClick={() => { setSelectedId(s.id); setMode('detail'); setConfirmDelete(false); setNotice('') }}>
            <div className="flex items-center gap-1.5"><span className="min-w-0 flex-1 truncate font-medium text-[var(--ink)]">{s.name || s.id}</span><Badge tone="neutral">{s.mode}</Badge></div>
            <span className="font-mono text-[12px] text-[var(--muted)]">{s.id}</span>
          </button>
        ))}
        {!skills.length ? <div className="px-2 py-4 text-[13px] text-[var(--muted)]">暂无技能，点击上方「新建」添加技能定义。</div> : null}
        {skills.length > 0 && !filtered.length ? <div className="px-2 py-4 text-[13px] text-[var(--muted)]">无匹配技能</div> : null}
      </ListPane>
      <Workspace>
        <Banner error={error} notice={notice} />
        {mode === 'create' || mode === 'edit' ? (
          <div className="flex w-full max-w-[820px] flex-col gap-4 self-start" data-testid="skill-form">
            <DetailHeader title={mode === 'create' ? '新建技能' : `编辑技能 · ${selected?.id ?? ''}`} actions={<button type="button" className={btnGhost} onClick={() => setMode('detail')}>取消</button>} />
            <Section title="技能定义">
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                <F label="id" hint="创建后不可修改"><TextInput testId="skill-form-id" mono value={form.id} readOnly={mode === 'edit'} onChange={(v) => setForm({ ...form, id: v })} /></F>
                <F label="名称"><TextInput value={form.name} onChange={(v) => setForm({ ...form, name: v })} /></F>
                <F label="模式"><Select value={form.mode} onChange={(v) => setForm({ ...form, mode: v })} options={[{ value: 'llm', label: 'LLM 模式（prompt）' }, { value: 'script', label: 'Script 模式（沙箱执行）' }]} /></F>
                <F label="描述"><TextInput value={form.description} onChange={(v) => setForm({ ...form, description: v })} /></F>
                {form.mode === 'llm' ? (
                  <F label="prompt" hint="支持 {{input}} 等变量" full><TextInput rows={6} mono value={form.prompt} onChange={(v) => setForm({ ...form, prompt: v })} /></F>
                ) : (
                  <F label="script" hint="脚本沙箱执行（阶段 6 落地）" full><TextInput rows={6} mono value={form.script} onChange={(v) => setForm({ ...form, script: v })} /></F>
                )}
              </div>
            </Section>
            <div className="flex items-center justify-end gap-2">
              <button type="button" className={btnGhost} onClick={() => setMode('detail')}>取消</button>
              <button type="button" data-testid="skill-save" className={btnPrimary} disabled={mode === 'create' && !form.id.trim()} onClick={() => void save()}>保存</button>
            </div>
          </div>
        ) : selected ? (
          <div className="flex w-full max-w-[820px] flex-col gap-4 self-start" data-testid="skill-detail">
            <DetailHeader title={selected.name || selected.id} subtitle={selected.id} badges={<><Badge tone="primary">{selected.mode}</Badge><Badge tone={selected.enabled ? 'success' : 'neutral'}>{selected.enabled ? '启用' : '停用'}</Badge></>} actions={
              <>
                <button type="button" data-testid="skill-edit" className={btnGhost} onClick={() => { setMode('edit'); setForm(skillToForm(selected)); setError('') }}>编辑</button>
                {confirmDelete ? (<><button type="button" className={btnDanger} onClick={() => void deleteSkill(selected.id).then(() => { setConfirmDelete(false); setSelectedId(''); void reload() })}>确认删除</button><button type="button" className={btnGhost} onClick={() => setConfirmDelete(false)}>取消</button></>) : <button type="button" className={btnGhost} onClick={() => setConfirmDelete(true)}>删除</button>}
              </>
            } />
            {selected.description ? <div className="text-[13px] text-[var(--ink-2)]">{selected.description}</div> : null}
            <Section title={selected.mode === 'llm' ? 'prompt' : 'script'}>
              <pre className="max-h-72 overflow-auto whitespace-pre-wrap rounded-md bg-[var(--bg)] p-3 font-mono text-[12px] text-[var(--ink-2)]">{selected.prompt || selected.script || '（空）'}</pre>
            </Section>
            <div className="rounded-lg border border-dashed border-[var(--line-strong)] p-3 text-[13px] text-[var(--muted)]">说明：当前阶段技能注册表用于维护定义；script 模式执行沙箱与技能调度在后续阶段落地。</div>
          </div>
        ) : (
          <EmptyWorkspace title="技能" desc="技能是可复用的 LLM 指令或脚本能力，可在平台统一维护并在 Agent / Deep Agent 中引用。">
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              <PresetCard title="摘要技能" desc="LLM 模式：将输入内容总结为要点。" tag="预置模板" onClick={() => openCreate({ id: 'summarize', name: '摘要技能', mode: 'llm', prompt: '请总结以下内容：\n{{input}}' })} />
              <PresetCard title="分类技能" desc="LLM 模式：按给定类别对输入分类。" tag="预置模板" onClick={() => openCreate({ id: 'classify', name: '分类技能', mode: 'llm', prompt: '请判断以下输入属于哪一类，并输出 JSON：\n{{input}}' })} />
            </div>
          </EmptyWorkspace>
        )}
      </Workspace>
    </div>
  )
}

/* ----------------------------------------------------------------- Memory */

function MemoryWorkspace() {
  const [namespace, setNamespace] = useState('user:u1')
  const [query, setQuery] = useState('')
  const [items, setItems] = useState<MemoryItem[]>([])
  const [selectedKey, setSelectedKey] = useState('')
  const [loaded, setLoaded] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const search = async (ns = namespace, q = query) => {
    if (!ns.trim()) return
    setError(''); setNotice(''); setLoaded(false)
    try {
      const res = await searchMemory(ns.trim(), q.trim())
      const list = res.items ?? []
      setItems(list); setLoaded(true); setSelectedKey((prev) => (list.some((i) => i.key === prev) ? prev : list[0]?.key ?? ''))
    } catch (e) { setError(errText(e)) }
  }
  useEffect(() => { void search('user:u1', '') }, [])
  const selected = items.find((i) => i.key === selectedKey)

  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-y-auto lg:flex-row lg:overflow-hidden">
      <section className="flex max-h-[42vh] w-full flex-none flex-col border-b border-[var(--line)] bg-[var(--surface)] lg:max-h-none lg:w-[340px] lg:border-b-0 lg:border-r">
        <div className="flex flex-none flex-col gap-2 border-b border-[var(--line)] p-3">
          <div className="flex items-center justify-between"><span className="text-[14px] font-semibold text-[var(--ink)]">Memory 浏览器</span><span className="rounded-full bg-[var(--bg)] px-1.5 text-[11px] text-[var(--muted)]">{items.length}</span></div>
          <F label="Namespace" hint="冒号分隔，如 user:u1">
            <TextInput testId="memory-namespace" mono value={namespace} onChange={setNamespace} />
          </F>
          <F label="Query" hint="可选，语义/关键词检索">
            <TextInput testId="memory-query" value={query} onChange={setQuery} />
          </F>
          <button type="button" data-testid="memory-search" className={btnPrimary} disabled={!namespace.trim()} onClick={() => void search()}>查询 Memory</button>
          <div className="flex flex-wrap gap-1">
            {['user:u1', 'agent:demo', 'e2e:mem'].map((ns) => (
              <button key={ns} type="button" className="rounded-full border border-[var(--line)] px-2 py-0.5 font-mono text-[11px] text-[var(--ink-2)] hover:bg-[var(--bg)]" onClick={() => { setNamespace(ns); setQuery(''); void search(ns, '') }}>{ns}</button>
            ))}
          </div>
        </div>
        <div className="flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto p-2" data-testid="memory-list">
          {items.map((m) => (
            <button key={`${m.namespace.join(':')}:${m.key}`} type="button" className={`flex cursor-pointer flex-col gap-0.5 rounded-lg border px-2.5 py-2 text-left text-[13px] ${selectedKey === m.key ? 'border-[var(--primary-line)] bg-[var(--primary-weak)]' : 'border-transparent hover:border-[var(--line)] hover:bg-[var(--bg)]'}`} onClick={() => setSelectedKey(m.key)}>
              <span className="truncate font-mono text-[12px] font-medium text-[var(--ink)]">{m.key}</span>
              <span className="truncate text-[12px] text-[var(--muted)]">{JSON.stringify(m.value)}</span>
            </button>
          ))}
          {loaded && !items.length ? <div className="px-2 py-4 text-[13px] leading-relaxed text-[var(--muted)]">该 namespace 下暂无 memory item。可在 Agent 中调用 store_memory 工具写入。</div> : null}
        </div>
      </section>
      <Workspace>
        <Banner error={error} notice={notice} />
        {selected ? (
          <div className="mx-auto flex max-w-[820px] flex-col gap-4" data-testid="memory-detail">
            <DetailHeader
              title={selected.key}
              subtitle={`${selected.namespace.join(':')} / ${selected.key}`}
              badges={selected.score != null ? <Badge tone="primary">score {selected.score}</Badge> : undefined}
              actions={
                <button type="button" className={btnDanger} onClick={() => void deleteMemory(namespace.trim(), selected.key).then(() => { setNotice('Memory item 已删除'); void search() }).catch((e) => setError(errText(e)))}>删除</button>
              }
            />
            <Section title="Value">
              <pre className="max-h-[420px] overflow-auto whitespace-pre-wrap rounded-md bg-[var(--bg)] p-3 font-mono text-[12px] text-[var(--ink-2)]">{JSON.stringify(selected.value, null, 2)}</pre>
            </Section>
            <div className="rounded-lg border border-dashed border-[var(--line-strong)] p-3 text-[13px] text-[var(--muted)]">
              写入方式：Agent 或 tool 节点调用 builtin <code className="mono">store_memory</code> 写入 LangGraph Store；当前不会自动写入长期记忆。
            </div>
          </div>
        ) : (
          <EmptyWorkspace title="长期记忆（LangGraph Store）" desc="Memory 数据来自 Agent 运行时通过 store_memory 工具写入的 LangGraph Store（lg_store schema）。输入 namespace 查询已有记忆；没有数据时可先选择示例 namespace 查看，或到 Playground 调用带 store_memory 工具的 Agent。">
            <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
              {['user:u1', 'agent:demo', 'e2e:mem'].map((ns) => (
                <PresetCard key={ns} title={ns} desc="示例 namespace，点击立即查询该命名空间下的记忆条目。" tag="示例" onClick={() => { setNamespace(ns); setQuery(''); void search(ns, '') }} />
              ))}
            </div>
            {loaded && !items.length ? <div className="rounded-lg border border-dashed border-[var(--line-strong)] p-4 text-[13px] text-[var(--muted)]">namespace「{namespace}」暂无条目。</div> : null}
          </EmptyWorkspace>
        )}
      </Workspace>
    </div>
  )
}
