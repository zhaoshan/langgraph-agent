import { useCallback, useEffect, useState } from 'react'

import { ApiError } from '../../shared/api/client'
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
  listKnowledgeCollections,
  listKnowledgeDocuments,
  listMcpServers,
  listRegistryTools,
  listSkills,
  searchKnowledge,
  searchMemory,
  type KnowledgeCollection,
  type KnowledgeDocument,
  type KnowledgeHit,
  type McpServer,
  type MemoryItem,
  type RegistryTool,
  type SkillItem,
} from './api'

type Tab = 'tools' | 'knowledge' | 'mcp' | 'skills' | 'memory'

const TABS: Array<{ key: Tab; label: string }> = [
  { key: 'tools', label: '工具注册表' },
  { key: 'knowledge', label: '知识库' },
  { key: 'mcp', label: 'MCP 服务器' },
  { key: 'skills', label: '技能' },
  { key: 'memory', label: 'Memory 浏览器' },
]

const inputCls = 'h-[30px] rounded-md border border-[var(--line-strong)] bg-white px-2 text-[12px] text-[var(--ink)] outline-none focus:border-[var(--primary)]'
const btnCls = 'h-[30px] rounded-md bg-[var(--primary)] px-3 text-[12px] font-medium text-white disabled:opacity-50'
const cardCls = 'rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4'

function errText(e: unknown): string {
  if (e instanceof ApiError) return `${e.code}: ${e.message}`
  return e instanceof Error ? e.message : String(e)
}

export default function ResourcesPage() {
  const [tab, setTab] = useState<Tab>('tools')
  const [error, setError] = useState('')

  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-4 p-6">
      <header>
        <h1 className="text-[18px] font-semibold text-[var(--ink)]">资源管理</h1>
        <p className="text-[13px] text-[var(--ink-2)]">平台级工具注册表、知识库（pgvector）、MCP 服务器、技能与 Memory Store。</p>
      </header>
      <div className="flex flex-wrap gap-1 border-b border-[var(--line)]" role="tablist">
        {TABS.map((t) => (
          <button
            key={t.key}
            role="tab"
            aria-selected={tab === t.key}
            data-testid={`res-tab-${t.key}`}
            className={`rounded-t-md px-3 py-2 text-[13px] ${tab === t.key ? 'bg-[var(--surface)] font-medium text-[var(--primary)]' : 'text-[var(--ink-2)] hover:text-[var(--ink)]'}`}
            onClick={() => { setTab(t.key); setError('') }}
          >
            {t.label}
          </button>
        ))}
      </div>
      {error ? <div className="rounded-md bg-rose-50 px-3 py-2 text-[12px] text-rose-700" data-testid="res-error">{error}</div> : null}
      {tab === 'tools' ? <ToolsPanel onError={setError} /> : null}
      {tab === 'knowledge' ? <KnowledgePanel onError={setError} /> : null}
      {tab === 'mcp' ? <McpPanel onError={setError} /> : null}
      {tab === 'skills' ? <SkillsPanel onError={setError} /> : null}
      {tab === 'memory' ? <MemoryPanel onError={setError} /> : null}
    </div>
  )
}

function ToolsPanel({ onError }: { onError: (s: string) => void }) {
  const [tools, setTools] = useState<RegistryTool[]>([])
  const [id, setId] = useState('')
  const [type, setType] = useState('builtin')
  const [configText, setConfigText] = useState('{"builtin":"current_time"}')
  const [loading, setLoading] = useState(true)

  const reload = useCallback(async () => {
    try {
      const res = await listRegistryTools()
      setTools(res.tools ?? [])
      onError('')
    } catch (e) {
      onError(errText(e))
    } finally {
      setLoading(false)
    }
  }, [onError])

  useEffect(() => { void reload() }, [reload])

  const create = async () => {
    let config: Record<string, unknown>
    try {
      config = JSON.parse(configText) as Record<string, unknown>
    } catch {
      onError('config JSON 格式无效')
      return
    }
    try {
      await createRegistryTool({ id: id.trim(), type, config })
      setId('')
      await reload()
    } catch (e) {
      onError(errText(e))
    }
  }

  return (
    <section className={cardCls}>
      <div className="mb-3 flex flex-wrap items-end gap-2">
        <label className="flex flex-col gap-1 text-[11px] text-[var(--ink-2)]">工具 id<input className={inputCls} placeholder="my_tool" value={id} onChange={(e) => setId(e.target.value)} /></label>
        <label className="flex flex-col gap-1 text-[11px] text-[var(--ink-2)]">类型
          <select className={inputCls} value={type} onChange={(e) => setType(e.target.value)}>
            {['builtin', 'http', 'mcp', 'skill', 'retriever'].map((x) => <option key={x} value={x}>{x}</option>)}
          </select>
        </label>
        <label className="flex min-w-[260px] flex-1 flex-col gap-1 text-[11px] text-[var(--ink-2)]">config（JSON）
          <input className={`${inputCls} mono`} value={configText} onChange={(e) => setConfigText(e.target.value)} />
        </label>
        <button data-testid="tool-create" className={btnCls} disabled={!id.trim()} onClick={() => void create()}>新增工具</button>
      </div>
      {loading ? <div className="text-[12px] text-[var(--muted)]">加载中…</div> : null}
      <div className="flex flex-col gap-2" data-testid="tools-registry-list">
        {tools.map((t) => (
          <div key={t.id} className="flex items-center gap-3 rounded-lg border border-[var(--line)] p-3 text-[12px]">
            <span className="font-mono font-medium">{t.id}</span>
            <span className="rounded bg-[var(--bg)] px-1.5 py-0.5 text-[11px] text-[var(--muted)]">{t.type}</span>
            {t.version ? <span className="font-mono text-[11px] text-[var(--muted)]">v{t.version}</span> : null}
            <span className="min-w-0 flex-1 truncate font-mono text-[11px] text-[var(--muted)]">{JSON.stringify(t.config)}</span>
            <button data-testid={`tool-delete-${t.id}`} className="text-rose-600" onClick={() => void deleteRegistryTool(t.id).then(reload).catch((e) => onError(errText(e)))}>删除</button>
          </div>
        ))}
        {!loading && !tools.length ? <div className="text-[12px] text-[var(--muted)]">暂无工具</div> : null}
      </div>
    </section>
  )
}

function KnowledgePanel({ onError }: { onError: (s: string) => void }) {
  const [collections, setCollections] = useState<KnowledgeCollection[]>([])
  const [selected, setSelected] = useState('')
  const [docs, setDocs] = useState<KnowledgeDocument[]>([])
  const [newName, setNewName] = useState('')
  const [docTitle, setDocTitle] = useState('')
  const [docContent, setDocContent] = useState('')
  const [query, setQuery] = useState('')
  const [hits, setHits] = useState<KnowledgeHit[]>([])

  const reload = useCallback(async () => {
    try {
      const res = await listKnowledgeCollections()
      const list = res.collections ?? []
      setCollections(list)
      setSelected((prev) => (prev && list.some((c) => c.collection_id === prev) ? prev : list[0]?.collection_id ?? ''))
      onError('')
    } catch (e) {
      onError(errText(e))
    }
  }, [onError])

  useEffect(() => { void reload() }, [reload])

  const loadDocs = useCallback(async (cid: string) => {
    if (!cid) { setDocs([]); return }
    try {
      const res = await listKnowledgeDocuments(cid)
      setDocs(res.documents ?? [])
    } catch (e) {
      onError(errText(e))
    }
  }, [onError])

  useEffect(() => { void loadDocs(selected) }, [selected, loadDocs])

  const createCol = async () => {
    try {
      await createKnowledgeCollection({ name: newName.trim() })
      setNewName('')
      await reload()
    } catch (e) { onError(errText(e)) }
  }
  const addDoc = async () => {
    if (!selected) return
    try {
      await addKnowledgeDocument(selected, { title: docTitle, content: docContent })
      setDocTitle(''); setDocContent('')
      await loadDocs(selected)
    } catch (e) { onError(errText(e)) }
  }
  const runSearch = async () => {
    if (!selected || !query.trim()) return
    try {
      const res = await searchKnowledge(selected, { query: query.trim(), top_k: 5, min_score: 0.0 })
      setHits(res.results ?? [])
    } catch (e) { onError(errText(e)) }
  }

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
      <section className={`${cardCls} flex flex-col gap-2`}>
        <div className="text-[13px] font-semibold">知识库集合</div>
        <div className="flex gap-1.5">
          <input className={`${inputCls} min-w-0 flex-1`} placeholder="新集合名称" value={newName} onChange={(e) => setNewName(e.target.value)} />
          <button data-testid="knowledge-create-collection" className={btnCls} disabled={!newName.trim()} onClick={() => void createCol()}>新建</button>
        </div>
        <div className="flex flex-col gap-1" data-testid="knowledge-collections">
          {collections.map((c) => (
            <div key={c.collection_id} className={`flex items-center gap-2 rounded-md border px-2 py-1.5 text-[12px] ${selected === c.collection_id ? 'border-[var(--primary-line)] bg-[var(--primary-weak)]' : 'border-transparent hover:bg-[var(--bg)]'}`}>
              <button className="min-w-0 flex-1 truncate text-left" onClick={() => setSelected(c.collection_id)}>{c.name}</button>
              <span className="text-[10px] font-mono text-[var(--muted)]">{c.collection_id.slice(0, 10)}</span>
              <button className="text-rose-600" onClick={() => void deleteKnowledgeCollection(c.collection_id).then(reload).catch((e) => onError(errText(e)))}>删除</button>
            </div>
          ))}
          {!collections.length ? <div className="text-[12px] text-[var(--muted)]">暂无集合</div> : null}
        </div>
      </section>

      <section className={`${cardCls} flex flex-col gap-2 lg:col-span-2`}>
        <div className="text-[13px] font-semibold">文档与检索 {selected ? <span className="ml-1 font-mono text-[11px] font-normal text-[var(--muted)]">{selected}</span> : null}</div>
        <input className={inputCls} placeholder="文档标题" value={docTitle} onChange={(e) => setDocTitle(e.target.value)} />
        <textarea className="min-h-[90px] rounded-md border border-[var(--line-strong)] bg-white p-2 text-[12px]" placeholder="文档正文（导入时自动切片并生成 embedding）" value={docContent} onChange={(e) => setDocContent(e.target.value)} />
        <button data-testid="knowledge-add-document" className={`${btnCls} w-fit`} disabled={!selected || !docContent.trim()} onClick={() => void addDoc()}>导入文档</button>
        <div className="flex flex-col gap-1" data-testid="knowledge-documents">
          {docs.map((d) => (
            <div key={d.document_id} className="flex items-center gap-2 rounded-md bg-[var(--bg)] px-2 py-1.5 text-[12px]">
              <span className="min-w-0 flex-1 truncate">{d.title}</span>
              <span className="text-[11px] text-[var(--muted)]">{d.chunk_count} chunks</span>
              <button className="text-rose-600" onClick={() => void deleteKnowledgeDocument(d.document_id).then(() => loadDocs(selected)).catch((e) => onError(errText(e)))}>删除</button>
            </div>
          ))}
          {!docs.length ? <div className="text-[12px] text-[var(--muted)]">暂无文档</div> : null}
        </div>
        <div className="mt-2 flex gap-1.5 border-t border-[var(--line)] pt-3">
          <input data-testid="knowledge-query" className={`${inputCls} min-w-0 flex-1`} placeholder="输入检索 query 测试" value={query} onChange={(e) => setQuery(e.target.value)} />
          <button data-testid="knowledge-search" className={btnCls} disabled={!selected || !query.trim()} onClick={() => void runSearch()}>检索</button>
        </div>
        <div className="flex flex-col gap-1" data-testid="knowledge-search-results">
          {hits.map((h) => (
            <div key={h.chunk_id} className="rounded-md border border-[var(--line)] p-2 text-[12px]">
              <div className="flex items-center gap-2 text-[11px] text-[var(--muted)]">
                <span>{h.source}</span><span>score={h.score}</span>
              </div>
              <div className="mt-1 text-[var(--ink-2)]">{h.content}</div>
            </div>
          ))}
        </div>
      </section>
    </div>
  )
}

function McpPanel({ onError }: { onError: (s: string) => void }) {
  const [servers, setServers] = useState<McpServer[]>([])
  const [id, setId] = useState('')
  const [url, setUrl] = useState('')
  const [transport, setTransport] = useState('http')
  const [authRef, setAuthRef] = useState('')

  const reload = useCallback(async () => {
    try { setServers((await listMcpServers()).mcp_servers ?? []); onError('') } catch (e) { onError(errText(e)) }
  }, [onError])
  useEffect(() => { void reload() }, [reload])

  const create = async () => {
    try {
      await createMcpServer({ id: id.trim(), transport, url: url.trim(), auth_ref: authRef.trim() })
      setId(''); setUrl(''); setAuthRef('')
      await reload()
    } catch (e) { onError(errText(e)) }
  }
  return (
    <section className={cardCls}>
      <div className="mb-3 flex flex-wrap items-end gap-2">
        <label className="flex flex-col gap-1 text-[11px] text-[var(--ink-2)]">id<input className={inputCls} value={id} onChange={(e) => setId(e.target.value)} /></label>
        <label className="flex flex-col gap-1 text-[11px] text-[var(--ink-2)]">transport
          <select className={inputCls} value={transport} onChange={(e) => setTransport(e.target.value)}>
            {['http', 'sse', 'stdio'].map((x) => <option key={x} value={x}>{x}</option>)}
          </select>
        </label>
        <label className="flex min-w-[240px] flex-1 flex-col gap-1 text-[11px] text-[var(--ink-2)]">url<input className={inputCls} placeholder="https://mcp.example.com/mcp" value={url} onChange={(e) => setUrl(e.target.value)} /></label>
        <label className="flex flex-col gap-1 text-[11px] text-[var(--ink-2)]">auth_ref<input className={inputCls} placeholder="env:MY_MCP_TOKEN" value={authRef} onChange={(e) => setAuthRef(e.target.value)} /></label>
        <button data-testid="mcp-create" className={btnCls} disabled={!id.trim()} onClick={() => void create()}>新增 MCP</button>
      </div>
      <div className="flex flex-col gap-2" data-testid="mcp-list">
        {servers.map((s) => (
          <div key={s.id} className="flex items-center gap-3 rounded-lg border border-[var(--line)] p-3 text-[12px]">
            <span className="font-mono font-medium">{s.id}</span>
            <span className="rounded bg-[var(--bg)] px-1.5 py-0.5 text-[11px]">{s.transport}</span>
            <span className="min-w-0 flex-1 truncate font-mono text-[11px] text-[var(--muted)]">{s.url || s.command}</span>
            <button className="text-rose-600" onClick={() => void deleteMcpServer(s.id).then(reload).catch((e) => onError(errText(e)))}>删除</button>
          </div>
        ))}
        {!servers.length ? <div className="text-[12px] text-[var(--muted)]">暂无 MCP 服务器</div> : null}
      </div>
    </section>
  )
}

function SkillsPanel({ onError }: { onError: (s: string) => void }) {
  const [skills, setSkills] = useState<SkillItem[]>([])
  const [id, setId] = useState('')
  const [mode, setMode] = useState('llm')
  const [prompt, setPrompt] = useState('')
  const [script, setScript] = useState('')

  const reload = useCallback(async () => {
    try { setSkills((await listSkills()).skills ?? []); onError('') } catch (e) { onError(errText(e)) }
  }, [onError])
  useEffect(() => { void reload() }, [reload])

  const create = async () => {
    try {
      await createSkill({ id: id.trim(), mode, prompt: prompt.trim(), script: script.trim() })
      setId(''); setPrompt(''); setScript('')
      await reload()
    } catch (e) { onError(errText(e)) }
  }
  return (
    <section className={cardCls}>
      <div className="mb-3 flex flex-wrap items-end gap-2">
        <label className="flex flex-col gap-1 text-[11px] text-[var(--ink-2)]">id<input className={inputCls} value={id} onChange={(e) => setId(e.target.value)} /></label>
        <label className="flex flex-col gap-1 text-[11px] text-[var(--ink-2)]">mode
          <select className={inputCls} value={mode} onChange={(e) => setMode(e.target.value)}>
            <option value="llm">llm</option>
            <option value="script">script</option>
          </select>
        </label>
        {mode === 'llm' ? (
          <label className="flex min-w-[260px] flex-1 flex-col gap-1 text-[11px] text-[var(--ink-2)]">prompt<input className={inputCls} value={prompt} onChange={(e) => setPrompt(e.target.value)} /></label>
        ) : (
          <label className="flex min-w-[260px] flex-1 flex-col gap-1 text-[11px] text-[var(--ink-2)]">script<input className={inputCls} value={script} onChange={(e) => setScript(e.target.value)} /></label>
        )}
        <button data-testid="skill-create" className={btnCls} disabled={!id.trim()} onClick={() => void create()}>新增技能</button>
      </div>
      <div className="flex flex-col gap-2" data-testid="skills-list">
        {skills.map((s) => (
          <div key={s.id} className="flex items-center gap-3 rounded-lg border border-[var(--line)] p-3 text-[12px]">
            <span className="font-mono font-medium">{s.id}</span>
            <span className="rounded bg-[var(--bg)] px-1.5 py-0.5 text-[11px]">{s.mode}</span>
            <span className="min-w-0 flex-1 truncate text-[11px] text-[var(--muted)]">{s.prompt || s.script}</span>
            <button className="text-rose-600" onClick={() => void deleteSkill(s.id).then(reload).catch((e) => onError(errText(e)))}>删除</button>
          </div>
        ))}
        {!skills.length ? <div className="text-[12px] text-[var(--muted)]">暂无技能</div> : null}
      </div>
    </section>
  )
}

function MemoryPanel({ onError }: { onError: (s: string) => void }) {
  const [namespace, setNamespace] = useState('user:u1')
  const [query, setQuery] = useState('')
  const [items, setItems] = useState<MemoryItem[]>([])
  const [loaded, setLoaded] = useState(false)

  const search = async () => {
    if (!namespace.trim()) return
    try {
      const res = await searchMemory(namespace.trim(), query.trim())
      setItems(res.items ?? [])
      setLoaded(true)
      onError('')
    } catch (e) { onError(errText(e)) }
  }

  return (
    <section className={cardCls}>
      <div className="mb-3 flex flex-wrap items-end gap-2">
        <label className="flex flex-col gap-1 text-[11px] text-[var(--ink-2)]">namespace<input data-testid="memory-namespace" className={inputCls} value={namespace} onChange={(e) => setNamespace(e.target.value)} /></label>
        <label className="flex min-w-[220px] flex-1 flex-col gap-1 text-[11px] text-[var(--ink-2)]">query（可选）<input data-testid="memory-query" className={inputCls} value={query} onChange={(e) => setQuery(e.target.value)} /></label>
        <button data-testid="memory-search" className={btnCls} disabled={!namespace.trim()} onClick={() => void search()}>查询 Memory</button>
      </div>
      <div className="flex flex-col gap-2" data-testid="memory-list">
        {items.map((m) => (
          <div key={`${m.namespace.join(':')}:${m.key}`} className="flex items-start gap-3 rounded-lg border border-[var(--line)] p-3 text-[12px]">
            <div className="min-w-0 flex-1">
              <div className="font-mono text-[11px] text-[var(--ink-2)]">{m.namespace.join(':')} / {m.key}</div>
              <pre className="mt-1 max-h-32 overflow-auto whitespace-pre-wrap text-[11px] text-[var(--muted)]">{JSON.stringify(m.value, null, 2)}</pre>
            </div>
            <button
              className="text-rose-600"
              onClick={() => void deleteMemory(namespace.trim(), m.key).then(search).catch((e) => onError(errText(e)))}
            >
              删除
            </button>
          </div>
        ))}
        {loaded && !items.length ? <div className="text-[12px] text-[var(--muted)]">该 namespace 下暂无 memory item</div> : null}
      </div>
    </section>
  )
}
