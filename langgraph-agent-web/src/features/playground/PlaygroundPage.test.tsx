import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { installFetch } from '../../test/mockApi'
import type { SSEEnvelope } from '../../shared/api/sse'
import PlaygroundPage from './PlaygroundPage'

const streamMock = vi.fn()

vi.mock('../../shared/api/sse', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../../shared/api/sse')>()
  return {
    ...actual,
    streamSSE: (path: string, body: unknown, onEvent: (e: SSEEnvelope) => void, options?: unknown) =>
      streamMock(path, body, onEvent, options),
  }
})

const AGENT_ID = 'agt_pg'
let seq = 0
function ev(runId: string, threadId: string, type: string, data: Record<string, unknown>): SSEEnvelope {
  seq += 1
  return { seq, ts: '2026-01-01T00:00:00Z', run_id: runId, thread_id: threadId, type, data }
}

function renderPage() {
  return render(
    <MemoryRouter initialEntries={[`/agents/${AGENT_ID}/playground`]}>
      <Routes>
        <Route path="/agents/:agentId/playground" element={<PlaygroundPage />} />
      </Routes>
    </MemoryRouter>,
  )
}

const detail = {
  agent_id: AGENT_ID, name: '试跑Agent', description: '', tags: [], created_at: 't', updated_at: 't',
  published_version: '1.0.0', draft_spec_hash: 'h1',
  published: { agent_id: AGENT_ID, version: '1.0.0', spec_id: 's1', published_at: 't' },
  draft: { version: 'draft', spec_hash: 'h1', updated_at: 't' },
  has_unpublished_changes: false, published_spec_hash: 'h1',
}

function setupFetch(extra: Parameters<typeof installFetch>[0] = []) {
  return installFetch([
    ...extra,
    { method: 'GET', match: `/agents/${AGENT_ID}`, handler: () => ({ body: detail }) },
    { method: 'GET', match: /\/threads\?agent_id=agt_pg$/, handler: () => ({ body: { threads: [{ session_id: 'ses_1', thread_id: 'thr_1', agent_id: AGENT_ID, agent_version: 'draft', mode: 'draft', source: 'manual', status: 'active', created_at: '2026-01-01T03:00:00Z' }] } }) },
    { method: 'POST', match: '/api/v1/threads', handler: () => ({ status: 201, body: { session_id: 'ses_1', thread_id: 'thr_1', agent_id: AGENT_ID, agent_version: 'draft', mode: 'draft', source: 'manual', status: 'active', created_at: 't' } }) },
    { method: 'GET', match: '/threads/thr_1/state', handler: () => ({ body: { thread_id: 'thr_1', checkpoint_id: 'cp-1', values: { intent: 'knowledge', messages: [] }, next: [], interrupts: [] } }) },
    { method: 'GET', match: '/threads/thr_1/history', handler: () => ({ body: { history: [{ thread_id: 'thr_1', checkpoint_id: 'cp-1', values: {}, next: ['intent_router'], interrupts: [], metadata: { step: 1 } }] } }) },
  ])
}

describe('PlaygroundPage 试跑', () => {
  beforeEach(() => {
    seq = 0
    streamMock.mockReset()
  })

  it('AC-P2-05/06: 流式对话展示 delta/时间线/状态，并在 interrupt 表单提交恢复', async () => {
    setupFetch()
    streamMock.mockImplementation(async (path: string, body: unknown, onEvent: (e: SSEEnvelope) => void) => {
      if (path.includes('/resume')) {
        onEvent(ev('run_2', 'thr_1', 'run.created', { status: 'pending' }))
        onEvent(ev('run_2', 'thr_1', 'message.delta', { role: 'assistant', delta: 'approved-and-done' }))
        onEvent(ev('run_2', 'thr_1', 'run.completed', { status: 'success', output: { messages: [{ role: 'assistant', content: 'approved-and-done' }] }, trace: { run_id: 'run_2' } }))
        return
      }
      const text = (body as { input?: { messages?: Array<{ content?: string }> } })?.input?.messages?.[0]?.content ?? ''
      if (text.includes('账户')) {
        onEvent(ev('run_1', 'thr_1', 'run.created', { status: 'pending' }))
        onEvent(ev('run_1', 'thr_1', 'node.start', { node: 'approval' }))
        onEvent(ev('run_1', 'thr_1', 'interrupt.requested', { interrupt_id: 'int-1', value: { kind: 'approve', prompt: '是否批准执行该操作？' }, response_schema: { type: 'object', required: ['approved'], properties: { approved: { type: 'boolean' }, note: { type: 'string' } } } }))
        onEvent(ev('run_1', 'thr_1', 'run.status', { status: 'interrupted' }))
        return
      }
      onEvent(ev('run_1', 'thr_1', 'run.created', { status: 'pending' }))
      onEvent(ev('run_1', 'thr_1', 'node.start', { node: 'intent_router' }))
      onEvent(ev('run_1', 'thr_1', 'message.delta', { role: 'assistant', delta: 'echo:你好' }))
      onEvent(ev('run_1', 'thr_1', 'state.update', { node: 'intent_router', update: { intent: 'knowledge' } }))
      onEvent(ev('run_1', 'thr_1', 'node.end', { node: 'intent_router', status: 'ok' }))
      onEvent(ev('run_1', 'thr_1', 'run.completed', { status: 'success', output: { messages: [{ role: 'assistant', content: 'echo:你好' }] }, trace: { run_id: 'run_1', token_usage: { total_tokens: 3 } } }))
    })
    renderPage()
    await waitFor(() => expect(screen.getByText(/thread=thr_1/)).toBeInTheDocument())

    fireEvent.change(screen.getByTestId('chat-input'), { target: { value: '你好' } })
    fireEvent.click(screen.getByTestId('chat-send'))
    await waitFor(() => expect(screen.getByTestId('chat-messages')).toHaveTextContent('echo:你好'))
    expect(screen.getByTestId('timeline')).toHaveTextContent('intent_router')
    fireEvent.click(screen.getByTestId('pg-tab-state'))
    await waitFor(() => expect(screen.getByTestId('state-json')).toHaveTextContent('intent'))
    fireEvent.click(screen.getByTestId('pg-tab-trace'))
    expect(screen.getByTestId('trace-json')).toHaveTextContent('run_1')

    // interrupt 表单 → resume
    fireEvent.change(screen.getByTestId('chat-input'), { target: { value: '查询账户余额' } })
    fireEvent.click(screen.getByTestId('chat-send'))
    await waitFor(() => expect(screen.getByTestId('interrupt-form')).toHaveTextContent('是否批准执行该操作？'))
    fireEvent.click(screen.getByTestId('interrupt-approved'))
    fireEvent.click(screen.getByTestId('interrupt-submit'))
    await waitFor(() => expect(screen.getByTestId('chat-messages')).toHaveTextContent('approved-and-done'))
    const resumeCall = streamMock.mock.calls.find((c) => String(c[0]).includes('/resume'))
    expect(resumeCall).toBeTruthy()
    expect(resumeCall?.[1]).toMatchObject({ resume: { approved: true } })
  })

  it('AC-P2-07: 从 checkpoint 分叉并继续运行', async () => {
    setupFetch([
      { method: 'POST', match: '/threads/thr_1/fork', handler: () => ({ body: { thread_id: 'thr_1', checkpoint_id: 'cp-1', values: {}, next: ['intent_router'], interrupts: [], metadata: {} } }) },
    ])
    streamMock.mockImplementation(async (_path: string, _body: unknown, onEvent: (e: SSEEnvelope) => void) => {
      onEvent(ev('run_fork', 'thr_1', 'run.completed', { status: 'success', output: { messages: [{ role: 'assistant', content: 'forked-run' }] } }))
    })
    renderPage()
    fireEvent.click(screen.getByTestId('pg-tab-history'))
    await waitFor(() => expect(screen.getByTestId('history-list')).toHaveTextContent('cp-1'))
    fireEvent.click(screen.getByTestId('fork-select-0'))
    fireEvent.click(screen.getByTestId('fork-submit'))
    await waitFor(() => expect(streamMock).toHaveBeenCalled())
    const call = streamMock.mock.calls[0]
    expect(String(call[0])).toContain('/threads/thr_1/runs')
    expect(call[1]).toMatchObject({ input: null })
  })
})


describe('PlaygroundPage Deep Agent 事件', () => {
  beforeEach(() => {
    seq = 0
    streamMock.mockReset()
  })

  it('AC-P3E-03: 展示 subagent.start/delta/end 与 todo.updated 事件', async () => {
    setupFetch()
    streamMock.mockImplementation(async (_path: string, _body: unknown, onEvent: (e: SSEEnvelope) => void) => {
      onEvent(ev('run_da', 'thr_1', 'run.created', { status: 'pending' }))
      onEvent(ev('run_da', 'thr_1', 'subagent.start', { parent_node: 'research', subagent: 'web_researcher', ns: 'research:task' }))
      onEvent(ev('run_da', 'thr_1', 'subagent.delta', { parent_node: 'research', subagent: 'web_researcher', delta: '检索公开资料中…' }))
      onEvent(ev('run_da', 'thr_1', 'custom', { type: 'todo.updated', todos: [{ id: '1', content: '检索资料', status: 'completed' }, { id: '2', content: '撰写报告', status: 'in_progress' }] }))
      onEvent(ev('run_da', 'thr_1', 'subagent.end', { parent_node: 'research', subagent: 'web_researcher', status: 'done', output: '已返回来源摘要' }))
      onEvent(ev('run_da', 'thr_1', 'run.completed', { status: 'success', output: { messages: [{ role: 'assistant', content: 'done' }] } }))
    })
    renderPage()
    await waitFor(() => expect(screen.getByText(/thread=thr_1/)).toBeInTheDocument())
    fireEvent.change(screen.getByTestId('chat-input'), { target: { value: '启动 deep agent' } })
    fireEvent.click(screen.getByTestId('chat-send'))
    fireEvent.click(screen.getByTestId('pg-tab-agents'))
    await waitFor(() => expect(screen.getByTestId('subagent-list')).toHaveTextContent('web_researcher'))
    expect(screen.getByTestId('subagent-list')).toHaveTextContent('已返回来源摘要')
    expect(screen.getByTestId('subagent-list')).toHaveTextContent('ns=research:task')
    await waitFor(() => expect(screen.getByTestId('todo-list')).toHaveTextContent('撰写报告'))
    expect(screen.getByTestId('todo-list')).toHaveTextContent('in_progress')
  })
})

describe('PlaygroundPage 历史会话与检查器布局', () => {
  beforeEach(() => {
    seq = 0
    streamMock.mockReset()
  })

  it('AC-FE-16: 左侧展示当前 Agent 历史会话，点击切换并加载消息；右侧检查器缩窄', async () => {
    setupFetch([
      {
        method: 'GET',
        match: /\/threads\?agent_id=agt_pg$/,
        handler: () => ({
          body: {
            threads: [
              { session_id: 'ses_old', thread_id: 'thr_old', agent_id: AGENT_ID, agent_version: '1.0.0', mode: 'published', source: 'manual', status: 'active', created_at: '2026-01-01T02:00:00Z' },
              { session_id: 'ses_1', thread_id: 'thr_1', agent_id: AGENT_ID, agent_version: 'draft', mode: 'draft', source: 'manual', status: 'active', created_at: '2026-01-01T03:00:00Z' },
            ],
          },
        }),
      },
      { method: 'GET', match: '/threads/thr_old/messages', handler: () => ({ body: { thread_id: 'thr_old', messages: [{ role: 'user', content: '旧会话问题' }, { role: 'assistant', content: '旧会话回答' }] } }) },
      { method: 'GET', match: '/threads/thr_old/state', handler: () => ({ body: { thread_id: 'thr_old', checkpoint_id: 'cp-old', values: { intent: 'account' }, next: [], interrupts: [] } }) },
      { method: 'GET', match: '/threads/thr_old/history', handler: () => ({ body: { history: [] } }) },
    ])
    renderPage()
    await waitFor(() => expect(screen.getByTestId('playground-sessions')).toHaveTextContent('thr_old'))
    expect(screen.getByTestId('playground-sessions')).toHaveTextContent('thr_1')
    expect(screen.getByTestId('playground-inspector').className).toContain('lg:w-[480px]')

    fireEvent.click(screen.getByTestId('session-item-thr_old'))
    await waitFor(() => expect(screen.getByTestId('chat-messages')).toHaveTextContent('旧会话回答'))
    expect(screen.getByTestId('chat-messages')).toHaveTextContent('旧会话问题')
    expect(screen.getByText(/thread=thr_old/)).toBeInTheDocument()
    expect(screen.getByTestId('session-item-thr_old')).toHaveAttribute('aria-current', 'true')
  })
})
