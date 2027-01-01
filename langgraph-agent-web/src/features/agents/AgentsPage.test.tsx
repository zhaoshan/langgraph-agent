// AC-FE-05/10/11/12/13：Agents 首页卡片网格、分页、筛选、模板/新建/JSON 导入弹窗
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { describe, expect, it } from 'vitest'

import { installFetch } from '../../test/mockApi'
import AgentsPage from './AgentsPage'

function LocationSpy() {
  const loc = useLocation()
  return <div data-testid="agents-location">{loc.pathname}{loc.search}</div>
}

function renderPage(initialUrl = '/') {
  return render(
    <MemoryRouter initialEntries={[initialUrl]}>
      <Routes>
        <Route path="/" element={<><AgentsPage /><LocationSpy /></>} />
        <Route path="/agents/:agentId/build" element={<div data-testid="build-page">build</div>} />
      </Routes>
    </MemoryRouter>,
  )
}

const TEMPLATE = {
  id: 'tool_assistant',
  name: '工具调用助手',
  description: '演示工具循环',
  tags: ['template'],
  spec: {
    schema_version: '1.0',
    agent: { name: '工具调用助手' },
    models: { default: { provider: 'deepseek', name: 'deepseek-flash' } },
    prompts: {},
    state: { channels: [] },
    graph: { entry: 'a', nodes: [{ id: 'a', type: 'agent', title: '助手' }], edges: [] },
    tools: [],
    runtime: {},
  },
}

const AGENTS = [
  { agent_id: 'agt_a', name: 'Alpha 客服', description: '售后', tags: [], created_at: 't', updated_at: 't', published_version: '1.0.0', draft_spec_hash: 'h' },
  { agent_id: 'agt_b', name: 'Beta 助手', description: '售前', tags: [], created_at: 't', updated_at: 't', published_version: null, draft_spec_hash: 'h' },
]

describe('AgentsPage 模板库（弹窗）', () => {
  it('AC-FE-05: 点击「从模板创建」弹窗展示预置模板并创建 Agent 后进入构建工作台', async () => {
    const { calls } = installFetch([
      { method: 'GET', match: '/agent-templates', handler: () => ({ body: { templates: [TEMPLATE] } }) },
      { method: 'GET', match: '/agents', handler: () => ({ body: { agents: [] } }) },
      { method: 'POST', match: '/agents', handler: () => ({ status: 201, body: { agent_id: 'agt_tpl' } }) },
    ])
    renderPage()
    await waitFor(() => expect(screen.getByTestId('agents-empty')).toBeInTheDocument())
    fireEvent.click(screen.getByTestId('agents-open-templates'))
    expect(await screen.findByTestId('agent-templates')).toHaveTextContent('工具调用助手')
    fireEvent.click(screen.getByTestId('agent-template-tool_assistant'))
    await waitFor(() => expect(screen.getByTestId('build-page')).toBeInTheDocument())
    const post = calls.find((c) => c.method === 'POST' && c.url.endsWith('/agents'))
    expect(post?.body).toMatchObject({ name: '工具调用助手', description: '演示工具循环' })
    expect((post?.body as { spec?: { graph?: { entry?: string } } })?.spec?.graph?.entry).toBe('a')
  })
})

describe('AgentsPage 列表筛选与深链', () => {
  it('AC-FE-10: 列表支持搜索/状态筛选并写入 URL，无匹配可清除筛选', async () => {
    installFetch([
      { method: 'GET', match: '/agent-templates', handler: () => ({ body: { templates: [] } }) },
      { method: 'GET', match: '/agents', handler: () => ({ body: { agents: AGENTS } }) },
    ])
    sessionStorage.clear()
    renderPage('/?status=unpublished')
    await waitFor(() => expect(screen.getByTestId('agents-count')).toHaveTextContent('共 1 个 Agent'))
    expect(screen.getByText('Beta 助手')).toBeInTheDocument()
    expect(screen.queryByText('Alpha 客服')).not.toBeInTheDocument()
    expect(screen.getByTestId('agents-status-unpublished')).toHaveAttribute('aria-pressed', 'true')

    fireEvent.change(screen.getByTestId('agents-search'), { target: { value: 'alpha' } })
    await waitFor(() => expect(screen.getByTestId('agents-no-match')).toBeInTheDocument())
    expect(screen.getByTestId('agents-location')).toHaveTextContent('q=alpha')
    fireEvent.click(screen.getByText('清除筛选'))
    await waitFor(() => expect(screen.getByTestId('agents-count')).toHaveTextContent('共 2 个 Agent'))
    fireEvent.change(screen.getByTestId('agents-search'), { target: { value: 'alpha' } })
    await waitFor(() => expect(screen.queryByText('Beta 助手')).not.toBeInTheDocument())
    expect(screen.getByText('Alpha 客服')).toBeInTheDocument()
    expect(screen.getByTestId('agents-location')).toHaveTextContent('q=alpha')
  })
})

describe('AgentsPage 卡片网格与分页', () => {
  it('AC-FE-11: 卡片按页展示 12 个（桌面 4 列 × 3 行，紧凑高度），上一页/下一页/页码切换并写入 URL，筛选后回到第 1 页', async () => {
    const many = Array.from({ length: 26 }, (_, i) => ({
      agent_id: `agt_${i}`,
      name: `Agent ${i}`,
      description: `描述 ${i}`,
      tags: [],
      created_at: 't',
      updated_at: 't',
      published_version: i % 2 === 0 ? '1.0.0' : null,
      draft_spec_hash: 'h',
    }))
    installFetch([
      { method: 'GET', match: '/agents', handler: () => ({ body: { agents: many } }) },
    ])
    renderPage('/')
    await waitFor(() => expect(screen.getByTestId('agents-grid')).toBeInTheDocument())
    expect(screen.getByTestId('agent-card-agt_0')).toHaveClass('h-[184px]')
    expect(screen.queryByTestId('agent-card-agt_12')).not.toBeInTheDocument()
    expect(screen.getByTestId('agents-pagination')).toHaveTextContent('第 1 / 3 页')

    fireEvent.click(screen.getByTestId('agents-page-next'))
    await waitFor(() => expect(screen.getByTestId('agent-card-agt_12')).toBeInTheDocument())
    expect(screen.queryByTestId('agent-card-agt_0')).not.toBeInTheDocument()
    expect(screen.getByTestId('agents-location')).toHaveTextContent('page=2')
    expect(screen.getByTestId('agents-pagination')).toHaveTextContent('第 2 / 3 页')

    fireEvent.click(screen.getByTestId('agents-page-3'))
    await waitFor(() => expect(screen.getByTestId('agent-card-agt_24')).toBeInTheDocument())
    expect(screen.queryByTestId('agent-card-agt_12')).not.toBeInTheDocument()
    expect(screen.getByTestId('agents-pagination')).toHaveTextContent('第 3 / 3 页')
    expect(screen.getByTestId('agents-page-next')).toBeDisabled()

    fireEvent.click(screen.getByTestId('agents-status-published'))
    await waitFor(() => expect(screen.getByTestId('agents-pagination')).toHaveTextContent('第 1 / 2 页'))
    expect(screen.getByTestId('agents-location')).not.toHaveTextContent('page=3')
  })
})

describe('AgentsPage 新建与导入弹窗', () => {
  it('AC-FE-12: 点击「新建 Agent」弹出表单，填写后创建并进入构建页', async () => {
    const { calls } = installFetch([
      { method: 'GET', match: '/agents', handler: () => ({ body: { agents: AGENTS } }) },
      { method: 'POST', match: '/agents', handler: () => ({ status: 201, body: { agent_id: 'agt_new' } }) },
    ])
    renderPage('/')
    await waitFor(() => expect(screen.getByTestId('agents-grid')).toBeInTheDocument())
    // 列表页不再常驻创建表单
    expect(screen.queryByTestId('create-agent-form')).not.toBeInTheDocument()

    fireEvent.click(screen.getByTestId('agents-open-create'))
    expect(screen.getByTestId('create-agent-form')).toBeInTheDocument()
    expect(screen.getByTestId('create-agent-submit')).toBeDisabled()
    fireEvent.change(screen.getByTestId('create-agent-name'), { target: { value: '新助手' } })
    fireEvent.change(screen.getByTestId('create-agent-desc'), { target: { value: '处理售后问题' } })
    fireEvent.click(screen.getByTestId('create-agent-submit'))
    await waitFor(() => expect(screen.getByTestId('build-page')).toBeInTheDocument())
    const post = calls.find((c) => c.method === 'POST' && c.url.endsWith('/agents'))
    expect(post?.body).toMatchObject({ name: '新助手', description: '处理售后问题' })
  })

  it('AC-FE-13: 点击「导入 JSON」弹出表单，校验 JSON、预览摘要并导入创建', async () => {
    const { calls } = installFetch([
      { method: 'GET', match: '/agents', handler: () => ({ body: { agents: AGENTS } }) },
      { method: 'POST', match: '/agents', handler: () => ({ status: 201, body: { agent_id: 'agt_imp' } }) },
    ])
    renderPage('/')
    await waitFor(() => expect(screen.getByTestId('agents-grid')).toBeInTheDocument())
    expect(screen.queryByTestId('import-agent-form')).not.toBeInTheDocument()

    fireEvent.click(screen.getByTestId('agents-open-import'))
    fireEvent.change(screen.getByTestId('import-agent-json'), { target: { value: '{invalid' } })
    fireEvent.click(screen.getByTestId('import-agent-submit'))
    expect(await screen.findByRole('alert')).toHaveTextContent('JSON 格式无效')
    expect(calls.some((c) => c.method === 'POST')).toBe(false)

    fireEvent.change(screen.getByTestId('import-agent-json'), { target: { value: JSON.stringify(TEMPLATE.spec) } })
    expect(await screen.findByTestId('import-preview')).toHaveTextContent('节点')
    fireEvent.click(screen.getByTestId('import-agent-submit'))
    await waitFor(() => expect(screen.getByTestId('build-page')).toBeInTheDocument())
    const post = calls.find((c) => c.method === 'POST' && c.url.endsWith('/agents'))
    expect(post?.body).toMatchObject({ name: '工具调用助手' })
    expect((post?.body as { spec?: { graph?: { entry?: string } } })?.spec?.graph?.entry).toBe('a')
  })
})
