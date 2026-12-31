import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { useState } from 'react'
import { describe, expect, it } from 'vitest'

import type { AgentSpecDoc, SupportedModel } from '../../../shared/api/types'
import { installFetch } from '../../../test/mockApi'
import BasicsModule from './BasicsModule'

const CATALOG: SupportedModel[] = [
  { id: 'openai:gpt-4.1-mini', provider: 'openai', name: 'gpt-4.1-mini', label: 'GPT-4.1 mini', default_temperature: 0.2, default_max_tokens: 2048, enabled: true },
  { id: 'anthropic:claude-sonnet-5-5', provider: 'anthropic', name: 'claude-sonnet-5-5', label: 'Claude Sonnet 5.5', default_temperature: 0.3, default_max_tokens: 4096, enabled: true, base_url: 'https://api.anthropic.com', secret_ref: 'env:LLM_ANTHROPIC_API_KEY' },
]

const SPEC: AgentSpecDoc = {
  schema_version: '1.0',
  agent: { id: 'agt', name: '测试 Agent', description: '描述', tags: [] },
  models: {
    default: { provider: 'openai', name: 'gpt-4.1-mini', temperature: 0.2, max_tokens: 2048 },
    legacy: { provider: 'custom', name: 'old-model', temperature: 0.5, max_tokens: 1024 },
  },
  prompts: {},
  state: { channels: [] },
  graph: { entry: '', nodes: [], edges: [] },
  tools: [],
  runtime: {},
}

function Harness() {
  const [spec, setSpec] = useState<AgentSpecDoc>(SPEC)
  return (
    <BasicsModule
      spec={spec}
      update={(mutator) => {
        setSpec((prev) => {
          const next = structuredClone(prev)
          mutator(next)
          return next
        })
      }}
    />
  )
}

describe('BasicsModule 系统支持模型目录', () => {
  it('AC-MODEL-04: 已配置模型键只能从系统支持模型目录选择，不再提供手动添加键入口', async () => {
    installFetch([
      { method: 'GET', match: '/platform/models', handler: () => ({ body: { models: CATALOG } }) },
    ])
    render(<Harness />)

    // 已有匹配模型自动选中目录项
    const defaultSelect = (await screen.findByTestId('model-catalog-default')) as HTMLSelectElement
    await waitFor(() => expect(defaultSelect.value).toBe('openai:gpt-4.1-mini'))
    // provider / 模型名由目录带入且只读
    const providerInput = screen.getByDisplayValue('openai') as HTMLInputElement
    const modelNameInput = screen.getByDisplayValue('gpt-4.1-mini') as HTMLInputElement
    expect(providerInput.readOnly).toBe(true)
    expect(modelNameInput.readOnly).toBe(true)

    // 不在目录中的已配置模型明确提示
    expect(screen.getByTestId('model-unmatched-legacy')).toHaveTextContent('当前模型不在系统支持列表中')
    expect((screen.getByTestId('model-catalog-legacy') as HTMLSelectElement).value).toBe('')

    // 移除手动添加模型表单（键名 + 添加按钮）
    expect(screen.queryByTestId('add-catalog-model')).not.toBeInTheDocument()
    expect(screen.queryByTestId('catalog-model-select')).not.toBeInTheDocument()

    // 通过目录下拉替换模型：provider/name/base_url/secret_ref 与默认参数随之更新
    fireEvent.change(screen.getByTestId('model-catalog-legacy'), { target: { value: 'anthropic:claude-sonnet-5-5' } })
    await waitFor(() => expect((screen.getByTestId('model-catalog-legacy') as HTMLSelectElement).value).toBe('anthropic:claude-sonnet-5-5'))
    expect(screen.getByDisplayValue('anthropic')).toBeInTheDocument()
    expect(screen.getByDisplayValue('claude-sonnet-5-5')).toBeInTheDocument()
    expect(screen.getByDisplayValue('0.3')).toBeInTheDocument()
    expect(screen.getByDisplayValue('4096')).toBeInTheDocument()
    const baseUrlInput = screen.getByDisplayValue('https://api.anthropic.com') as HTMLInputElement
    expect(baseUrlInput.readOnly).toBe(true)
    // 密钥引用（secret_ref）默认不在界面展示（仍随目录写入 spec.models 供 runtime 解析）
    expect(screen.queryByText('密钥引用（secret_ref）')).not.toBeInTheDocument()
    expect(screen.queryByDisplayValue('env:LLM_ANTHROPIC_API_KEY')).not.toBeInTheDocument()
  })

  it('AC-MODEL-04: 模型目录加载失败时提示错误并禁用目录选择', async () => {
    installFetch([
      { method: 'GET', match: '/platform/models', handler: () => ({ status: 500, body: { code: 'INTERNAL', detail: 'catalog unavailable' } }) },
    ])
    render(<Harness />)
    expect(await screen.findByTestId('catalog-error')).toHaveTextContent('系统模型目录加载失败')
    await waitFor(() => expect(screen.getByTestId('model-catalog-default')).toBeDisabled())
  })
})
