import { useEffect, useMemo, useState } from 'react'

import type { AgentSpecDoc, ToolDef } from '../../../shared/api/types'
import { JsonTextarea } from '../../../shared/ui/JsonTextarea'
import { F, Select, Switch, TextInput, inputCls } from '../../../shared/ui/fields'
import {
  listBuiltinTools,
  listMcpServers,
  listPlatformTools,
  listSkills,
  resolveAgentTools,
  type BuiltinTool,
  type McpServerSummary,
  type PlatformTool,
  type SkillSummary,
  type ToolRefInfo,
} from '../../platform'
import type { ModuleProps } from './types'

const HTTP_METHODS = ['GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD']
const DEFAULT_SCHEMA = '{\n  "type": "object",\n  "properties": {}\n}'

function uniqueToolId(base: string, tools: ToolDef[]): string {
  const clean = base.replace(/[^A-Za-z0-9_.:-]+/g, '_') || 'tool'
  if (!tools.some((t) => t.id === clean)) return clean
  let i = 2
  while (tools.some((t) => t.id === `${clean}_${i}`)) i += 1
  return `${clean}_${i}`
}

function parseObject(text: string): Record<string, unknown> {
  const trimmed = text.trim()
  if (!trimmed) return {}
  const parsed = JSON.parse(trimmed) as unknown
  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) throw new Error('必须是 JSON 对象')
  return parsed as Record<string, unknown>
}

function AddToolModal({ platformTools, builtinTools, existingIds, initialTab, onClose, onAddPlatform, onAddBuiltin, onCreatedHttp }: {
  platformTools: PlatformTool[]
  builtinTools: BuiltinTool[]
  existingIds: string[]
  initialTab: 'platform' | 'builtin' | 'http'
  onClose: () => void
  onAddPlatform: (tool: PlatformTool) => void
  onAddBuiltin: (tool: BuiltinTool) => void
  onCreatedHttp: (tool: ToolDef) => void
}) {
  const [tab, setTab] = useState<'platform' | 'builtin' | 'http'>(initialTab)
  const [platformId, setPlatformId] = useState(platformTools[0]?.id ?? '')
  const [builtinId, setBuiltinId] = useState(builtinTools[0]?.id ?? '')
  const [id, setId] = useState('')
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [method, setMethod] = useState('GET')
  const [url, setUrl] = useState('https://api.example.com/items/{id}')
  const [secretRef, setSecretRef] = useState('')
  const [schema, setSchema] = useState(DEFAULT_SCHEMA)
  const [timeoutSeconds, setTimeoutSeconds] = useState('10')
  const [consequential, setConsequential] = useState(false)
  const [approvalRequired, setApprovalRequired] = useState(false)
  const [error, setError] = useState('')

  const idTrim = id.trim()
  const canCreate = Boolean(idTrim && url.trim() && !existingIds.includes(idTrim))

  const submitHttp = () => {
    if (!canCreate) return
    let inputSchema: Record<string, unknown>
    try {
      inputSchema = parseObject(schema)
    } catch (e) {
      setError(e instanceof SyntaxError ? 'input_schema JSON 格式无效' : (e instanceof Error ? e.message : String(e)))
      return
    }
    const config: Record<string, unknown> = { method, url: url.trim() }
    if (secretRef.trim()) config.secret_ref = secretRef.trim()
    onCreatedHttp({
      id: idTrim,
      name: name.trim() || idTrim,
      description: description.trim(),
      type: 'http',
      config,
      input_schema: inputSchema,
      timeout_seconds: Number(timeoutSeconds) || 10,
      retry: { max_retries: 1, backoff_ms: 200 },
      consequential,
      approval_required: approvalRequired,
      enabled: true,
    })
  }

  const selectedPlatform = platformTools.find((p) => p.id === platformId)
  const selectedBuiltin = builtinTools.find((b) => b.id === builtinId)
  const tabCls = 'flex h-[30px] flex-1 cursor-pointer items-center justify-center rounded-md text-[13px] transition-colors'
  const tabs: Array<{ key: 'platform' | 'builtin' | 'http'; label: string }> = [
    { key: 'platform', label: '引用平台工具' },
    { key: 'builtin', label: '系统预置' },
    { key: 'http', label: '新建 HTTP' },
  ]

  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-[rgba(15,23,42,.45)] p-4" data-testid="add-tool-modal" onClick={onClose}>
      <div role="dialog" aria-modal="true" aria-label="添加工具" className="max-h-[90vh] w-[600px] overflow-auto rounded-xl border border-[var(--line)] bg-[var(--surface)] p-5 shadow-xl" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-start justify-between gap-3">
          <div>
            <h3 className="text-[16px] font-semibold text-[var(--ink)]">添加工具</h3>
            <p className="mt-1 text-[13px] leading-relaxed text-[var(--muted)]">统一入口：引用平台工具、添加系统预置执行器，或新建自定义 HTTP 工具。</p>
          </div>
          <button type="button" aria-label="关闭" data-testid="add-tool-close" className="flex h-[28px] w-[28px] cursor-pointer items-center justify-center rounded-md text-[var(--muted)] hover:bg-[var(--bg)]" onClick={onClose}>✕</button>
        </div>

        <div className="mt-4 flex gap-1 rounded-lg bg-[var(--bg)] p-1" role="tablist" aria-label="工具来源">
          {tabs.map((t) => (
            <button
              key={t.key}
              type="button"
              role="tab"
              aria-selected={tab === t.key}
              data-testid={`add-tool-tab-${t.key}`}
              className={`${tabCls} ${tab === t.key ? 'bg-[var(--surface)] font-medium text-[var(--primary)] shadow-sm' : 'text-[var(--ink-2)] hover:text-[var(--ink)]'}`}
              onClick={() => { setTab(t.key); setError('') }}
            >
              {t.label}
            </button>
          ))}
        </div>

        <div className="mt-4 min-h-[200px]">
          {tab === 'platform' ? (
            <div className="flex flex-col gap-3" data-testid="add-tool-platform-panel">
              {platformTools.length ? (
                <>
                  <F label="选择平台工具" hint="发布 Agent 时固化当前引用版本快照">
                    <Select
                      testId="platform-tool-select"
                      value={platformId}
                      onChange={setPlatformId}
                      options={platformTools.map((p) => ({ value: p.id, label: `${p.name || p.id} v${p.version}` }))}
                    />
                  </F>
                  {selectedPlatform ? (
                    <div className="rounded-lg border border-[var(--line)] bg-[var(--bg)] p-3 text-[13px] text-[var(--ink-2)]">
                      <div className="font-mono text-[12px] text-[var(--ink)]">{selectedPlatform.id} · v{selectedPlatform.version}</div>
                      <div className="mt-1 text-[12px] text-[var(--muted)]">{selectedPlatform.description || '无描述'}</div>
                    </div>
                  ) : null}
                </>
              ) : <div className="text-[13px] text-[var(--muted)]">暂无平台工具，可在资源中心「工具」中创建。</div>}
            </div>
          ) : null}

          {tab === 'builtin' ? (
            <div className="flex flex-col gap-3" data-testid="add-tool-builtin-panel">
              {builtinTools.length ? (
                <>
                  <F label="选择系统预置工具" hint="内置执行器由 runtime 提供固定实现">
                    <Select
                      testId="builtin-tool-select"
                      value={builtinId}
                      onChange={setBuiltinId}
                      options={builtinTools.map((b) => ({ value: b.id, label: `${b.name || b.id}（${b.id}）` }))}
                    />
                  </F>
                  {selectedBuiltin ? (
                    <div className="rounded-lg border border-[var(--line)] bg-[var(--bg)] p-3 text-[13px] text-[var(--ink-2)]">
                      <div className="font-mono text-[12px] text-[var(--ink)]">{selectedBuiltin.id}</div>
                      <div className="mt-1 text-[12px] text-[var(--muted)]">{selectedBuiltin.description || '无描述'}</div>
                    </div>
                  ) : null}
                </>
              ) : <div className="text-[13px] text-[var(--muted)]">暂无系统预置工具。</div>}
            </div>
          ) : null}

          {tab === 'http' ? (
            <form data-testid="tool-create-form" className="flex flex-col gap-3" onSubmit={(e) => { e.preventDefault(); submitHttp() }}>
              <div className="grid grid-cols-2 gap-3">
                <F label="工具 id" hint="唯一标识，创建后不可改">
                  <TextInput testId="tool-create-id" mono value={id} placeholder="crm_query" onChange={setId} />
                </F>
                <F label="名称">
                  <TextInput testId="tool-create-name" value={name} placeholder="CRM 客户查询" onChange={setName} />
                </F>
              </div>
              {idTrim && existingIds.includes(idTrim) ? <div className="text-[12px] text-rose-600">工具 id 已存在</div> : null}
              <F label="描述" hint="模型据此判断何时调用">
                <TextInput testId="tool-create-desc" value={description} onChange={setDescription} />
              </F>
              <div className="grid grid-cols-[120px_minmax(0,1fr)] gap-3">
                <F label="请求方法">
                  <Select testId="tool-create-method" value={method} onChange={setMethod} options={HTTP_METHODS.map((m) => ({ value: m, label: m }))} />
                </F>
                <F label="请求地址" hint="支持 {param} 路径占位符">
                  <TextInput testId="tool-create-url" mono value={url} onChange={setUrl} />
                </F>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <F label="认证引用 secret_ref" hint="可选，如 env:MY_SERVICE_TOKEN">
                  <TextInput testId="tool-create-secret" mono value={secretRef} placeholder="env:MY_SERVICE_TOKEN" onChange={setSecretRef} />
                </F>
                <F label="超时时间（秒）">
                  <TextInput testId="tool-create-timeout" type="number" value={timeoutSeconds} onChange={setTimeoutSeconds} />
                </F>
              </div>
              <div className="flex flex-wrap gap-4">
                <Switch checked={consequential} onChange={setConsequential} label="敏感操作（consequential）" />
                <Switch checked={approvalRequired} onChange={setApprovalRequired} label="调用前需要人工审批" />
              </div>
              <F label="input_schema" hint="JSON Schema">
                <JsonTextarea value={(() => { try { return parseObject(schema) } catch { return {} } })()} onChange={(v) => setSchema(JSON.stringify(v, null, 2))} rows={4} />
              </F>
            </form>
          ) : null}
        </div>

        {error ? <div role="alert" className="mt-3 rounded-md bg-rose-50 px-3 py-2 text-[12px] text-rose-700">{error}</div> : null}

        <div className="mt-4 flex items-center justify-end gap-2 border-t border-[var(--line)] pt-4">
          <button type="button" data-testid="add-tool-cancel" className="h-[32px] cursor-pointer rounded-md border border-[var(--line-strong)] px-3 text-[13px] text-[var(--ink-2)]" onClick={onClose}>取消</button>
          {tab === 'platform' ? (
            <button type="button" data-testid="add-platform-tool" disabled={!selectedPlatform} className="h-[32px] cursor-pointer rounded-md bg-[var(--primary)] px-4 text-[13px] font-medium text-white disabled:cursor-not-allowed disabled:opacity-50" onClick={() => { if (selectedPlatform) onAddPlatform(selectedPlatform) }}>引用并选中</button>
          ) : null}
          {tab === 'builtin' ? (
            <button type="button" data-testid="add-builtin-tool" disabled={!selectedBuiltin} className="h-[32px] cursor-pointer rounded-md bg-[var(--primary)] px-4 text-[13px] font-medium text-white disabled:cursor-not-allowed disabled:opacity-50" onClick={() => { if (selectedBuiltin) onAddBuiltin(selectedBuiltin) }}>添加并选中</button>
          ) : null}
          {tab === 'http' ? (
            <button type="button" data-testid="tool-create-submit" disabled={!canCreate} className="h-[32px] cursor-pointer rounded-md bg-[var(--primary)] px-4 text-[13px] font-medium text-white disabled:cursor-not-allowed disabled:opacity-50" onClick={submitHttp}>创建并选中</button>
          ) : null}
        </div>
      </div>
    </div>
  )
}

export default function ToolsModule({ spec, update, agentId }: ModuleProps) {
  const tools = spec.tools ?? []
  const [selectedId, setSelectedId] = useState(tools[0]?.id ?? '')
  const [search, setSearch] = useState('')
  const [platformTools, setPlatformTools] = useState<PlatformTool[]>([])
  const [builtinTools, setBuiltinTools] = useState<BuiltinTool[]>([])
  const [mcpServers, setMcpServers] = useState<McpServerSummary[]>([])
  const [skills, setSkills] = useState<SkillSummary[]>([])
  const [refInfo, setRefInfo] = useState<Record<string, ToolRefInfo>>({})
  const [resolvedSpec, setResolvedSpec] = useState<AgentSpecDoc | null>(null)
  const [refFindings, setRefFindings] = useState<string[]>([])
  const [addOpen, setAddOpen] = useState(false)

  useEffect(() => {
    if (tools.length && !tools.some((t) => t.id === selectedId)) setSelectedId(tools[0].id)
    if (!tools.length && selectedId) setSelectedId('')
  }, [tools, selectedId])

  useEffect(() => {
    let alive = true
    void listPlatformTools()
      .then((res) => {
        if (!alive) return
        const list = (res.tools ?? []).filter((t) => t.enabled !== false)
        setPlatformTools(list)
      })
      .catch(() => { /* 忽略：未配置平台工具时仍可编辑内联工具 */ })
    void listBuiltinTools()
      .then((res) => {
        if (!alive) return
        setBuiltinTools(res.tools ?? [])
      })
      .catch(() => { /* ignore */ })
    void listMcpServers().then((res) => { if (alive) setMcpServers(res.mcp_servers ?? []) }).catch(() => { /* ignore */ })
    void listSkills().then((res) => { if (alive) setSkills(res.skills ?? []) }).catch(() => { /* ignore */ })
    return () => { alive = false }
  }, [])

  const hasRefs = useMemo(() => tools.some((t) => Boolean(t.ref)), [tools])
  useEffect(() => {
    if (!agentId || !hasRefs) {
      setRefInfo({})
      setResolvedSpec(null)
      setRefFindings([])
      return
    }
    let alive = true
    void resolveAgentTools(agentId)
      .then((res) => {
        if (!alive) return
        setRefInfo(Object.fromEntries((res.tool_refs ?? []).map((r) => [r.id, r])))
        setResolvedSpec(res.spec)
        setRefFindings((res.findings ?? []).map((f) => `${f.code}: ${f.message}`))
      })
      .catch(() => { if (alive) { setRefInfo({}); setResolvedSpec(null) } })
    return () => { alive = false }
  }, [agentId, hasRefs, tools])

  const current = tools.find((t) => t.id === selectedId)
  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase()
    if (!q) return tools
    return tools.filter((t) => t.id.toLowerCase().includes(q) || (t.name ?? '').toLowerCase().includes(q))
  }, [tools, search])

  const updateTool = (patch: Record<string, unknown>) => {
    if (!current) return
    update((d) => {
      const target = (d.tools ?? []).find((t) => t.id === current.id)
      if (target) Object.assign(target, patch)
    })
  }
  const updateToolConfig = (patch: Record<string, unknown>) => {
    if (!current) return
    const cfg = { ...((current.config ?? {}) as Record<string, unknown>) }
    const next = { ...cfg, ...patch }
    for (const [k, v] of Object.entries(patch)) if (v === undefined) delete next[k]
    updateTool({ config: next })
  }

  const addPlatformRef = (p: PlatformTool) => {
    const id = uniqueToolId(p.id, tools)
    update((d) => {
      d.tools = [...(d.tools ?? []), { id, name: p.name, ref: p.id, ref_version: p.version }]
    })
    setSelectedId(id)
    setAddOpen(false)
  }

  const addBuiltin = (b: BuiltinTool) => {
    const id = uniqueToolId(b.id, tools)
    update((d) => {
      d.tools = [...(d.tools ?? []), { ...structuredClone(b), id }]
    })
    setSelectedId(id)
    setAddOpen(false)
  }

  const upgradeRef = () => {
    if (!current?.ref) return
    const info = refInfo[current.id]
    const target = info?.latest_version
    if (!target) return
    update((d) => {
      const targetTool = (d.tools ?? []).find((t) => t.id === current.id)
      if (targetTool) targetTool.ref_version = target
    })
  }

  const detachRef = () => {
    if (!current?.ref) return
    const resolvedTool = resolvedSpec?.tools?.find((t) => t.id === current.id)
    if (!resolvedTool) return
    update((d) => {
      const idx = (d.tools ?? []).findIndex((t) => t.id === current.id)
      if (idx >= 0) {
        const copyTool: Record<string, unknown> = { ...structuredClone(resolvedTool) }
        delete copyTool.ref
        delete copyTool.ref_version
        delete copyTool.overrides
        d.tools = (d.tools ?? []).map((t, i) => (i === idx ? (copyTool as ToolDef) : t))
      }
    })
  }

  const currentConfig = (current?.config ?? {}) as Record<string, unknown>
  const currentType = String(current?.type ?? 'http')
  const currentBuiltin = String(currentConfig.builtin ?? '')

  return (
    <div className="flex min-h-0 flex-1 overflow-hidden">
      <div className="flex w-[320px] flex-none flex-col border-r border-[var(--line)] bg-[var(--surface)]">
        <div className="flex flex-none flex-col gap-2 border-b border-[var(--line)] p-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <span className="text-[14px] font-semibold text-[var(--ink)]">工具</span>
              <span className="rounded-full bg-[var(--bg)] px-1.5 text-[11px] text-[var(--muted)]">{tools.length}</span>
            </div>
            <button
              type="button"
              data-testid="add-tool"
              className="h-[26px] flex-none cursor-pointer rounded-md bg-[var(--primary)] px-2.5 text-[12px] font-medium text-white hover:brightness-95"
              onClick={() => setAddOpen(true)}
            >
              ＋ 添加工具
            </button>
          </div>
          <input className={`${inputCls} h-[28px] text-[12px]`} placeholder="搜索工具 id / 名称" value={search} onChange={(e) => setSearch(e.target.value)} />
        </div>
        <div className="flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto p-2">
          {filtered.map((t) => {
            const active = t.id === current?.id
            const info = refInfo[t.id]
            return (
              <button
                key={t.id}
                data-testid={`tool-item-${t.id}`}
                className={`flex flex-col gap-0.5 rounded-lg border px-2.5 py-2 text-left text-[12px] transition-colors ${
                  active ? 'border-[var(--primary-line)] bg-[var(--primary-weak)]' : 'border-transparent hover:border-[var(--line)] hover:bg-[var(--bg)]'
                }`}
                onClick={() => setSelectedId(t.id)}
              >
                <div className="flex items-center gap-1.5">
                  <span className={`min-w-0 flex-1 truncate font-mono text-[11px] font-medium ${active ? 'text-[var(--primary)]' : 'text-[var(--ink)]'}`}>{t.id}</span>
                  {t.ref ? (
                    <span className="flex-none rounded bg-[var(--primary-weak)] px-1 text-[10px] text-[var(--primary)]">
                      平台 v{t.ref_version ?? info?.latest_version ?? '?'}
                      {info?.update_available ? ' ↑' : ''}
                    </span>
                  ) : (
                    <span className="flex-none rounded bg-[var(--bg)] px-1 text-[10px] text-[var(--muted)]">{t.type || 'http'}</span>
                  )}
                </div>
                <div className="truncate text-[11px] text-[var(--muted)]">
                  {t.ref ? `引用 ${String(t.ref)}${t.overrides ? ' · 含覆盖' : ''}` : (t.description || t.name || '无描述')}
                </div>
              </button>
            )
          })}
          {!filtered.length ? <div className="px-2 py-3 text-[13px] text-[var(--muted)]">暂无工具，可引用平台工具、添加系统预置或新建 HTTP 工具。</div> : null}
          {refFindings.length ? (
            <div className="mt-1 rounded-md border border-rose-200 bg-rose-50 p-2 text-[12px] text-rose-700" data-testid="tool-ref-findings">
              {refFindings.map((f, i) => <div key={i}>{f}</div>)}
            </div>
          ) : null}
        </div>
      </div>

      <div className="min-w-0 flex-1 overflow-y-auto bg-[var(--bg)] p-4">
        {current ? (
          current.ref ? (
            <div className="flex w-full max-w-[820px] flex-col gap-3 self-start rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4" data-testid="tool-ref-inspector">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="font-mono text-[14px] font-semibold text-[var(--ink)]">{current.id}</div>
                  <div className="mt-0.5 text-[12px] text-[var(--muted)]">平台工具引用（发布时固化为当前 Agent 版本快照；平台更新不会自动影响本 Agent）</div>
                </div>
                <div className="flex flex-none items-center gap-2">
                  {refInfo[current.id]?.update_available ? (
                    <button data-testid="upgrade-tool-ref" className="rounded-md bg-[var(--primary)] px-2 py-1 text-[12px] font-medium text-white" onClick={upgradeRef}>
                      升级到 v{refInfo[current.id]?.latest_version}
                    </button>
                  ) : null}
                  <button data-testid="detach-tool-ref" className="text-[12px] text-[var(--primary)] hover:underline" disabled={!resolvedSpec} onClick={detachRef}>转为自定义副本</button>
                  <button className="text-[12px] text-rose-600 hover:underline" onClick={() => update((d) => { d.tools = (d.tools ?? []).filter((t) => t.id !== current.id) })}>删除</button>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3 rounded-lg border border-[var(--line)] bg-[var(--bg)] p-3 text-[13px]">
                <div><div className="text-[12px] text-[var(--muted)]">平台工具</div><div className="font-mono">{String(current.ref)}</div></div>
                <div><div className="text-[12px] text-[var(--muted)]">固定版本</div><div className="font-mono">v{current.ref_version ?? refInfo[current.id]?.resolved_version ?? 'latest'}</div></div>
                <div><div className="text-[12px] text-[var(--muted)]">解析版本</div><div className="font-mono">v{refInfo[current.id]?.resolved_version ?? '—'}</div></div>
                <div><div className="text-[12px] text-[var(--muted)]">最新版本</div><div className="font-mono">v{refInfo[current.id]?.latest_version ?? '—'}</div></div>
              </div>
              {refInfo[current.id]?.update_available ? (
                <div className="rounded-md border border-amber-200 bg-[var(--warning-weak)] px-3 py-2 text-[13px] text-[var(--warning)]">
                  平台工具已发布新版本 v{refInfo[current.id]?.latest_version}（当前固定 v{current.ref_version ?? refInfo[current.id]?.resolved_version}），点击「升级到 v...」并保存/发布后生效。
                </div>
              ) : null}
              <F label="覆盖配置（overrides）" hint="仅允许覆盖 name/description/config/input_schema/timeout_seconds/retry/consequential/approval_required">
                <JsonTextarea
                  value={current.overrides ?? {}}
                  onChange={(v) => updateTool({ overrides: v && typeof v === 'object' && Object.keys(v as object).length ? v : undefined })}
                  rows={4}
                />
              </F>
            </div>
          ) : (
            <div className="flex w-full max-w-[820px] flex-col gap-3 self-start rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4" data-testid="tool-custom-inspector">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-[14px] font-semibold text-[var(--ink)]">{current.id}</span>
                    <span className="rounded border border-[var(--line)] bg-[var(--bg)] px-1.5 py-0.5 text-[11px] text-[var(--ink-2)]">
                      {currentType === 'http' ? 'HTTP 工具' : currentType === 'builtin' ? `系统预置 · ${currentBuiltin || 'builtin'}` : `${currentType} 工具`}
                    </span>
                  </div>
                  <div className="mt-0.5 text-[12px] text-[var(--muted)]">
                    {currentType === 'http' ? '固定地址 HTTP 调用工具（随当前 Agent 版本发布）' : '系统内置执行器（执行类型由工具自身决定，无需选择模式）'}
                  </div>
                </div>
                <button className="text-[13px] text-rose-600 hover:underline" onClick={() => update((d) => { d.tools = (d.tools ?? []).filter((t) => t.id !== current.id) })}>删除工具</button>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <F label="名称">
                  <TextInput value={current.name ?? ''} onChange={(v) => updateTool({ name: v })} />
                </F>
                <F label="描述" hint="模型据此判断何时调用">
                  <TextInput value={current.description ?? ''} onChange={(v) => updateTool({ description: v })} />
                </F>
              </div>

              {currentType === 'http' ? (
                <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                  <F label="请求方法">
                    <Select
                      testId="tool-http-method"
                      value={String(currentConfig.method ?? 'GET')}
                      onChange={(v) => updateToolConfig({ method: v })}
                      options={HTTP_METHODS.map((m) => ({ value: m, label: m }))}
                    />
                  </F>
                  <F label="请求地址" hint="支持 {param} 路径占位符">
                    <TextInput
                      testId="tool-http-url"
                      mono
                      value={String(currentConfig.url ?? '')}
                      placeholder="https://api.example.com/items/{id}"
                      onChange={(v) => updateToolConfig({ url: v })}
                    />
                  </F>
                </div>
              ) : null}

              {currentType === 'builtin' && currentBuiltin === 'mcp_call' ? (
                <div className="flex flex-col gap-3 rounded-lg border border-[var(--line)] bg-[var(--bg)] p-3" data-testid="mcp-call-config">
                  <div className="text-[13px] font-semibold text-[var(--ink)]">MCP 调用配置</div>
                  {mcpServers.length ? (
                    <F label="从 MCP 服务器注册表选择" hint="选择后自动填入服务地址与认证引用">
                      <Select
                        testId="mcp-call-server"
                        value={mcpServers.find((s) => s.url === String(currentConfig.url ?? ''))?.id ?? ''}
                        onChange={(v) => {
                          const s = mcpServers.find((x) => x.id === v)
                          if (s) updateToolConfig({ url: s.url, auth_ref: s.auth_ref || undefined })
                        }}
                        options={[{ value: '', label: '（手动填写地址）' }, ...mcpServers.map((s) => ({ value: s.id, label: `${s.name || s.id}（${s.transport}）` }))]}
                      />
                    </F>
                  ) : null}
                  <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                    <F label="MCP 服务地址" hint="Streamable HTTP 端点">
                      <TextInput testId="mcp-call-url" mono value={String(currentConfig.url ?? '')} placeholder="https://mcp.example.com/mcp" onChange={(v) => updateToolConfig({ url: v })} />
                    </F>
                    <F label="MCP 工具名" hint="调用远端 MCP Server 暴露的工具名">
                      <TextInput testId="mcp-call-tool" mono value={String(currentConfig.tool_name ?? '')} placeholder="search" onChange={(v) => updateToolConfig({ tool_name: v })} />
                    </F>
                  </div>
                  <F label="认证引用 auth_ref" hint="env:VAR 或 secret://... 引用">
                    <TextInput testId="mcp-call-auth" mono value={String(currentConfig.auth_ref ?? '')} placeholder="env:MY_MCP_TOKEN" onChange={(v) => updateToolConfig({ auth_ref: v })} />
                  </F>
                </div>
              ) : null}

              {currentType === 'builtin' && currentBuiltin === 'skill_call' ? (
                <div className="flex flex-col gap-3 rounded-lg border border-[var(--line)] bg-[var(--bg)] p-3" data-testid="skill-call-config">
                  <div className="text-[13px] font-semibold text-[var(--ink)]">技能调用配置</div>
                  <F label="选择技能" hint="从技能注册表选择（当前支持 llm 模式）">
                    <Select
                      testId="skill-call-skill"
                      value={String(currentConfig.skill_id ?? '')}
                      onChange={(v) => updateToolConfig({ skill_id: v })}
                      options={[{ value: '', label: skills.length ? '（请选择技能）' : '（技能注册表为空，请先在资源中心添加）' }, ...skills.map((s) => ({ value: s.id, label: `${s.name || s.id}（${s.mode}）` }))]}
                    />
                  </F>
                </div>
              ) : null}

              {currentType === 'builtin' && currentBuiltin === 'retriever_search' ? (
                <div className="flex flex-col gap-3 rounded-lg border border-[var(--line)] bg-[var(--bg)] p-3" data-testid="retriever-call-config">
                  <div className="text-[13px] font-semibold text-[var(--ink)]">知识库检索配置</div>
                  <F label="选择检索器" hint="来自 Agent「检索器」模块；仅有一个检索器时也支持自动匹配">
                    <Select
                      testId="retriever-search-retriever"
                      value={String(currentConfig.retriever ?? ((spec.retrievers ?? []).length === 1 ? String(spec.retrievers?.[0]?.id ?? '') : ''))}
                      onChange={(v) => updateToolConfig({ retriever: v || undefined })}
                      options={[{ value: '', label: (spec.retrievers ?? []).length ? '（请选择检索器）' : '（当前未配置检索器，请先到「检索器」模块添加）' }, ...(spec.retrievers ?? []).map((r) => ({ value: String(r.id), label: `${String(r.name || r.id)}（${String(r.id)}）` }))]}
                    />
                  </F>
                </div>
              ) : null}

              <div className="grid grid-cols-2 items-end gap-3">
                <F label="timeout_seconds">
                  <TextInput type="number" value={String(current.timeout_seconds ?? '')} onChange={(v) => updateTool({ timeout_seconds: v === '' ? null : Number(v) })} />
                </F>
                <div className="flex flex-col gap-1.5">
                  <Switch checked={Boolean(current.consequential)} onChange={(v) => updateTool({ consequential: v })} label="敏感操作（consequential）" />
                  <Switch checked={Boolean(current.approval_required)} onChange={(v) => updateTool({ approval_required: v })} label="需要审批（人工 interrupt）" />
                </div>
              </div>
              <F label="retry" hint="JSON：{max_retries, backoff_ms}">
                <JsonTextarea value={current.retry ?? {}} onChange={(v) => updateTool({ retry: v && typeof v === 'object' && Object.keys(v as object).length ? v : null })} rows={3} />
              </F>
              <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
                <F label="config" hint="JSON（上方字段会同步到 config；headers/secret_ref/params 等可在此编辑）">
                  <JsonTextarea value={current.config ?? {}} onChange={(v) => updateTool({ config: (v as Record<string, unknown>) ?? {} })} rows={6} />
                </F>
                <F label="input_schema" hint="JSON Schema">
                  <JsonTextarea value={current.input_schema ?? {}} onChange={(v) => updateTool({ input_schema: (v as Record<string, unknown>) ?? {} })} rows={6} />
                </F>
              </div>
            </div>
          )
        ) : (
          <div className="text-[14px] text-[var(--muted)]">暂无工具，可从平台工具引用、添加系统预置或新建 HTTP 工具。</div>
        )}
      </div>

      {addOpen ? (
        <AddToolModal
          platformTools={platformTools}
          builtinTools={builtinTools}
          existingIds={tools.map((t) => t.id)}
          initialTab={platformTools.length ? 'platform' : builtinTools.length ? 'builtin' : 'http'}
          onClose={() => setAddOpen(false)}
          onAddPlatform={addPlatformRef}
          onAddBuiltin={addBuiltin}
          onCreatedHttp={(tool) => {
            update((d) => { d.tools = [...(d.tools ?? []), tool] })
            setSelectedId(tool.id)
            setAddOpen(false)
          }}
        />
      ) : null}
    </div>
  )
}
