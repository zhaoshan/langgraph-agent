import { describe, expect, it } from 'vitest'

import type { AgentSpecDoc } from '../../shared/api/types'
import { CORE_CHANNEL_PRESETS, DEFAULT_PROMPTS, ensureCoreChannels, ensureDefaultPrompts } from './presets'

describe('构建工作台预设（AC-P2-12）', () => {
  it('补全核心状态通道预设（messages/intent/_route/approval/handoff/tool_results/retrieved_docs）且幂等', () => {
    const spec: AgentSpecDoc = { state: { channels: [{ name: 'messages', type: 'messages', reducer: 'add_messages' }] } }
    const added = ensureCoreChannels(spec)
    expect(added).toBe(CORE_CHANNEL_PRESETS.length - 1)
    expect((spec.state?.channels ?? []).map((c) => c.name)).toEqual([
      'messages', 'intent', '_route', 'approval', 'handoff', 'tool_results', 'retrieved_docs',
    ])
    expect(ensureCoreChannels(spec)).toBe(0)
    const approval = (spec.state?.channels ?? []).find((c) => c.name === 'approval')
    expect(approval).toMatchObject({ type: 'object', reducer: 'merge' })
  })

  it('补全默认提示词预设（p_system/p_greeting）且不覆盖已有配置', () => {
    const spec: AgentSpecDoc = { prompts: { p_system: { name: '已有系统提示', template: 'custom', variables: [] } } }
    const added = ensureDefaultPrompts(spec)
    expect(added).toBe(Object.keys(DEFAULT_PROMPTS).length - 1)
    expect(spec.prompts?.p_system?.template).toBe('custom')
    expect(spec.prompts?.p_greeting?.template).toContain('{{agent_name}}')
    expect(ensureDefaultPrompts(spec)).toBe(0)
  })
})
