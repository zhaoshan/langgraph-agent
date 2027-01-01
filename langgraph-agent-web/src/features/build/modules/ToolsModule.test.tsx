// AC-P3F-04：工作台工具模块支持系统预置 / 平台工具引用 / Agent 自定义工具与引用升级/转自定义
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { useState } from 'react'
import { describe, expect, it } from 'vitest'

import type { AgentSpecDoc } from '../../../shared/api/types'
import { installFetch } from '../../../test/mockApi'
import ToolsModule from './ToolsModule'

const BASE: AgentSpecDoc = {
  schema_version: '1.0',
  agent: { id: 'agt', name: 'T', tags: [] },
  models: {},
  prompts: {},
  state: { channels: [] },
  graph: { entry: '', nodes: [], edges: [] },
  tools: [],
  retrievers: [{ id: 'kb_help', name: '帮助中心', type: 'vector', config: { collection: 'help_center' } }],
  runtime: {},
}

let latest: AgentSpecDoc = BASE

function Harness() {
  const [spec, setSpec] = useState<AgentSpecDoc>(BASE)
  return (
    <ToolsModule
      agentId="agt_test"
      spec={spec}
      update={(mutator) => {
        setSpec((prev) => {
          const next = structuredClone(prev)
          mutator(next)
          latest = next
          return next
        })
      }}
    />
  )
}

describe('ToolsModule 平台工具引用', () => {
  it('AC-P3F-04: 引用平台工具、检测可升级并升级、转为自定义副本，以及添加系统预置/自定义工具', async () => {
    const calls: Array<{ method: string; url: string; body: unknown }> = []
    installFetch([
      {
        method: 'GET',
        match: '/tools/builtin',
        handler: () => ({
          body: {
            tools: [
              { id: 'echo', name: 'Echo', description: 'echo', type: 'builtin', config: { builtin: 'echo' }, input_schema: {} },
              { id: 'mcp_call', name: 'MCP 调用', description: 'mcp', type: 'builtin', config: { builtin: 'mcp_call' }, input_schema: {} },
              { id: 'skill_call', name: '技能调用', description: 'skill', type: 'builtin', config: { builtin: 'skill_call', skill_id: '' }, input_schema: {} },
              { id: 'retriever_search', name: '知识库检索', description: 'retriever', type: 'builtin', config: { builtin: 'retriever_search' }, input_schema: {} },
            ],
          },
        }),
      },
      {
        method: 'GET',
        match: '/mcp-servers',
        handler: () => ({ body: { mcp_servers: [{ id: 'search_mcp', name: '搜索 MCP', transport: 'http', url: 'https://mcp.example.com/mcp', auth_ref: 'env:MCP_TOKEN', enabled: true }] } }),
      },
      {
        method: 'GET',
        match: '/skills',
        handler: () => ({ body: { skills: [{ id: 'summarize', name: '摘要技能', mode: 'llm', enabled: true }] } }),
      },
      {
        method: 'GET',
        match: '/tools',
        handler: (_url, init) => {
          calls.push({ method: 'GET', url: 'tools', body: init?.body })
          return {
            body: {
              tools: [
                { id: 'crm_query', name: 'CRM 查询', description: '', type: 'http', config: { method: 'GET', url: 'https://crm.example.com/v1' }, input_schema: {}, enabled: true, version: 1, status: 'active' },
              ],
            },
          }
        },
      },
      {
        method: 'POST',
        match: '/agents/agt_test/spec/resolve-tools',
        handler: () => ({
          body: {
            agent_id: 'agt_test',
            findings: [],
            spec_hash: 'h',
            tool_refs: [{ id: 'crm_query', ref: 'crm_query', ref_version: 1, resolved_version: 1, latest_version: 2, update_available: true }],
            spec: {
              ...structuredClone(latest),
              tools: [
                {
                  id: 'crm_query',
                  name: 'CRM 查询',
                  type: 'http',
                  config: { method: 'GET', url: 'https://crm.example.com/v1' },
                  input_schema: {},
                  'x-source': { tool_id: 'crm_query', version: 1, overrides: [] },
                },
              ],
            },
          },
        }),
      },
    ])
    render(<Harness />)
    await waitFor(() => expect(screen.getByTestId('add-tool')).toBeInTheDocument())
    // 新增能力全部收敛到「添加工具」弹窗表单
    expect(screen.queryByTestId('platform-tool-select')).not.toBeInTheDocument()
    expect(screen.queryByTestId('builtin-tool-select')).not.toBeInTheDocument()

    // 引用平台工具
    fireEvent.click(screen.getByTestId('add-tool'))
    expect(await screen.findByTestId('add-tool-modal')).toBeInTheDocument()
    await waitFor(() => expect(screen.getByTestId('platform-tool-select')).not.toBeDisabled())
    fireEvent.click(screen.getByTestId('add-platform-tool'))
    await waitFor(() => expect(latest.tools?.[0]).toMatchObject({ id: 'crm_query', ref: 'crm_query', ref_version: 1 }))
    expect(screen.queryByTestId('add-tool-modal')).not.toBeInTheDocument()

    // 引用检查器展示升级提示，并升级到 v2
    await waitFor(() => expect(screen.getByTestId('upgrade-tool-ref')).toHaveTextContent('升级到 v2'))
    fireEvent.click(screen.getByTestId('upgrade-tool-ref'))
    await waitFor(() => expect(latest.tools?.[0]?.ref_version).toBe(2))

    // 转为自定义副本（使用解析后的平台快照，不再含 ref）
    fireEvent.click(screen.getByTestId('detach-tool-ref'))
    await waitFor(() => expect(latest.tools?.[0]?.ref).toBeUndefined())
    expect(latest.tools?.[0]?.type).toBe('http')
    expect(latest.tools?.[0]?.config).toMatchObject({ url: 'https://crm.example.com/v1' })

    // 添加系统预置工具：从统一弹窗的「系统预置」tab 添加
    fireEvent.click(screen.getByTestId('add-tool'))
    fireEvent.click(await screen.findByTestId('add-tool-tab-builtin'))
    await waitFor(() => expect(screen.getByTestId('builtin-tool-select')).toBeInTheDocument())
    fireEvent.click(screen.getByTestId('add-builtin-tool'))
    await waitFor(() => expect(latest.tools?.some((t) => t.id === 'echo' && t.type === 'builtin')).toBe(true))
    expect(screen.getByTestId('tool-custom-inspector')).toHaveTextContent('系统预置 · echo')
    expect(screen.queryByTestId('tool-custom-type')).not.toBeInTheDocument()

    // 新建自定义工具：从统一弹窗的「新建 HTTP」tab 创建
    fireEvent.click(screen.getByTestId('add-tool'))
    fireEvent.click(await screen.findByTestId('add-tool-tab-http'))
    expect(await screen.findByTestId('tool-create-form')).toBeInTheDocument()
    expect(screen.queryByTestId('tool-create-type')).not.toBeInTheDocument()
    fireEvent.change(screen.getByTestId('tool-create-id'), { target: { value: 'my_biz_tool' } })
    fireEvent.change(screen.getByTestId('tool-create-name'), { target: { value: '业务查询' } })
    fireEvent.change(screen.getByTestId('tool-create-method'), { target: { value: 'POST' } })
    fireEvent.change(screen.getByTestId('tool-create-url'), { target: { value: 'https://api.example.com/biz/{id}' } })
    fireEvent.click(screen.getByTestId('tool-create-submit'))
    await waitFor(() => expect(latest.tools?.some((t) => t.id === 'my_biz_tool' && t.type === 'http')).toBe(true))
    expect(await screen.findByTestId('tool-http-method')).toHaveValue('POST')
    expect(screen.getByTestId('tool-http-url')).toHaveValue('https://api.example.com/biz/{id}')
    fireEvent.change(screen.getByTestId('tool-http-url'), { target: { value: 'https://api.example.com/biz/v2/{id}' } })
    await waitFor(() => {
      const tool = latest.tools?.find((t) => t.id === 'my_biz_tool')
      expect(tool?.config).toMatchObject({ method: 'POST', url: 'https://api.example.com/biz/v2/{id}' })
    })

    // 添加内置 MCP 执行器：配置 MCP 服务地址/工具名/认证引用
    fireEvent.click(screen.getByTestId('add-tool'))
    fireEvent.click(await screen.findByTestId('add-tool-tab-builtin'))
    fireEvent.change(await screen.findByTestId('builtin-tool-select'), { target: { value: 'mcp_call' } })
    fireEvent.click(screen.getByTestId('add-builtin-tool'))
    await waitFor(() => expect(latest.tools?.some((t) => t.id === 'mcp_call' && t.type === 'builtin')).toBe(true))
    fireEvent.change(await screen.findByTestId('mcp-call-server'), { target: { value: 'search_mcp' } })
    await waitFor(() => expect(latest.tools?.find((t) => t.id === 'mcp_call')?.config).toMatchObject({ url: 'https://mcp.example.com/mcp', auth_ref: 'env:MCP_TOKEN' }))
    fireEvent.change(screen.getByTestId('mcp-call-tool'), { target: { value: 'web_search' } })
    await waitFor(() => expect(latest.tools?.find((t) => t.id === 'mcp_call')?.config).toMatchObject({ tool_name: 'web_search' }))

    // 添加内置技能执行器：选择技能
    fireEvent.click(screen.getByTestId('add-tool'))
    fireEvent.click(await screen.findByTestId('add-tool-tab-builtin'))
    fireEvent.change(await screen.findByTestId('builtin-tool-select'), { target: { value: 'skill_call' } })
    fireEvent.click(screen.getByTestId('add-builtin-tool'))
    await waitFor(() => expect(latest.tools?.some((t) => t.id === 'skill_call' && t.type === 'builtin')).toBe(true))
    fireEvent.change(await screen.findByTestId('skill-call-skill'), { target: { value: 'summarize' } })
    await waitFor(() => expect(latest.tools?.find((t) => t.id === 'skill_call')?.config).toMatchObject({ skill_id: 'summarize' }))

    // 添加内置检索器执行器：选择 Agent 检索器
    fireEvent.click(screen.getByTestId('add-tool'))
    fireEvent.click(await screen.findByTestId('add-tool-tab-builtin'))
    fireEvent.change(await screen.findByTestId('builtin-tool-select'), { target: { value: 'retriever_search' } })
    fireEvent.click(screen.getByTestId('add-builtin-tool'))
    await waitFor(() => expect(latest.tools?.some((t) => t.id === 'retriever_search' && t.type === 'builtin')).toBe(true))
    fireEvent.change(await screen.findByTestId('retriever-search-retriever'), { target: { value: 'kb_help' } })
    await waitFor(() => expect(latest.tools?.find((t) => t.id === 'retriever_search')?.config).toMatchObject({ retriever: 'kb_help' }))
  })
})
