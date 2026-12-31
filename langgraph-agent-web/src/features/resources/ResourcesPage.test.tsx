// AC-P3E-02：资源管理页（工具注册表/知识库/MCP/技能/Memory）读写交互
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { installFetch } from '../../test/mockApi'
import ResourcesPage from './ResourcesPage'

describe('ResourcesPage 资源管理', () => {
  it('AC-P3E-02: 展示并操作工具/知识库/MCP/技能/Memory 管理页签', async () => {
    const { calls } = installFetch([
      { method: 'GET', match: '/tools', handler: () => ({ body: { tools: [{ id: 'echo_tool', name: 'Echo', description: '', type: 'builtin', config: { builtin: 'echo' }, input_schema: {}, enabled: true }] } }) },
      { method: 'POST', match: '/tools', handler: () => ({ status: 201, body: { id: 'new_tool' } }) },
      { method: 'GET', match: '/knowledge/collections/kcol_1/documents', handler: () => ({ body: { documents: [{ document_id: 'kdoc_1', collection_id: 'kcol_1', title: '指南', content: '提前结清', chunk_count: 1 }] } }) },
      { method: 'GET', match: '/knowledge/collections', handler: () => ({ body: { collections: [{ collection_id: 'kcol_1', name: '帮助中心', description: '' }] } }) },
      { method: 'POST', match: '/knowledge/collections/kcol_1/search', handler: () => ({ body: { results: [{ chunk_id: 'c1', document_id: 'kdoc_1', content: '提前结清办理流程', source: '指南', score: 0.9 }], total: 1 } }) },
      { method: 'GET', match: '/mcp-servers', handler: () => ({ body: { mcp_servers: [{ id: 'mcp_1', name: 'MCP', description: '', transport: 'http', url: 'https://mcp.example.com', command: '', auth_ref: '', tools_allowlist: [], enabled: true }] } }) },
      { method: 'GET', match: '/skills', handler: () => ({ body: { skills: [{ id: 'skl_1', name: '摘要', description: '', mode: 'llm', prompt: '总结', script: '', enabled: true }] } }) },
      { method: 'GET', match: '/memory/items', handler: () => ({ body: { namespace: ['user', 'u1'], items: [{ namespace: ['user', 'u1'], key: 'profile', value: { name: '张三' } }] } }) },
    ])
    render(<ResourcesPage />)
    expect(await screen.findByTestId('tools-registry-list')).toHaveTextContent('echo_tool')

    // 创建工具
    fireEvent.change(screen.getByPlaceholderText('my_tool'), { target: { value: 'new_tool' } })
    fireEvent.click(screen.getByTestId('tool-create'))
    await waitFor(() => expect(calls.some((c) => c.method === 'POST' && c.url.includes('/tools'))).toBe(true))

    // 知识库：文档、检索
    fireEvent.click(screen.getByTestId('res-tab-knowledge'))
    await waitFor(() => expect(screen.getByTestId('knowledge-documents')).toHaveTextContent('指南'))
    fireEvent.change(screen.getByTestId('knowledge-query'), { target: { value: '提前结清' } })
    fireEvent.click(screen.getByTestId('knowledge-search'))
    await waitFor(() => expect(screen.getByTestId('knowledge-search-results')).toHaveTextContent('提前结清办理流程'))

    // MCP / 技能
    fireEvent.click(screen.getByTestId('res-tab-mcp'))
    await waitFor(() => expect(screen.getByTestId('mcp-list')).toHaveTextContent('mcp_1'))
    fireEvent.click(screen.getByTestId('res-tab-skills'))
    await waitFor(() => expect(screen.getByTestId('skills-list')).toHaveTextContent('skl_1'))

    // Memory 浏览器
    fireEvent.click(screen.getByTestId('res-tab-memory'))
    fireEvent.click(screen.getByTestId('memory-search'))
    await waitFor(() => expect(screen.getByTestId('memory-list')).toHaveTextContent('profile'))
    expect(screen.getByTestId('memory-list')).toHaveTextContent('张三')
  })
})
