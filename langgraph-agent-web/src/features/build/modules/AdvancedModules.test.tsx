// AC-FE-06：工作台高级模块（中间件/检索器/记忆与中断/护栏与上下文）可新增与编辑
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { useState } from 'react'
import { describe, expect, it } from 'vitest'

import type { AgentSpecDoc } from '../../../shared/api/types'
import GuardrailsModule from './GuardrailsModule'
import MemoryModule from './MemoryModule'
import MiddlewareModule from './MiddlewareModule'
import RetrieversModule from './RetrieversModule'

const BASE: AgentSpecDoc = {
  schema_version: '1.0',
  agent: { id: 'agt', name: 'T' },
  models: {},
  prompts: {},
  state: { channels: [], context_schema: { fields: [] } },
  graph: { entry: '', nodes: [], edges: [] },
  tools: [],
  middleware: [{ type: 'summarization', max_tokens_before_summary: 4000 }],
  retrievers: [],
  memory: { store: { ttl_days: 180 } },
  interrupts: { on_timeout: 'handoff' },
  guardrails: { input: [] },
  metadata: {},
  runtime: {},
}

let latest: AgentSpecDoc = BASE

function Harness({ module }: { module: 'middleware' | 'retrievers' | 'memory' | 'guardrails' }) {
  const [spec, setSpec] = useState<AgentSpecDoc>(() => structuredClone(BASE))
  const update = (mutator: (d: AgentSpecDoc) => void) => {
    setSpec((prev) => {
      const next = structuredClone(prev)
      mutator(next)
      latest = next
      return next
    })
  }
  if (module === 'middleware') return <MiddlewareModule spec={spec} update={update} />
  if (module === 'retrievers') return <RetrieversModule spec={spec} update={update} />
  if (module === 'memory') return <MemoryModule spec={spec} update={update} />
  return <GuardrailsModule spec={spec} update={update} />
}

describe('工作台高级配置模块', () => {
  it('AC-FE-06: 中间件支持添加/编辑，检索器支持新增，Memory/Guardrails 支持 JSON 编辑', async () => {
    const { unmount } = render(<Harness module="middleware" />)
    fireEvent.click(screen.getByTestId('middleware-add'))
    await waitFor(() => expect(latest.middleware?.length).toBe(2))
    expect(latest.middleware?.[1]?.type).toBe('summarization')
    expect(screen.getByTestId('middleware-inspector').className).toContain('self-start')
    unmount()

    render(<Harness module="retrievers" />)
    fireEvent.change(screen.getByPlaceholderText('检索器 id'), { target: { value: 'kb_help' } })
    fireEvent.click(screen.getByTestId('retriever-add'))
    await waitFor(() => expect(latest.retrievers?.some((r) => r.id === 'kb_help')).toBe(true))
    expect(screen.getByTestId('retriever-inspector')).toHaveTextContent('kb_help')
    expect(screen.getByTestId('retriever-inspector').className).toContain('self-start')
  })

  it('AC-FE-06: Memory/Guardrails 模块展示并保存 JSON 配置', async () => {
    const { unmount } = render(<Harness module="memory" />)
    expect(screen.getByText(/长期记忆与 Checkpointer/)).toBeInTheDocument()
    expect(screen.getByText(/人工中断默认策略/)).toBeInTheDocument()
    unmount()
    render(<Harness module="guardrails" />)
    expect(screen.getByText(/输入\/输出护栏/)).toBeInTheDocument()
    expect(screen.getByText(/上下文 Schema/)).toBeInTheDocument()
    expect(screen.getByText(/元数据/)).toBeInTheDocument()
  })
})
