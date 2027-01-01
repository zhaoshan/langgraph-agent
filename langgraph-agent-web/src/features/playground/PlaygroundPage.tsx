import { useCallback, useEffect, useRef, useState } from 'react'
import { useParams } from 'react-router-dom'

import { ApiError } from '../../shared/api/client'
import { streamSSE, type SSEEnvelope } from '../../shared/api/sse'
import type {
  AgentDetail,
  CheckpointSnapshot,
  InterruptPayload,
  JsonSchema,
  MessageItem,
  Session,
} from '../../shared/api/types'
import { getAgent } from '../agents/api'
import { createThread, forkThread, getHistory, getState, listMessages, listThreads } from './api'

interface ChatMessage {
  role: string
  content: string
}

interface TimelineItem {
  id: number
  node: string
  status: 'running' | 'ok' | 'error'
  error?: string | null
}

interface SubagentItem {
  id: string
  name: string
  parent_node?: string
  ns?: string
  status: 'running' | 'done' | 'error'
  text: string
  output?: string
  error?: string
}

interface TodoItem {
  content?: string
  status?: string
  id?: string
  [key: string]: unknown
}

function errText(e: unknown): string {
  if (e instanceof ApiError) return `${e.code}: ${e.message}`
  return e instanceof Error ? e.message : String(e)
}

export default function PlaygroundPage() {
  const { agentId } = useParams<{ agentId: string }>()
  const [detail, setDetail] = useState<AgentDetail | null>(null)
  const [mode, setMode] = useState<'draft' | 'published'>('draft')
  const [nonce, setNonce] = useState(0)
  const [session, setSession] = useState<Session | null>(null)
  const [sessions, setSessions] = useState<Session[]>([])
  const [sessionsLoading, setSessionsLoading] = useState(false)
  const selectSeqRef = useRef(0)
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [streaming, setStreaming] = useState('')
  const streamingRef = useRef('')
  const timelineSeq = useRef(0)
  const [timeline, setTimeline] = useState<TimelineItem[]>([])
  const [events, setEvents] = useState<SSEEnvelope[]>([])
  const [pendingInterrupt, setPendingInterrupt] = useState<InterruptPayload | null>(null)
  const [interruptValues, setInterruptValues] = useState<Record<string, unknown>>({})
  const [currentRunId, setCurrentRunId] = useState('')
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [stateSnap, setStateSnap] = useState<unknown>(null)
  const [history, setHistory] = useState<CheckpointSnapshot[]>([])
  const [trace, setTrace] = useState<unknown>(null)
  const [subagents, setSubagents] = useState<SubagentItem[]>([])
  const [inspectorTab, setInspectorTab] = useState<'timeline' | 'state' | 'trace' | 'history' | 'agents'>('timeline')
  const [todos, setTodos] = useState<TodoItem[]>([])
  const [forkCheckpoint, setForkCheckpoint] = useState('')
  const [forkUpdate, setForkUpdate] = useState('{"messages":[{"role":"user","content":"查询账户余额"}]}')

  useEffect(() => {
    if (!agentId) return
    let cancelled = false
    getAgent(agentId)
      .then((d) => { if (!cancelled) setDetail(d) })
      .catch((e) => { if (!cancelled) setError(errText(e)) })
    return () => { cancelled = true }
  }, [agentId])

  const refreshContext = useCallback(async (threadId: string) => {
    try {
      const [st, hist] = await Promise.all([getState(threadId), getHistory(threadId, 20)])
      setStateSnap(st)
      setHistory(hist.history ?? [])
    } catch {
      // 状态/历史刷新失败不阻断对话
    }
  }, [])

  const refreshSessions = useCallback(async () => {
    if (!agentId) return
    setSessionsLoading(true)
    try {
      const res = await listThreads(agentId)
      setSessions(res.threads ?? [])
    } catch {
      // 会话列表失败不阻断新会话试跑
    } finally {
      setSessionsLoading(false)
    }
  }, [agentId])

  useEffect(() => {
    void refreshSessions()
  }, [refreshSessions])

  const selectSession = useCallback(async (target: Session) => {
    if (busy) return
    const seq = ++selectSeqRef.current
    setSession(target)
    setError('')
    setMessages([])
    setTimeline([])
    setEvents([])
    setPendingInterrupt(null)
    setInterruptValues({})
    setCurrentRunId('')
    setTrace(null)
    setSubagents([])
    setTodos([])
    setForkCheckpoint('')
    setStreaming('')
    streamingRef.current = ''
    timelineSeq.current = 0
    try {
      const res = await listMessages(target.thread_id)
      if (seq !== selectSeqRef.current) return
      setMessages((res.messages ?? []).map((m) => ({ role: m.role, content: m.content })))
    } catch (e) {
      if (seq === selectSeqRef.current) setError(errText(e))
    }
    if (seq === selectSeqRef.current) void refreshContext(target.thread_id)
  }, [busy, refreshContext])

  useEffect(() => {
    if (!agentId || !detail) return
    let cancelled = false
    setError('')
    createThread({ agent_id: agentId, mode, version: mode === 'draft' ? 'draft' : undefined, channel: 'playground' })
      .then((s) => {
        if (cancelled) return
        setSession(s)
        setMessages([])
        setTimeline([])
        setSubagents([])
        setTodos([])
        setEvents([])
        setStateSnap(null)
        setHistory([])
        setPendingInterrupt(null)
        setTrace(null)
        setStreaming('')
        streamingRef.current = ''
        void refreshContext(s.thread_id)
        void refreshSessions()
      })
      .catch((e) => { if (!cancelled) { setSession(null); setError(errText(e)) } })
    return () => { cancelled = true }
  }, [agentId, mode, detail, nonce, refreshContext, refreshSessions])

  const handleEvent = useCallback((ev: SSEEnvelope) => {
    setEvents((prev) => [...prev, ev])
    if (ev.type === 'run.created') {
      setCurrentRunId(ev.run_id)
    } else if (ev.type === 'node.start') {
      timelineSeq.current += 1
      const node = String(ev.data.node ?? '')
      setTimeline((prev) => [...prev, { id: timelineSeq.current, node, status: 'running' }])
    } else if (ev.type === 'node.end') {
      const node = String(ev.data.node ?? '')
      const status = ev.data.status === 'error' ? 'error' : 'ok'
      setTimeline((prev) => {
        const idx = [...prev].reverse().findIndex((t) => t.node === node && t.status === 'running')
        if (idx < 0) return prev
        const realIdx = prev.length - 1 - idx
        const next = [...prev]
        next[realIdx] = { ...next[realIdx], status, error: (ev.data.error as string) ?? null }
        return next
      })
    } else if (ev.type === 'message.delta') {
      const delta = String(ev.data.delta ?? '')
      if (delta) {
        streamingRef.current += delta
        setStreaming(streamingRef.current)
      }
    } else if (ev.type === 'subagent.start' || ev.type === 'subagent.delta' || ev.type === 'subagent.end') {
      const rawName = String(ev.data.subagent ?? ev.data.name ?? ev.data.id ?? 'subagent')
      const parentNode = ev.data.parent_node ? String(ev.data.parent_node) : undefined
      const ns = ev.data.ns ? String(ev.data.ns) : undefined
      const sid = `${parentNode ?? ''}:${ns ?? ''}:${rawName}`
      setSubagents((prev) => {
        const idx = prev.findIndex((x) => x.id === sid)
        const existing = idx >= 0 ? prev[idx] : { id: sid, name: rawName, parent_node: parentNode, ns, status: 'running' as const, text: '' }
        let next: SubagentItem = { ...existing, status: 'running' }
        if (ev.type === 'subagent.start') {
          next = { ...next, status: 'running', text: '' }
        } else if (ev.type === 'subagent.delta') {
          const delta = String(ev.data.delta ?? ev.data.content ?? ev.data.text ?? '')
          next = { ...next, text: existing.text + delta }
        } else {
          const status = String(ev.data.status ?? 'done')
          next = {
            ...next,
            status: status === 'error' || status === 'failed' ? 'error' : 'done',
            output: ev.data.output != null ? String(ev.data.output) : existing.text,
            error: ev.data.error ? String(ev.data.error) : undefined,
          }
        }
        return idx >= 0 ? prev.map((x, i) => (i === idx ? next : x)) : [...prev, next]
      })
    } else if (ev.type === 'custom' && (ev.data.type === 'todo.updated' || ev.data.kind === 'todo.updated' || Array.isArray(ev.data.todos))) {
      const list = Array.isArray(ev.data.todos) ? (ev.data.todos as TodoItem[]) : []
      setTodos(list)
    } else if (ev.type === 'todo.updated') {
      const list = Array.isArray(ev.data.todos) ? (ev.data.todos as TodoItem[]) : Array.isArray(ev.data.items) ? (ev.data.items as TodoItem[]) : []
      setTodos(list)
    } else if (ev.type === 'interrupt.requested') {
      setPendingInterrupt({
        interrupt_id: String(ev.data.interrupt_id ?? ''),
        value: (ev.data.value ?? {}) as InterruptPayload['value'],
        response_schema: (ev.data.response_schema ?? null) as JsonSchema | null,
      })
      setInterruptValues({})
    } else if (ev.type === 'run.completed') {
      setTrace((ev.data.trace as unknown) ?? null)
      const output = (ev.data.output as { messages?: MessageItem[] } | undefined) ?? undefined
      const assistant = [...(output?.messages ?? [])].reverse().find((m) => m.role === 'assistant')
      const content = assistant?.content || streamingRef.current
      if (content.trim()) setMessages((prev) => [...prev, { role: 'assistant', content }])
      streamingRef.current = ''
      setStreaming('')
      setPendingInterrupt(null)
    } else if (ev.type === 'run.error') {
      setError(`${String(ev.data.code ?? 'RUN_ERROR')}: ${String(ev.data.message ?? '运行失败')}`)
    }
  }, [])

  const streamAndFinalize = useCallback(async (path: string, body: unknown) => {
    setBusy(true)
    setError('')
    setEvents([])
    setTimeline([])
    streamingRef.current = ''
    setStreaming('')
    try {
      await streamSSE(path, body, handleEvent)
    } catch (e) {
      setError(errText(e))
    } finally {
      if (streamingRef.current.trim()) {
        const text = streamingRef.current
        setMessages((prev) => [...prev, { role: 'assistant', content: text }])
        streamingRef.current = ''
        setStreaming('')
      }
      if (session) await refreshContext(session.thread_id)
      await refreshSessions()
      setBusy(false)
    }
  }, [handleEvent, refreshContext, refreshSessions, session])

  const send = async () => {
    const content = input.trim()
    if (!content || !session || busy) return
    setInput('')
    setMessages((prev) => [...prev, { role: 'user', content }])
    setPendingInterrupt(null)
    setTrace(null)
    await streamAndFinalize(`/threads/${session.thread_id}/runs`, {
      input: { messages: [{ role: 'user', content }] },
      stream: true,
    })
  }

  const submitInterrupt = async () => {
    if (!session || !pendingInterrupt || !currentRunId) return
    const payload: Record<string, unknown> = {}
    for (const [name, prop] of Object.entries(pendingInterrupt.response_schema?.properties ?? {})) {
      const val = interruptValues[name]
      if (val !== undefined) payload[name] = val
      else if (prop.type === 'boolean') payload[name] = false
    }
    setPendingInterrupt(null)
    setInterruptValues({})
    await streamAndFinalize(`/runs/${currentRunId}/resume`, { resume: payload, stream: true })
  }

  const submitFork = async () => {
    if (!session || !forkCheckpoint) return
    let update: Record<string, unknown>
    try {
      update = JSON.parse(forkUpdate) as Record<string, unknown>
    } catch {
      setError('分叉状态 JSON 格式无效')
      return
    }
    try {
      await forkThread(session.thread_id, { checkpoint_id: forkCheckpoint, update })
      setForkCheckpoint('')
      await streamAndFinalize(`/threads/${session.thread_id}/runs`, { input: null, stream: true })
    } catch (e) {
      setError(errText(e))
    }
  }

  return (
    <div className="flex h-full flex-col gap-3 p-4">
      <header className="flex flex-wrap items-center gap-2">
        <div>
          <h1 className="text-[17px] font-semibold">试跑 Playground · {detail?.name ?? agentId}</h1>
          <div className="text-[13px] text-[var(--ink-2)]">
            {session ? `thread=${session.thread_id} · mode=${session.mode} · version=${session.agent_version}` : '未建立会话'}
          </div>
        </div>
        <label className="ml-auto flex items-center gap-2 text-[13px]">
          模式
          <select data-testid="mode-select" className="rounded-md border border-[var(--line)] bg-white px-2 py-1 text-[13px]" value={mode} onChange={(e) => setMode(e.target.value as 'draft' | 'published')}>
            <option value="draft">草稿 draft</option>
            <option value="published">已发布 published</option>
          </select>
        </label>
        <button data-testid="new-session" className="rounded-md border border-[var(--line)] px-2.5 py-1 text-[13px]" onClick={() => setNonce((n) => n + 1)}>
          新建会话
        </button>
      </header>
      {error ? <div data-testid="playground-error" className="rounded-md bg-rose-50 px-3 py-1.5 text-[13px] text-rose-700">{error}</div> : null}

      <div className="flex min-h-0 flex-1 flex-col gap-3 lg:flex-row">
        <aside className="flex max-h-[180px] w-full flex-none flex-col rounded-xl border border-[var(--line)] bg-[var(--surface)] lg:max-h-none lg:w-[230px]" data-testid="playground-sessions">
          <div className="flex flex-none items-center justify-between gap-2 border-b border-[var(--line)] px-3 py-2">
            <span className="text-[13px] font-semibold text-[var(--ink)]">历史会话</span>
            <span className="rounded-full bg-[var(--bg)] px-1.5 text-[11px] text-[var(--muted)]">{sessions.length}</span>
          </div>
          <div className="flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto p-2">
            {sessionsLoading && !sessions.length ? <div className="px-2 py-2 text-[12px] text-[var(--muted)]">加载中…</div> : null}
            {sessions.map((s) => {
              const active = session?.thread_id === s.thread_id
              return (
                <button
                  key={s.thread_id}
                  type="button"
                  data-testid={`session-item-${s.thread_id}`}
                  aria-current={active ? 'true' : undefined}
                  className={`flex cursor-pointer flex-col gap-0.5 rounded-lg border px-2.5 py-2 text-left text-[12px] transition-colors ${
                    active ? 'border-[var(--primary-line)] bg-[var(--primary-weak)]' : 'border-transparent hover:border-[var(--line)] hover:bg-[var(--bg)]'
                  }`}
                  disabled={busy}
                  onClick={() => void selectSession(s)}
                >
                  <span className={`truncate font-mono text-[11px] font-medium ${active ? 'text-[var(--primary)]' : 'text-[var(--ink)]'}`}>{s.thread_id}</span>
                  <span className="flex items-center gap-1.5 text-[11px] text-[var(--muted)]">
                    <span>{s.mode}</span><span>·</span><span>v{s.agent_version}</span>
                    {s.source && s.source !== 'manual' ? <><span>·</span><span>{s.source}</span></> : null}
                  </span>
                  <span className="truncate text-[10px] text-[var(--muted)]">{s.created_at || ''}</span>
                </button>
              )
            })}
            {!sessionsLoading && !sessions.length ? <div className="px-2 py-3 text-[12px] leading-relaxed text-[var(--muted)]">暂无历史会话</div> : null}
          </div>
        </aside>

        <section className="flex min-h-[420px] min-w-0 flex-1 flex-col rounded-xl border border-[var(--line)] bg-[var(--surface)]">
          <div className="flex-1 overflow-auto p-3">
            <div className="flex flex-col gap-2" data-testid="chat-messages">
              {messages.map((m, i) => (
                <div key={i} className={`max-w-[90%] rounded-lg px-3 py-1.5 text-[14px] ${m.role === 'user' ? 'self-end bg-indigo-600 text-white' : 'self-start bg-slate-100 text-[var(--ink)]'}`}>
                  {m.content}
                </div>
              ))}
              {streaming ? (
                <div className="max-w-[90%] self-start rounded-lg bg-slate-100 px-3 py-1.5 text-[14px]" data-testid="streaming-text">
                  {streaming}
                </div>
              ) : null}
            </div>
          </div>
          {pendingInterrupt ? (
            <div data-testid="interrupt-form" className="border-t border-amber-200 bg-amber-50 p-3 text-[13px]">
              <div className="mb-2 font-semibold text-amber-800">{String(pendingInterrupt.value.prompt ?? pendingInterrupt.value.kind ?? '需要人工确认')}</div>
              <div className="flex flex-col gap-2">
                {Object.entries(pendingInterrupt.response_schema?.properties ?? {}).map(([name, prop]) => {
                  const required = (pendingInterrupt.response_schema?.required ?? []).includes(name)
                  if (prop.type === 'boolean') {
                    return (
                      <label key={name} className="flex items-center gap-2">
                        <input
                          data-testid={`interrupt-${name}`}
                          type="checkbox"
                          checked={Boolean(interruptValues[name])}
                          onChange={(e) => setInterruptValues((v) => ({ ...v, [name]: e.target.checked }))}
                        />
                        {name}{required ? ' *' : ''}
                      </label>
                    )
                  }
                  return (
                    <label key={name} className="flex flex-col gap-1">
                      {name}{required ? ' *' : ''}
                      <input
                        data-testid={`interrupt-${name}`}
                        className="rounded-md border border-[var(--line)] bg-white px-2 py-1 text-[13px]"
                        value={String(interruptValues[name] ?? '')}
                        onChange={(e) => setInterruptValues((v) => ({ ...v, [name]: e.target.value }))}
                      />
                    </label>
                  )
                })}
                <button data-testid="interrupt-submit" className="w-fit rounded-md bg-amber-600 px-3 py-1 text-[13px] text-white disabled:opacity-50" disabled={busy} onClick={() => void submitInterrupt()}>
                  提交审批并继续
                </button>
              </div>
            </div>
          ) : null}
          <div className="flex gap-2 border-t border-[var(--line)] p-2">
            <textarea
              data-testid="chat-input"
              className="flex-1 rounded-md border border-[var(--line)] bg-white px-2 py-1 text-[14px]"
              rows={2}
              placeholder="输入消息，如：你好 / 查询账户余额"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); void send() }
              }}
            />
            <button data-testid="chat-send" className="rounded-md bg-indigo-600 px-3 py-1 text-[14px] text-white disabled:opacity-50" disabled={busy || !session || !input.trim()} onClick={() => void send()}>
              发送
            </button>
          </div>
        </section>

        <section className="flex min-h-0 w-full flex-none flex-col rounded-xl border border-[var(--line)] bg-[var(--surface)] lg:h-full lg:w-[480px]" data-testid="playground-inspector">
          <div className="flex flex-none items-center gap-1 overflow-x-auto border-b border-[var(--line)] px-2 py-1.5" role="tablist" aria-label="运行检查器">
            {([
              ['timeline', '时间线'],
              ['state', '状态'],
              ['trace', 'Trace'],
              ['history', '历史/分叉'],
              ['agents', '子Agent/Todo'],
            ] as const).map(([key, label]) => (
              <button
                key={key}
                type="button"
                role="tab"
                aria-selected={inspectorTab === key}
                data-testid={`pg-tab-${key}`}
                className={`flex h-[28px] flex-none cursor-pointer items-center rounded-md px-2.5 text-[13px] transition-colors ${inspectorTab === key ? 'bg-[var(--primary-weak)] font-medium text-[var(--primary)]' : 'text-[var(--ink-2)] hover:bg-[var(--bg)]'}`}
                onClick={() => setInspectorTab(key)}
              >
                {label}
                {key === 'agents' && subagents.length + todos.length > 0 ? (
                  <span className="ml-1 rounded-full bg-white/70 px-1 text-[11px]">{subagents.length + todos.length}</span>
                ) : null}
              </button>
            ))}
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto p-3">
            {inspectorTab === 'timeline' ? (
              <div data-testid="timeline" className="flex flex-col gap-1 text-[13px]">
                {timeline.map((t) => (
                  <div key={t.id} className="flex items-center gap-2">
                    <span className={`inline-block h-2 w-2 rounded-full ${t.status === 'running' ? 'bg-amber-400' : t.status === 'error' ? 'bg-rose-500' : 'bg-emerald-500'}`} />
                    <span className="font-mono">{t.node}</span>
                    <span className="text-[var(--muted)]">{t.status}</span>
                  </div>
                ))}
                {!timeline.length ? <span className="text-[var(--muted)]">暂无节点事件</span> : null}
              </div>
            ) : null}

            {inspectorTab === 'state' ? (
              <div>
                <div className="mb-1 flex items-center justify-between text-[13px] text-[var(--muted)]">
                  <span>State 快照</span><span>events: {events.length}</span>
                </div>
                <pre data-testid="state-json" className="max-h-[420px] overflow-auto whitespace-pre-wrap rounded bg-[var(--bg)] p-2 text-[12px]">{JSON.stringify(stateSnap, null, 2)}</pre>
              </div>
            ) : null}

            {inspectorTab === 'trace' ? (
              <div>
                <div className="mb-1 text-[13px] text-[var(--muted)]">Trace 摘要</div>
                <pre className="max-h-[420px] overflow-auto whitespace-pre-wrap rounded bg-[var(--bg)] p-2 text-[12px]" data-testid="trace-json">{JSON.stringify(trace, null, 2)}</pre>
              </div>
            ) : null}

            {inspectorTab === 'history' ? (
              <div>
                <div className="mb-2 text-[13px] text-[var(--muted)]">Checkpoints / 时间旅行</div>
                <div className="flex flex-col gap-1" data-testid="history-list">
                  {history.map((h, i) => (
                    <div key={h.checkpoint_id || i} className="flex items-center gap-2 rounded-md bg-[var(--bg)] px-2 py-1 text-[12px]">
                      <span className="font-mono">{i}: {h.checkpoint_id.slice(0, 12)}</span>
                      <span className="text-[var(--muted)]">next={JSON.stringify(h.next)}</span>
                      <button data-testid={`fork-select-${i}`} className="ml-auto text-indigo-600" onClick={() => setForkCheckpoint(h.checkpoint_id)}>
                        选择分叉
                      </button>
                    </div>
                  ))}
                  {!history.length ? <span className="text-[13px] text-[var(--muted)]">暂无 checkpoint</span> : null}
                </div>
                {forkCheckpoint ? (
                  <div className="mt-2 flex flex-col gap-1 border-t border-[var(--line)] pt-2">
                    <div className="font-mono text-[12px] text-[var(--ink-2)]">fork from {forkCheckpoint.slice(0, 12)} · update(JSON)</div>
                    <textarea data-testid="fork-update" className="rounded-md border border-[var(--line)] bg-white p-1 font-mono text-[12px]" rows={3} value={forkUpdate} onChange={(e) => setForkUpdate(e.target.value)} />
                    <button data-testid="fork-submit" className="w-fit rounded-md bg-indigo-600 px-2.5 py-1 text-[13px] text-white disabled:opacity-50" disabled={busy} onClick={() => void submitFork()}>
                      分叉并继续运行
                    </button>
                  </div>
                ) : null}
              </div>
            ) : null}

            {inspectorTab === 'agents' ? (
              <div className="flex flex-col gap-3">
                <div data-testid="subagent-panel">
                  <div className="mb-1 text-[13px] font-semibold">子 Agent（subagents）</div>
                  <div className="flex flex-col gap-1" data-testid="subagent-list">
                    {subagents.map((sub) => (
                      <div key={sub.id} className="rounded-md border border-[var(--line)] p-2 text-[13px]" data-testid={`subagent-item-${sub.name}`}>
                        <div className="flex items-center gap-2">
                          <span className={`inline-block h-2 w-2 rounded-full ${sub.status === 'running' ? 'bg-amber-400' : sub.status === 'error' ? 'bg-rose-500' : 'bg-emerald-500'}`} />
                          <span className="font-mono font-medium">{sub.name}</span>
                          {sub.parent_node ? <span className="text-[12px] text-[var(--muted)]">parent={sub.parent_node}</span> : null}
                          {sub.ns ? <span className="text-[12px] text-[var(--muted)]">ns={sub.ns}</span> : null}
                          <span className="ml-auto text-[12px] text-[var(--muted)]">{sub.status}</span>
                        </div>
                        {sub.text || sub.output ? <div className="mt-1 whitespace-pre-wrap text-[12px] text-[var(--ink-2)]">{sub.output || sub.text}</div> : null}
                        {sub.error ? <div className="mt-1 text-[12px] text-rose-600">{sub.error}</div> : null}
                      </div>
                    ))}
                    {!subagents.length ? <span className="text-[13px] text-[var(--muted)]">暂无子 Agent 事件</span> : null}
                  </div>
                </div>
                <div data-testid="todo-panel">
                  <div className="mb-1 text-[13px] font-semibold">任务规划（todos）</div>
                  <div className="flex flex-col gap-1 text-[13px]" data-testid="todo-list">
                    {todos.map((todo, i) => (
                      <div key={todo.id ?? i} className="flex items-center gap-2">
                        <span className={`inline-block h-2 w-2 rounded-full ${todo.status === 'completed' ? 'bg-emerald-500' : todo.status === 'in_progress' ? 'bg-amber-400' : 'bg-slate-300'}`} />
                        <span>{String(todo.content ?? todo.title ?? '')}</span>
                        <span className="ml-auto text-[12px] text-[var(--muted)]">{String(todo.status ?? '')}</span>
                      </div>
                    ))}
                    {!todos.length ? <span className="text-[13px] text-[var(--muted)]">暂无 todo 更新</span> : null}
                  </div>
                </div>
              </div>
            ) : null}
          </div>
        </section>
      </div>
    </div>
  )
}
