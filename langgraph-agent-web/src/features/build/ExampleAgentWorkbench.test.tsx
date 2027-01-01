// AC-P2-12 / AC-P2-01：验证 examples/agent-spec.example.json 在当前构建工作台中的加载、展示与无损保存
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it } from 'vitest'

import type { AgentSpecDoc } from '../../shared/api/types'
import { installFetch } from '../../test/mockApi'
import AgentLayout from '../../app/AgentLayout'
import BuildPage from './BuildPage'
import { useBuildStore } from './buildStore'

import EXAMPLE_SPEC_JSON from '../../../../examples/agent-spec.example.json'

const AGENT_ID = 'agt_example'
const EXAMPLE_SPEC = EXAMPLE_SPEC_JSON as AgentSpecDoc

const detail = {
  agent_id: AGENT_ID,
  name: String(EXAMPLE_SPEC.agent?.name ?? '示例 Agent'),
  description: String(EXAMPLE_SPEC.agent?.description ?? ''),
  tags: (EXAMPLE_SPEC.agent?.tags as string[] | undefined) ?? [],
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
  published_version: null,
  draft_spec_hash: 'hash-example',
  published: null,
  draft: { version: 'draft', spec_hash: 'hash-example', updated_at: '2026-01-01T00:00:00Z' },
  has_unpublished_changes: false,
  published_spec_hash: null,
}

function renderPage() {
  return render(
    <MemoryRouter initialEntries={[`/agents/${AGENT_ID}/build`]}>
      <Routes>
        <Route path="/agents/:agentId" element={<AgentLayout />}>
          <Route path="build" element={<BuildPage />} />
        </Route>
      </Routes>
    </MemoryRouter>,
  )
}

describe('示例 Agent 工作台可行性', () => {
  beforeEach(() => {
    useBuildStore.getState().reset()
    localStorage.clear()
  })

  it('AC-P2-12: 各模块可展示示例 Agent 的全部结构，编辑后保存不丢失未建模字段', async () => {
    const { calls } = installFetch([
      {
        method: 'GET',
        match: `/agents/${AGENT_ID}/spec`,
        handler: () => ({ body: { agent_id: AGENT_ID, version: 'draft', status: 'draft', spec: structuredClone(EXAMPLE_SPEC), spec_hash: 'hash-example', updated_at: 't' } }),
      },
      { method: 'GET', match: `/agents/${AGENT_ID}`, handler: () => ({ body: detail }) },
      { method: 'PUT', match: `/agents/${AGENT_ID}/spec`, handler: () => ({ body: { spec_hash: 'hash-example-2', updated_at: 't2' } }) },
    ])
    renderPage()
    const nameInput = (await screen.findByTestId('agent-name')) as HTMLInputElement
    await waitFor(() => expect(nameInput.value).toBe(String(EXAMPLE_SPEC.agent?.name)))

    // 导航计数：2 models / 3 prompts / 9 nodes / 5 channels / 4 tools
    expect(screen.getByTestId('module-basics')).toHaveTextContent('2')
    expect(screen.getByTestId('module-prompts')).toHaveTextContent('3')
    expect(screen.getByTestId('module-graph')).toHaveTextContent('9')
    expect(screen.getByTestId('module-state')).toHaveTextContent('5')
    expect(screen.getByTestId('module-tools')).toHaveTextContent('4')

    // 基础信息 / 模型
    const basicDesc = screen.getByDisplayValue(String(EXAMPLE_SPEC.agent?.description))
    expect(basicDesc).toBeInTheDocument()

    // 提示词模块
    fireEvent.click(screen.getByTestId('module-prompts'))
    expect(screen.getByTestId('prompt-item-p_system')).toBeInTheDocument()
    expect(screen.getByTestId('prompt-item-p_router')).toBeInTheDocument()
    expect(screen.getByTestId('prompt-item-p_greeting')).toBeInTheDocument()
    fireEvent.click(screen.getByTestId('prompt-item-p_system'))
    expect((screen.getByTestId('prompt-template') as HTMLTextAreaElement).value).toContain('{{agent_name}}')

    // 图编排：9 个节点渲染，Router 规则可编辑，节点标题可编辑
    fireEvent.click(screen.getByTestId('module-graph'))
    await waitFor(() => expect(screen.getByTestId('graph-canvas')).toBeInTheDocument())
    for (const id of ['load_memory', 'intent_router', 'knowledge_agent', 'retrieve_kb', 'account_agent', 'approval', 'transfer', 'reply', 'finish']) {
      expect(screen.getByTestId(`canvas-node-${id}`)).toBeInTheDocument()
    }
    fireEvent.click(screen.getByTestId('canvas-node-intent_router'))
    await waitFor(() => expect(screen.getByTestId('router-rules-editor')).toBeInTheDocument())
    expect(screen.getByDisplayValue('用户询问账户、订单、退款、账单等账户相关问题')).toBeInTheDocument()

    fireEvent.click(screen.getByTestId('canvas-node-knowledge_agent'))
    const titleInput = screen.getByDisplayValue('知识问答 Agent')
    fireEvent.change(titleInput, { target: { value: '知识问答 Agent X' } })

    // human 节点展示 prompt_template 与 response_schema
    fireEvent.click(screen.getByTestId('canvas-node-approval'))
    expect(screen.getByDisplayValue('是否批准执行账户/退款相关操作？批准后 Agent 将查询账户并按用户请求创建退款单。')).toBeInTheDocument()
    expect(screen.getByText('人工响应 Schema（response_schema）')).toBeInTheDocument()

    // 状态通道：5 个通道及 reducer 可见
    fireEvent.click(screen.getByTestId('module-state'))
    for (const ch of ['messages', 'intent', 'customer_profile', 'retrieved_docs', 'approval']) {
      expect(screen.getByTestId(`channel-item-${ch}`)).toBeInTheDocument()
    }
    fireEvent.click(screen.getByTestId('channel-item-customer_profile'))
    expect(screen.getByDisplayValue('merge')).toBeInTheDocument()

    // 工具：4 个工具及 HTTP config 可见（builtin 工具 + HTTP 工具）
    fireEvent.click(screen.getByTestId('module-tools'))
    for (const t of ['memory_search', 'get_account', 'create_refund', 'tavily_search']) {
      expect(screen.getByTestId(`tool-item-${t}`)).toBeInTheDocument()
    }
    fireEvent.click(screen.getByTestId('tool-item-get_account'))
    expect(screen.getByTestId('tool-http-method')).toHaveValue('GET')
    expect(screen.getByTestId('tool-http-url')).toHaveValue('http://127.0.0.1:8310/accounts/{customer_id}')

    // 运行设置
    fireEvent.click(screen.getByTestId('module-runtime'))
    expect(screen.getAllByText('运行设置').length).toBeGreaterThan(0)
    expect(screen.getByDisplayValue('30')).toBeInTheDocument()

    // 回到基础信息修改描述后保存：全部未建模配置必须原样保留
    fireEvent.click(screen.getByTestId('module-basics'))
    const descInput = screen.getByDisplayValue(String(EXAMPLE_SPEC.agent?.description))
    fireEvent.change(descInput, { target: { value: '工作台修改后的描述' } })
    fireEvent.click(screen.getByText('保存草稿'))
    await waitFor(() => expect(screen.getByTestId('build-message')).toHaveTextContent('草稿已保存'))

    const put = calls.find((c) => c.method === 'PUT')
    const saved = (put?.body as { spec: AgentSpecDoc } | undefined)?.spec
    expect(saved).toBeTruthy()
    expect(saved?.agent?.description).toBe('工作台修改后的描述')

    // 未在 UI 建模的顶层配置不丢失
    for (const key of ['middleware', 'memory', 'retrievers', 'interrupts', 'mcp_servers', 'guardrails', 'subgraphs', 'evaluation', 'deployment', 'metadata']) {
      expect(saved?.[key], `top-level ${key} preserved`).toEqual(EXAMPLE_SPEC[key])
    }

    // 节点未在 UI 暴露的字段不丢失
    const knowledge = saved?.graph?.nodes?.find((n) => n.id === 'knowledge_agent')
    expect(knowledge?.title).toBe('知识问答 Agent X')
    expect(knowledge?.middleware).toEqual(['summarization', 'tool_error', 'tool_retry', 'model_retry', 'model_fallback', 'pii'])
    expect(knowledge?.model).toBe('default')
    expect(knowledge?.prompt).toBe('p_system')
    expect(knowledge?.tools).toEqual(['tavily_search'])
    expect(knowledge?.max_iterations).toBe(6)
    const approval = saved?.graph?.nodes?.find((n) => n.id === 'approval')
    expect(approval?.kind).toBe('approve')
    expect(approval?.payload_from).toBe('messages')
    expect(approval?.on_timeout).toBe('transfer')
    expect(approval?.response_schema).toEqual(EXAMPLE_SPEC.graph?.nodes?.find((n) => n.id === 'approval')?.response_schema)
    const loadMemory = saved?.graph?.nodes?.find((n) => n.id === 'load_memory')
    expect(loadMemory?.type).toBe('tool')
    expect(loadMemory?.tools).toEqual(['memory_search'])
    expect(saved?.graph?.edges).toEqual(EXAMPLE_SPEC.graph?.edges)
  })
})
