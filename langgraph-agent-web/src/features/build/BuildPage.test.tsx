import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it } from 'vitest'

import { installFetch } from '../../test/mockApi'
import type { AgentSpecDoc } from '../../shared/api/types'
import AgentLayout from '../../app/AgentLayout'
import BuildPage from './BuildPage'
import { EdgeBasicInfo } from './modules/GraphModule'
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
    nodes: [
      { id: 'start_node', type: 'template', title: '开始', template: 'hi' },
      { id: 'intent_router', type: 'router', title: '路由', mode: 'llm_rules', rules: [{ when: '账户问题', to: 'start_node', priority: 0 }], default: 'start_node' },
    ],
    edges: [{ from: 'start_node', to: 'intent_router' }],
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
        <Route path="/agents/:agentId" element={<AgentLayout />}>
          <Route path="build" element={<BuildPage />} />
        </Route>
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
    await waitFor(() => expect(screen.getByTestId('graph-canvas')).toBeInTheDocument())
    expect(screen.getByTestId('open-add-node')).toBeInTheDocument()
    expect(screen.getAllByText(/开始/).length).toBeGreaterThan(0)
    fireEvent.click(screen.getByTestId('module-state'))
    expect(screen.getByText('状态通道（State Channels）')).toBeInTheDocument()
    fireEvent.click(screen.getByTestId('module-tools'))
    expect(screen.getAllByText('工具').length).toBeGreaterThan(0)
  })
})

describe('GraphModule 画布交互（AC-P2-12）', () => {
  beforeEach(() => {
    useBuildStore.getState().reset()
  })

  it('节点检查器可设为入口；Router 规则在节点检查器中编辑', async () => {
    const { calls } = installFetch([
      { method: 'GET', match: `/agents/${AGENT_ID}/spec`, handler: () => ({ body: { agent_id: AGENT_ID, version: 'draft', status: 'draft', spec: structuredClone(baseSpec), spec_hash: 'hash1', updated_at: 't' } }) },
      { method: 'GET', match: `/agents/${AGENT_ID}`, handler: () => ({ body: detail }) },
    ])
    renderPage()
    await screen.findByTestId('agent-name')
    fireEvent.click(screen.getByTestId('module-graph'))
    await waitFor(() => expect(screen.getByTestId('graph-canvas')).toBeInTheDocument())

    // 默认选中第一个节点，点击「设为入口节点」→ 仅保存 draft 修改（未发起网络请求）
    const setEntry = screen.getByTestId('set-entry')
    expect(setEntry).toHaveTextContent('当前入口节点')
    fireEvent.click(screen.getAllByText('路由')[0])
    await waitFor(() => expect(screen.getByTestId('router-rules-editor')).toBeInTheDocument())
    expect(screen.getByDisplayValue('账户问题')).toBeInTheDocument()
    expect(calls.some((c) => c.method === 'PUT')).toBe(false)

    fireEvent.click(screen.getByTestId('set-entry'))
    await waitFor(() => expect(screen.getByTestId('set-entry')).toHaveTextContent('当前入口节点'))
    expect(useBuildStore.getState().spec.graph?.entry).toBe('intent_router')
  })
})

describe('BuildPage 工作台壳层（参考 parlant 编排页）', () => {
  beforeEach(() => {
    useBuildStore.getState().reset()
  })

  it('发布弹窗展示与已发布版本的差异并允许指定版本号', async () => {
    const publishedDetail = {
      ...detail,
      published_version: '1.0.0',
      has_unpublished_changes: true,
      published_spec_hash: 'oldhash',
      published: { version: '1.0.0', spec_hash: 'oldhash', updated_at: '2026-01-01T00:00:00Z' },
    }
    const { calls } = installFetch([
      { method: 'GET', match: `/agents/${AGENT_ID}/spec`, handler: () => ({ body: { agent_id: AGENT_ID, version: 'draft', status: 'draft', spec: structuredClone(baseSpec), spec_hash: 'hash1', updated_at: 't' } }) },
      { method: 'GET', match: `/agents/${AGENT_ID}/diff`, handler: () => ({ body: { agent_id: AGENT_ID, from: { version: '1.0.0', spec_hash: 'oldhash' }, to: { version: 'draft', spec_hash: 'hash1' }, changes: [{ path: 'graph.nodes', kind: 'changed', before: 1, after: 2 }], count: 1 } }) },
      { method: 'GET', match: `/agents/${AGENT_ID}`, handler: () => ({ body: publishedDetail }) },
      { method: 'POST', match: `/agents/${AGENT_ID}/publish`, handler: () => ({ body: { version: '1.1.0', spec_hash: 'hash1', published_at: 't' } }) },
    ])
    renderPage()
    await screen.findByTestId('agent-name')
    expect(screen.getByTestId('module-tip')).toBeInTheDocument()
    fireEvent.click(screen.getByText('发布新版本'))
    const modal = await screen.findByTestId('publish-modal')
    await waitFor(() => expect(modal).toHaveTextContent('graph.nodes'))
    fireEvent.change(modal.querySelector('input') as HTMLInputElement, { target: { value: '1.1.0' } })
    fireEvent.click(screen.getByText('确认发布'))
    await waitFor(() => expect(screen.getByTestId('build-message')).toHaveTextContent('已发布版本 1.1.0'))
    const pub = calls.find((c) => c.method === 'POST' && c.url.includes('/publish'))
    expect(pub?.body).toEqual({ version: '1.1.0' })
  })
})


describe('GraphModule 画布交互优化', () => {
  beforeEach(() => {
    useBuildStore.getState().reset()
  })

  it('画布内新建节点、点击节点添加边、右侧检查器可收起、节点基本信息位于检查器上方', async () => {
    installFetch([
      { method: 'GET', match: `/agents/${AGENT_ID}/spec`, handler: () => ({ body: { agent_id: AGENT_ID, version: 'draft', status: 'draft', spec: structuredClone(baseSpec), spec_hash: 'hash1', updated_at: 't' } }) },
      { method: 'GET', match: `/agents/${AGENT_ID}`, handler: () => ({ body: detail }) },
    ])
    renderPage()
    await screen.findByTestId('agent-name')
    fireEvent.click(screen.getByTestId('module-graph'))
    await waitFor(() => expect(screen.getByTestId('graph-canvas')).toBeInTheDocument())

    // 节点基本信息位于属性区上方；入口提示与删除链接在最上面
    const basic = screen.getByTestId('node-basic-info')
    const inspector = screen.getByTestId('node-inspector')
    expect(basic.compareDocumentPosition(inspector) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(basic).toContainElement(screen.getByTestId('set-entry'))
    expect(basic).toContainElement(screen.getByTestId('delete-node'))
    expect(screen.getByTestId('set-entry')).toHaveTextContent('当前入口节点')
    expect(screen.getByTestId('set-entry').compareDocumentPosition(inspector) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()

    // 删除节点需二次确认
    fireEvent.click(screen.getByTestId('delete-node'))
    expect(screen.getByTestId('confirm-delete-node')).toBeInTheDocument()
    fireEvent.click(screen.getByText('取消'))
    expect(screen.queryByTestId('confirm-delete-node')).not.toBeInTheDocument()
    expect(useBuildStore.getState().spec.graph?.nodes?.some((n) => n.id === 'start_node')).toBe(true)

    // 画布内新建节点（不再有独立节点列表面板）
    fireEvent.click(screen.getByTestId('open-add-node'))
    const form = screen.getByTestId('canvas-add-node-form')
    fireEvent.change(form.querySelector('input[placeholder="节点 id"]') as HTMLInputElement, { target: { value: 'review_node' } })
    fireEvent.change(form.querySelector('input[placeholder="标题（可选）"]') as HTMLInputElement, { target: { value: '复核' } })
    fireEvent.click(screen.getByTestId('canvas-add-node-submit'))
    await waitFor(() => expect(useBuildStore.getState().spec.graph?.nodes?.some((n) => n.id === 'review_node')).toBe(true))
    expect(useBuildStore.getState().spec.graph?.nodes?.find((n) => n.id === 'review_node')?.title).toBe('复核')

    // 点击节点后从该节点添加边：默认已选中合法目标，「添加边」按钮可直接点击
    fireEvent.click(screen.getByTestId('canvas-node-review_node'))
    await waitFor(() => expect(screen.getByTestId('node-basic-info')).toHaveTextContent('review_node'))
    expect(screen.getByTestId('add-edge-from-node')).not.toBeDisabled()
    const targetSelect = screen.getByTestId('add-edge-target') as HTMLSelectElement
    expect(targetSelect.value).not.toBe('')
    fireEvent.change(targetSelect, { target: { value: 'start_node' } })
    fireEvent.click(screen.getByTestId('add-edge-from-node'))
    await waitFor(() => expect(useBuildStore.getState().spec.graph?.edges).toContainEqual({ from: 'review_node', to: 'start_node' }))
    // 添加成功后自动定位到新边
    await waitFor(() => expect(screen.getByTestId('edge-inspector')).toBeInTheDocument())
    expect(screen.getByTestId('edge-basic-info')).toHaveTextContent('review_node → start_node')

    // 最右侧检查器可收起/展开
    fireEvent.click(screen.getByTestId('toggle-inspector'))
    expect(screen.queryByTestId('graph-inspector')).not.toBeInTheDocument()
    fireEvent.click(screen.getByTestId('toggle-inspector'))
    expect(screen.getByTestId('graph-inspector')).toBeInTheDocument()
  })

  it('边详情/描述组件渲染在边检查器上方（标题 + 可选描述）', () => {
    const edge = { from: 'start_node', to: 'intent_router', title: '开始→路由', description: '入口流向意图识别' }
    const { rerender } = render(<EdgeBasicInfo edge={edge} />)
    expect(screen.getByTestId('edge-basic-info')).toHaveTextContent('开始→路由')
    expect(screen.getByTestId('edge-basic-info')).toHaveTextContent('入口流向意图识别')
    rerender(<EdgeBasicInfo edge={{ from: 'start_node', to: 'intent_router' }} />)
    expect(screen.getByTestId('edge-basic-info')).toHaveTextContent('start_node → intent_router')
  })
})


describe('GraphModule 节点配置控件', () => {
  beforeEach(() => {
    useBuildStore.getState().reset()
  })

  it('工具多选下拉、提示词按节点类型展示、高级参数中文标题、human 节点带默认 response_schema', async () => {
    const specWithTools: AgentSpecDoc = {
      ...structuredClone(baseSpec),
      tools: [
        { id: 'search_kb', name: '知识检索', type: 'builtin' },
        { id: 'get_account', name: '账户查询', type: 'http' },
      ],
    }
    installFetch([
      { method: 'GET', match: `/agents/${AGENT_ID}/spec`, handler: () => ({ body: { agent_id: AGENT_ID, version: 'draft', status: 'draft', spec: structuredClone(specWithTools), spec_hash: 'hash1', updated_at: 't' } }) },
      { method: 'GET', match: `/agents/${AGENT_ID}`, handler: () => ({ body: detail }) },
    ])
    renderPage()
    await screen.findByTestId('agent-name')
    fireEvent.click(screen.getByTestId('module-graph'))
    await waitFor(() => expect(screen.getByTestId('graph-canvas')).toBeInTheDocument())

    // 非 prompt 节点（template）不展示提示词引用
    expect(screen.queryByText('提示词引用（prompt）')).not.toBeInTheDocument()
    expect(screen.queryByText('人工响应 Schema（response_schema）')).not.toBeInTheDocument()

    // Router 节点展示提示词引用
    fireEvent.click(screen.getByTestId('canvas-node-intent_router'))
    await waitFor(() => expect(screen.getByTestId('node-basic-info')).toHaveTextContent('intent_router'))
    expect(screen.getByText('提示词引用（prompt）')).toBeInTheDocument()
    expect(screen.queryByText('人工响应 Schema（response_schema）')).not.toBeInTheDocument()

    // 工具为多选下拉框
    fireEvent.click(screen.getByTestId('tool-multiselect-trigger'))
    expect(screen.getByTestId('tool-multiselect-menu')).toBeInTheDocument()
    fireEvent.click(screen.getByTestId('tool-option-search_kb'))
    fireEvent.click(screen.getByTestId('tool-option-get_account'))
    await waitFor(() => {
      const node = useBuildStore.getState().spec.graph?.nodes?.find((n) => n.id === 'intent_router')
      expect(node?.tools).toEqual(['search_kb', 'get_account'])
    })

    // 高级参数标题中文化
    fireEvent.click(screen.getByText('高级参数'))
    expect(screen.getByText('最大迭代次数')).toBeInTheDocument()
    expect(screen.getByText('超时时间（秒）')).toBeInTheDocument()

    // 新建 human 节点时带出默认 response_schema
    fireEvent.click(screen.getByTestId('open-add-node'))
    const form = screen.getByTestId('canvas-add-node-form')
    fireEvent.change(within(form).getByPlaceholderText('节点 id'), { target: { value: 'human_check' } })
    fireEvent.change(within(form).getAllByRole('combobox')[0], { target: { value: 'human' } })
    fireEvent.click(screen.getByTestId('canvas-add-node-submit'))
    await waitFor(() => expect(useBuildStore.getState().spec.graph?.nodes?.some((n) => n.id === 'human_check')).toBe(true))
    const human = useBuildStore.getState().spec.graph?.nodes?.find((n) => n.id === 'human_check')
    expect((human?.response_schema as { type?: string; properties?: Record<string, unknown> })?.type).toBe('object')
    expect((human?.response_schema as { properties?: Record<string, unknown> })?.properties).toHaveProperty('approved')
    expect(screen.getByText('人工确认提示（prompt_template）')).toBeInTheDocument()
    expect(screen.getByText('人工响应 Schema（response_schema）')).toBeInTheDocument()
  })
})


describe('GraphModule 节点模型与系统目录联动', () => {
  beforeEach(() => {
    useBuildStore.getState().reset()
  })

  it('AC-MODEL-04: 节点模型可直接选择系统模型并自动创建/复用 spec.models 键', async () => {
    installFetch([
      { method: 'GET', match: `/agents/${AGENT_ID}/spec`, handler: () => ({ body: { agent_id: AGENT_ID, version: 'draft', status: 'draft', spec: structuredClone(baseSpec), spec_hash: 'hash1', updated_at: 't' } }) },
      { method: 'GET', match: `/agents/${AGENT_ID}`, handler: () => ({ body: detail }) },
      {
        method: 'GET',
        match: '/platform/models',
        handler: () => ({
          body: {
            models: [
              { id: 'deepseek:deepseek-flash', provider: 'deepseek', name: 'deepseek-flash', label: 'DeepSeek Flash', default_temperature: 0.2, default_max_tokens: 4096, enabled: true, base_url: 'https://api.deepseek.com', secret_ref: 'env:LLM_DEEPSEEK_API_KEY' },
            ],
          },
        }),
      },
    ])
    renderPage()
    await screen.findByTestId('agent-name')
    fireEvent.click(screen.getByTestId('module-graph'))
    await waitFor(() => expect(screen.getByTestId('graph-canvas')).toBeInTheDocument())
    fireEvent.click(screen.getByTestId('canvas-node-intent_router'))
    const select = await screen.findByTestId('node-model-select')
    await waitFor(() => expect(select).toHaveTextContent('系统模型：DeepSeek Flash'))

    fireEvent.change(select, { target: { value: 'catalog:deepseek:deepseek-flash' } })
    await waitFor(() => {
      const spec = useBuildStore.getState().spec
      const node = spec.graph?.nodes?.find((n) => n.id === 'intent_router')
      expect(node?.model).toBe('deepseek_flash')
      expect(spec.models?.deepseek_flash).toMatchObject({
        provider: 'deepseek',
        name: 'deepseek-flash',
        base_url: 'https://api.deepseek.com',
        secret_ref: 'env:LLM_DEEPSEEK_API_KEY',
        temperature: 0.2,
        max_tokens: 4096,
      })
    })

    // 再次选择同一系统模型：复用已创建的模型键，不产生重复键
    fireEvent.change(select, { target: { value: '' } })
    fireEvent.change(select, { target: { value: 'catalog:deepseek:deepseek-flash' } })
    await waitFor(() => {
      const spec = useBuildStore.getState().spec
      expect(spec.graph?.nodes?.find((n) => n.id === 'intent_router')?.model).toBe('deepseek_flash')
      expect(Object.keys(spec.models ?? {}).filter((k) => k.startsWith('deepseek_flash'))).toEqual(['deepseek_flash'])
    })
  })
})


describe('GraphModule Deep Agent 属性面板（AC-P3E-01）', () => {
  beforeEach(() => {
    useBuildStore.getState().reset()
  })

  it('AC-P3E-01: 支持 deep_agent 节点类型并编辑 backend/subagents/permissions/rubric', async () => {
    const specDeep: AgentSpecDoc = {
      ...structuredClone(baseSpec),
      prompts: { ...(baseSpec.prompts ?? {}), p_system: { name: '系统', template: '你是研究助手' } },
      graph: {
        entry: 'start_node',
        nodes: [
          ...(baseSpec.graph?.nodes ?? []),
          { id: 'deep_research', type: 'deep_agent', title: '深度研究', model: 'default', prompt: 'p_system' },
        ],
        edges: [...(baseSpec.graph?.edges ?? []), { from: 'intent_router', to: 'deep_research' }],
      },
    }
    installFetch([
      { method: 'GET', match: `/agents/${AGENT_ID}/spec`, handler: () => ({ body: { agent_id: AGENT_ID, version: 'draft', status: 'draft', spec: structuredClone(specDeep), spec_hash: 'hash1', updated_at: 't' } }) },
      { method: 'GET', match: `/agents/${AGENT_ID}/layout/main`, handler: () => ({ body: { layout: {} } }) },
      { method: 'GET', match: `/agents/${AGENT_ID}`, handler: () => ({ body: detail }) },
      { method: 'GET', match: '/platform/models', handler: () => ({ body: { models: [] } }) },
    ])
    renderPage()
    await screen.findByTestId('agent-name')
    fireEvent.click(screen.getByTestId('module-graph'))
    await waitFor(() => expect(screen.getByTestId('graph-canvas')).toBeInTheDocument())

    // 画布内新建节点包含 deep_agent 类型选项
    fireEvent.click(screen.getByTestId('open-add-node'))
    const form = screen.getByTestId('canvas-add-node-form')
    expect(within(form).getByRole('option', { name: 'deep_agent' })).toBeInTheDocument()

    fireEvent.click(screen.getByTestId('canvas-node-deep_research'))
    await waitFor(() => expect(screen.getByTestId('deep-agent-config')).toBeInTheDocument())
    // 模型与提示词字段对 deep_agent 显示
    expect(screen.getByTestId('node-model-select')).toBeInTheDocument()

    // backend 切换 filesystem -> 必须填 root_dir
    fireEvent.change(screen.getByTestId('deep-backend-type'), { target: { value: 'filesystem' } })
    expect(await screen.findByTestId('deep-backend-root-dir')).toBeInTheDocument()
    fireEvent.change(screen.getByTestId('deep-backend-root-dir'), { target: { value: '/workspace/demo' } })
    let node = useBuildStore.getState().spec.graph?.nodes?.find((n) => n.id === 'deep_research')
    expect(node?.backend).toEqual({ type: 'filesystem', root_dir: '/workspace/demo' })

    // 添加子 Agent
    fireEvent.click(screen.getByTestId('deep-add-subagent'))
    expect(await screen.findByTestId('deep-subagent-0')).toBeInTheDocument()
    const nameInput = screen.getByTestId('deep-subagent-0').querySelector('input') as HTMLInputElement
    fireEvent.change(nameInput, { target: { value: 'web_researcher' } })
    node = useBuildStore.getState().spec.graph?.nodes?.find((n) => n.id === 'deep_research')
    const subs = (node?.subagents as Array<{ name?: string }> | undefined) ?? []
    expect(subs[0]?.name).toBe('web_researcher')

    // 添加权限规则 & Rubric
    fireEvent.click(screen.getByTestId('deep-add-permission'))
    expect(await screen.findByTestId('deep-permission-0')).toBeInTheDocument()
    fireEvent.click(screen.getByTestId('deep-add-rubric'))
    node = useBuildStore.getState().spec.graph?.nodes?.find((n) => n.id === 'deep_research')
    expect(node?.rubric).toMatchObject({ max_iterations: 2 })
  })
})


describe('GraphModule 节点中间件与缺失字段（AC-FE-06）', () => {
  beforeEach(() => {
    useBuildStore.getState().reset()
  })

  it('AC-FE-06: 节点检查器支持中间件多选与节点描述', async () => {
    const specWithMw: AgentSpecDoc = {
      ...structuredClone(baseSpec),
      middleware: [{ type: 'summarization' }, { type: 'tool_retry', max_retries: 2 }],
    }
    installFetch([
      { method: 'GET', match: `/agents/${AGENT_ID}/spec`, handler: () => ({ body: { agent_id: AGENT_ID, version: 'draft', status: 'draft', spec: structuredClone(specWithMw), spec_hash: 'hash1', updated_at: 't' } }) },
      { method: 'GET', match: `/agents/${AGENT_ID}/layout/main`, handler: () => ({ body: { layout: {} } }) },
      { method: 'GET', match: `/agents/${AGENT_ID}`, handler: () => ({ body: detail }) },
      { method: 'GET', match: '/platform/models', handler: () => ({ body: { models: [] } }) },
    ])
    renderPage()
    await screen.findByTestId('agent-name')
    fireEvent.click(screen.getByTestId('module-graph'))
    await waitFor(() => expect(screen.getByTestId('graph-canvas')).toBeInTheDocument())
    fireEvent.click(screen.getByTestId('canvas-node-start_node'))
    await waitFor(() => expect(screen.getByTestId('node-basic-info')).toHaveTextContent('start_node'))
    fireEvent.click(screen.getByTestId('node-middleware-multiselect-trigger'))
    fireEvent.click(screen.getByTestId('middleware-option-tool_retry'))
    await waitFor(() => {
      const node = useBuildStore.getState().spec.graph?.nodes?.find((n) => n.id === 'start_node')
      expect(node?.middleware).toEqual(['tool_retry'])
    })
  })
})
