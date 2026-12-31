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
            tools: [{ id: 'echo', name: 'Echo', description: 'echo', type: 'builtin', config: { builtin: 'echo' }, input_schema: {} }],
          },
        }),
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
    await waitFor(() => expect(screen.getByTestId('platform-tool-select')).not.toBeDisabled())
    fireEvent.click(screen.getByTestId('add-platform-tool'))
    await waitFor(() => expect(latest.tools?.[0]).toMatchObject({ id: 'crm_query', ref: 'crm_query', ref_version: 1 }))

    // 引用检查器展示升级提示，并升级到 v2
    await waitFor(() => expect(screen.getByTestId('upgrade-tool-ref')).toHaveTextContent('升级到 v2'))
    fireEvent.click(screen.getByTestId('upgrade-tool-ref'))
    await waitFor(() => expect(latest.tools?.[0]?.ref_version).toBe(2))

    // 转为自定义副本（使用解析后的平台快照，不再含 ref）
    fireEvent.click(screen.getByTestId('detach-tool-ref'))
    await waitFor(() => expect(latest.tools?.[0]?.ref).toBeUndefined())
    expect(latest.tools?.[0]?.type).toBe('http')
    expect(latest.tools?.[0]?.config).toMatchObject({ url: 'https://crm.example.com/v1' })

    // 添加系统预置工具
    fireEvent.click(screen.getByTestId('add-builtin-tool'))
    await waitFor(() => expect(latest.tools?.some((t) => t.id === 'echo' && t.type === 'builtin')).toBe(true))

    // 添加自定义工具
    fireEvent.change(screen.getByPlaceholderText('自定义工具 id'), { target: { value: 'my_biz_tool' } })
    fireEvent.click(screen.getByTestId('add-custom-tool'))
    await waitFor(() => expect(latest.tools?.some((t) => t.id === 'my_biz_tool' && t.type === 'http')).toBe(true))
  })
})
