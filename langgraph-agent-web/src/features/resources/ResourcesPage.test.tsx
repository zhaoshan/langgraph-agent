// AC-FE-01/AC-FE-02：资源中心 3 栏布局、预置资源、新建/详情分离与平台工具版本展示
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'

import { installFetch } from '../../test/mockApi'
import ResourcesPage from './ResourcesPage'

function renderAt(url = '/resources') {
  return render(
    <MemoryRouter initialEntries={[url]}>
      <ResourcesPage />
    </MemoryRouter>,
  )
}

describe('ResourcesPage 资源中心', () => {
  it('AC-FE-01: 工具页展示系统预置目录、平台工具详情与版本；新建表单与详情分离', async () => {
    const calls: Array<{ method: string; url: string; body: unknown }> = []
    installFetch([
      {
        method: 'GET',
        match: '/tools/builtin',
        handler: () => ({
          body: {
            tools: [
              { id: 'current_time', name: '当前时间', description: '返回当前时间', type: 'builtin', config: { builtin: 'current_time' }, input_schema: {} },
              { id: 'echo', name: 'Echo', description: '回显', type: 'builtin', config: { builtin: 'echo' }, input_schema: {} },
            ],
          },
        }),
      },
      {
        method: 'GET',
        match: /\/tools\/[^/]+\/versions$/,
        handler: () => ({ body: { tool_id: 'echo_tool', versions: [{ tool_id: 'echo_tool', version: 2, name: 'Echo', description: '', type: 'http', created_at: 't2' }, { tool_id: 'echo_tool', version: 1, name: 'Echo', description: '', type: 'http', created_at: 't1' }] } }),
      },
      {
        method: 'GET',
        match: '/tools',
        handler: () => ({
          body: {
            tools: [
              { id: 'echo_tool', name: 'Echo', description: '业务接口', type: 'http', config: { url: 'https://api.example.com/echo' }, input_schema: { type: 'object' }, enabled: true, version: 2, status: 'active', timeout_seconds: 5, consequential: true, approval_required: true },
            ],
          },
        }),
      },
      {
        method: 'POST',
        match: '/tools',
        handler: (url, init) => {
          const body = JSON.parse(String(init?.body ?? '{}'))
          calls.push({ method: 'POST', url, body })
          return { status: 201, body: { id: body.id, name: body.name, type: body.type, config: body.config, input_schema: body.input_schema, enabled: true, version: 1, status: 'active' } }
        },
      },
    ])
    renderAt('/resources?category=tools')
    // 空态直接展示系统预置资源，不一进来就是空白
    await waitFor(() => expect(screen.getByTestId('builtin-tools-list')).toHaveTextContent('current_time'))
    expect(screen.getByTestId('builtin-tools-list')).toHaveTextContent('echo')
    expect(screen.getByTestId('tool-item-echo_tool')).toHaveTextContent('v2')

    // 选择资源 → 右侧进入详情视图（含版本历史）
    fireEvent.click(screen.getByTestId('tool-item-echo_tool'))
    await waitFor(() => expect(screen.getByTestId('tool-detail')).toHaveTextContent('https://api.example.com/echo'))
    await waitFor(() => expect(screen.getByTestId('tool-versions')).toHaveTextContent('v2'))
    expect(screen.queryByTestId('tool-form')).not.toBeInTheDocument()

    // 新建平台工具 → 右侧切换为独立创建表单，模板预填 config，不混在详情里
    fireEvent.click(screen.getByTestId('tool-new'))
    expect(await screen.findByTestId('tool-form')).toBeInTheDocument()
    expect(screen.getByTestId('tool-form-type-label')).toHaveTextContent('HTTP 工具')
    expect(screen.queryByTestId('tool-form-builtin')).not.toBeInTheDocument()
    expect(screen.getByTestId('tool-form-method')).toHaveValue('GET')
    expect(screen.getByTestId('tool-form-url')).toHaveValue('https://api.example.com/items/{id}')
    fireEvent.change(screen.getByTestId('tool-form-id'), { target: { value: 'crm_query' } })
    fireEvent.change(screen.getByTestId('tool-form-method'), { target: { value: 'POST' } })
    fireEvent.change(screen.getByTestId('tool-form-url'), { target: { value: 'https://api.example.com/crm/{id}' } })
    const nameInputs = screen.getAllByPlaceholderText('CRM 客户查询')
    fireEvent.change(nameInputs[0], { target: { value: 'CRM 查询' } })
    fireEvent.click(screen.getByTestId('tool-save'))
    await waitFor(() => {
      const post = calls.find((c) => c.method === 'POST' && c.url.endsWith('/tools'))
      expect(post?.body).toMatchObject({ id: 'crm_query', type: 'http', config: { method: 'POST', url: 'https://api.example.com/crm/{id}' } })
    })
  })

  it('AC-FE-02: 知识库提供预置模板、文档导入与检索测试；Memory 页可查询详情', async () => {
    const calls: Array<{ method: string; url: string; body: unknown }> = []
    let collections: Array<Record<string, unknown>> = []
    let docs: Array<Record<string, unknown>> = []
    let docSeq = 0
    installFetch([
      {
        method: 'POST',
        match: /\/knowledge\/collections\/kcol_1\/documents$/,
        handler: (_url, init) => {
          const body = JSON.parse(String(init?.body ?? '{}')) as { title: string; content: string }
          calls.push({ method: 'POST', url: 'docs', body })
          docSeq += 1
          const doc = { document_id: `kdoc_${docSeq}`, collection_id: 'kcol_1', title: body.title, content: body.content, chunk_count: 1 }
          docs = [...docs, doc]
          return { status: 201, body: doc }
        },
      },
      { method: 'GET', match: /\/knowledge\/collections\/kcol_1\/documents$/, handler: () => ({ body: { documents: docs } }) },
      {
        method: 'GET',
        match: /\/knowledge\/documents\/kdoc_1\/chunks$/,
        handler: () => ({
          body: {
            document_id: 'kdoc_1',
            total: 2,
            chunks: [
              { chunk_id: 'kchk_1', document_id: 'kdoc_1', collection_id: 'kcol_1', chunk_index: 0, content: '提前结清办理流程' },
              { chunk_id: 'kchk_2', document_id: 'kdoc_1', collection_id: 'kcol_1', chunk_index: 1, content: '示例文档切片第二段' },
            ],
          },
        }),
      },
      {
        method: 'POST',
        match: /\/knowledge\/collections\/kcol_1\/search$/,
        handler: () => ({ body: { results: [{ chunk_id: 'c1', document_id: 'kdoc_1', content: '提前结清办理流程', source: '提前结清指南', score: 0.9 }], total: 1 } }),
      },
      { method: 'GET', match: '/knowledge/collections', handler: () => ({ body: { collections } }) },
      {
        method: 'POST',
        match: '/knowledge/collections',
        handler: (_url, init) => {
          const body = JSON.parse(String(init?.body ?? '{}')) as { name: string; description?: string }
          calls.push({ method: 'POST', url: 'collections', body })
          const col = { collection_id: 'kcol_1', name: body.name, description: body.description ?? '', document_count: 0 }
          collections = [col]
          return { status: 201, body: col }
        },
      },
      {
        method: 'GET',
        match: '/memory/items',
        handler: () => ({ body: { namespace: ['user', 'u1'], items: [{ namespace: ['user', 'u1'], key: 'profile', value: { name: '张三' }, score: 0.8 }] } }),
      },
    ])
    const { unmount } = renderAt('/resources?category=knowledge')
    // 空知识库展示预置模板卡片，一键创建并导入示例文档
    expect(await screen.findByText('帮助中心知识库')).toBeInTheDocument()
    fireEvent.click(screen.getByText('帮助中心知识库'))
    await waitFor(() => expect(calls.some((c) => c.url === 'collections')).toBe(true))
    await waitFor(() => expect(screen.getByTestId('knowledge-documents')).toHaveTextContent('提前结清指南'))
    // 文档详情：原文 + chunk 切分展示，整体左对齐
    await waitFor(() => expect(screen.getByTestId('knowledge-document-chunks')).toHaveTextContent('提前结清办理流程'))
    expect(screen.getByTestId('knowledge-document-content')).toHaveTextContent('提前结清办理流程')
    expect(screen.getByTestId('knowledge-document-chunks')).toHaveTextContent('示例文档切片第二段')
    expect(screen.getByTestId('knowledge-detail').className).toContain('self-start')
    // 检索测试位于可收起的侧边抽屉
    expect(screen.queryByTestId('knowledge-search-drawer')).not.toBeInTheDocument()
    fireEvent.click(screen.getByTestId('knowledge-search-toggle'))
    expect(await screen.findByTestId('knowledge-search-drawer')).toBeInTheDocument()
    fireEvent.change(screen.getByTestId('knowledge-query'), { target: { value: '提前结清' } })
    fireEvent.click(screen.getByTestId('knowledge-search'))
    await waitFor(() => expect(screen.getByTestId('knowledge-search-results')).toHaveTextContent('提前结清办理流程'))
    fireEvent.click(screen.getByTestId('knowledge-search-close'))
    await waitFor(() => expect(screen.queryByTestId('knowledge-search-drawer')).not.toBeInTheDocument())
    unmount()

    // Memory 浏览器：自动查询并展示详情
    renderAt('/resources?category=memory')
    await waitFor(() => expect(screen.getByTestId('memory-list')).toHaveTextContent('profile'))
    await waitFor(() => expect(screen.getByTestId('memory-detail')).toHaveTextContent('张三'))
  })
})

describe('ResourcesPage 从 Agent 返回与移动端分类', () => {
  it('AC-FE-03: 从 Agent 进入资源中心时展示返回 Agent 入口与移动端分类 tabs', async () => {
    installFetch([
      { method: 'GET', match: '/tools/builtin', handler: () => ({ body: { tools: [] } }) },
      { method: 'GET', match: '/tools', handler: () => ({ body: { tools: [] } }) },
    ])
    renderAt('/resources?category=tools&from=agent:agt_x')
    await waitFor(() => expect(screen.getByTestId('resource-back-agent')).toBeInTheDocument())
    expect(screen.getByTestId('resource-back-agent')).toHaveAttribute('href', '/agents/agt_x')
    expect(screen.getByTestId('resource-category-mobile')).toBeInTheDocument()
    expect(screen.getByTestId('mobile-resource-cat-knowledge')).toHaveAttribute('href', '/resources?category=knowledge&from=agent%3Aagt_x')
  })
})

describe('ResourcesPage 三栏主从布局（工具 / MCP / 技能）', () => {
  it('AC-FE-14: 工具页左侧分组展示系统预置与平台工具，可搜索，右侧展示所选工具详情且左对齐', async () => {
    const builtins = [
      { id: 'current_time', name: '当前时间', description: '返回当前时间', type: 'builtin', config: { builtin: 'current_time' }, input_schema: {} },
      { id: 'echo', name: 'Echo', description: '回显输入', type: 'builtin', config: { builtin: 'echo' }, input_schema: { type: 'object' } },
    ]
    const tools = [
      { id: 'echo_tool', name: 'Echo 平台工具', description: '业务回显', type: 'http', config: { url: 'https://api.example.com/echo' }, input_schema: { type: 'object' }, enabled: true, version: 2, status: 'active' },
      { id: 'crm_query', name: 'CRM 查询', description: '查询客户', type: 'http', config: { url: 'https://api.example.com/crm' }, input_schema: { type: 'object' }, enabled: true, version: 1, status: 'active' },
    ]
    installFetch([
      { method: 'GET', match: '/tools/builtin', handler: () => ({ body: { tools: builtins } }) },
      { method: 'GET', match: /\/tools\/[^/]+\/versions$/, handler: () => ({ body: { tool_id: 'echo_tool', versions: [] } }) },
      { method: 'GET', match: '/tools', handler: () => ({ body: { tools } }) },
    ])
    renderAt('/resources?category=tools')
    await waitFor(() => expect(screen.getByTestId('builtin-tools-list')).toHaveTextContent('current_time'))
    expect(screen.getByTestId('tool-group-builtin')).toBeInTheDocument()
    expect(screen.getByTestId('tool-group-platform')).toBeInTheDocument()
    expect(screen.getByTestId('platform-tools-list')).toHaveTextContent('echo_tool')
    // 新建按钮位于左侧列表上方
    expect(screen.getByTestId('tool-new')).toBeInTheDocument()

    fireEvent.click(screen.getByTestId('builtin-tool-item-current_time'))
    await waitFor(() => expect(screen.getByTestId('builtin-tool-detail')).toHaveTextContent('当前时间'))
    expect(screen.getByTestId('builtin-tool-detail')).toHaveTextContent('"builtin": "current_time"')
    expect(screen.getByTestId('builtin-tool-detail').className).toContain('self-start')
    expect(screen.queryByTestId('tool-detail')).not.toBeInTheDocument()

    fireEvent.change(screen.getByTestId('resource-list-search'), { target: { value: 'echo' } })
    await waitFor(() => expect(screen.queryByTestId('builtin-tool-item-current_time')).not.toBeInTheDocument())
    expect(screen.getByTestId('builtin-tool-item-echo')).toBeInTheDocument()
    expect(screen.getByTestId('tool-item-echo_tool')).toBeInTheDocument()
    expect(screen.queryByTestId('tool-item-crm_query')).not.toBeInTheDocument()
  })

  it('AC-FE-15: MCP 与技能页左侧列表可搜索、右侧左对齐展示详情', async () => {
    installFetch([
      {
        method: 'GET',
        match: '/mcp-servers',
        handler: () => ({
          body: {
            mcp_servers: [
              { id: 'mcp_demo', name: '搜索 MCP', description: '远程搜索服务', transport: 'http', url: 'https://mcp.example.com/mcp', command: '', args: [], auth_ref: 'env:MCP_TOKEN', tools_allowlist: ['search'], enabled: true },
            ],
          },
        }),
      },
      {
        method: 'GET',
        match: '/skills',
        handler: () => ({
          body: {
            skills: [
              { id: 'summarize', name: '摘要技能', description: '总结输入', mode: 'llm', prompt: '请总结：{{input}}', script: '', enabled: true },
            ],
          },
        }),
      },
    ])
    const { unmount } = renderAt('/resources?category=mcp')
    await waitFor(() => expect(screen.getByTestId('mcp-item-mcp_demo')).toBeInTheDocument())
    fireEvent.click(screen.getByTestId('mcp-item-mcp_demo'))
    await waitFor(() => expect(screen.getByTestId('mcp-detail')).toHaveTextContent('https://mcp.example.com/mcp'))
    expect(screen.getByTestId('mcp-detail').className).toContain('self-start')
    fireEvent.change(screen.getByTestId('resource-list-search'), { target: { value: '不存在的服务' } })
    expect(screen.getByText('无匹配 MCP 服务器')).toBeInTheDocument()
    unmount()

    renderAt('/resources?category=skills')
    await waitFor(() => expect(screen.getByTestId('skill-item-summarize')).toBeInTheDocument())
    fireEvent.click(screen.getByTestId('skill-item-summarize'))
    await waitFor(() => expect(screen.getByTestId('skill-detail')).toHaveTextContent('请总结：{{input}}'))
    expect(screen.getByTestId('skill-detail').className).toContain('self-start')
  })
})
