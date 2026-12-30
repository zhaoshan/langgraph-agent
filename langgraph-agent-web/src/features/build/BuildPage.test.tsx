import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it } from 'vitest'

import { installFetch } from '../../test/mockApi'
import type { AgentSpecDoc } from '../../shared/api/types'
import BuildPage from './BuildPage'
import { useBuildStore } from './buildStore'

const AGENT_ID = 'agt_test'

const baseSpec: AgentSpecDoc = {
  schema_version: '1.0',
  agent: { id: AGENT_ID, name: '测试 Agent', description: '描述', default_language: 'zh-CN', tags: ['a'] },
  models: { default: { provider: 'openai', name: 'gpt-4.1-mini', temperature: 0.2, max_tokens: 2048 } },
  prompts: { p1: { name: '提示词1', template: '你好 {{name}}' } },
  state: { channels: [{ name: 'messages', type: 'messages', reducer: 'add_messages' }] },
  graph: {
    entry: 'start_node',
    nodes: [{ id: 'start_node', type: 'template', title: '开始', template: 'hi' }],
    edges: [],
  },
  tools: [],
  runtime: { recursion_limit: 25, run_timeout_seconds: 120 },
}

const detail = {
  agent_id: AGENT_ID,
  name: '测试 Agent',
  description: '描述',
  tags: ['a'],
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
  published_version: null,
  draft_spec_hash: 'hash1',
  published: null,
  draft: { version: 'draft', spec_hash: 'hash1', updated_at: '2026-01-01T00:00:00Z' },
  has_unpublished_changes: false,
  published_spec_hash: null,
}

function renderPage() {
  return render(
    <MemoryRouter initialEntries={[`/agents/${AGENT_ID}/build`]}>
      <Routes>
        <Route path="/agents/:agentId/build" element={<BuildPage />} />
      </Routes>
    </MemoryRouter>,
  )
}

describe('BuildPage 工作台', () => {
  beforeEach(() => {
    useBuildStore.getState().reset()
  })

  it('AC-P2-01/02: 加载草稿、编辑即草稿、保存带 base_spec_hash、校验展示 findings', async () => {
    const { calls } = installFetch([
      { method: 'GET', match: `/agents/${AGENT_ID}/spec`, handler: () => ({ body: { agent_id: AGENT_ID, version: 'draft', status: 'draft', spec: structuredClone(baseSpec), spec_hash: 'hash1', updated_at: 't' } }) },
      { method: 'GET', match: `/agents/${AGENT_ID}`, handler: () => ({ body: detail }) },
      { method: 'PUT', match: `/agents/${AGENT_ID}/spec`, handler: () => ({ body: { spec_hash: 'hash2', updated_at: 't2' } }) },
      { method: 'POST', match: `/agents/${AGENT_ID}/spec/validate`, handler: () => ({ body: { ok: false, errors: [{ severity: 'error', code: 'ENTRY_NOT_FOUND', path: 'graph.entry', message: 'entry 不存在' }], warnings: [], findings: [{ severity: 'error', code: 'ENTRY_NOT_FOUND', path: 'graph.entry', message: 'entry 不存在' }] } }) },
    ])
    renderPage()
    const nameInput = (await screen.findByTestId('agent-name')) as HTMLInputElement
    await waitFor(() => expect(nameInput.value).toBe('测试 Agent'))

    fireEvent.change(nameInput, { target: { value: '改名 Agent' } })
    expect(screen.getByTestId('unpublished-badge')).toBeInTheDocument()

    fireEvent.click(screen.getByText('保存草稿'))
    await waitFor(() => expect(screen.getByTestId('build-message')).toHaveTextContent('草稿已保存'))
    const put = calls.find((c) => c.method === 'PUT')
    expect(put?.body).toMatchObject({ base_spec_hash: 'hash1' })
    const putBody = put?.body as { spec: AgentSpecDoc; base_spec_hash?: string } | undefined
    expect(putBody?.spec.agent?.name).toBe('改名 Agent')

    fireEvent.click(screen.getByText('校验'))
    await waitFor(() => expect(screen.getByTestId('findings-panel')).toHaveTextContent('ENTRY_NOT_FOUND'))
  })

  it('AC-P2-05: 可切换图/状态/规则/工具模块并展示节点', async () => {
    installFetch([
      { method: 'GET', match: `/agents/${AGENT_ID}/spec`, handler: () => ({ body: { agent_id: AGENT_ID, version: 'draft', status: 'draft', spec: structuredClone(baseSpec), spec_hash: 'hash1', updated_at: 't' } }) },
      { method: 'GET', match: `/agents/${AGENT_ID}`, handler: () => ({ body: detail }) },
    ])
    renderPage()
    await screen.findByTestId('agent-name')
    fireEvent.click(screen.getByTestId('module-graph'))
    await waitFor(() => expect(screen.getByText('节点')).toBeInTheDocument())
    expect(screen.getAllByText(/开始/).length).toBeGreaterThan(0)
    fireEvent.click(screen.getByTestId('module-state'))
    expect(screen.getByText('状态通道（State Channels）')).toBeInTheDocument()
    fireEvent.click(screen.getByTestId('module-tools'))
    expect(screen.getByText('工具')).toBeInTheDocument()
  })
})
