import type { AgentSpecDoc, PromptCfg, StateChannel } from '../../shared/api/types'

/** 编译器核心状态通道预设（与 runtime CORE_CHANNELS 对齐）。 */
export const CORE_CHANNEL_PRESETS: StateChannel[] = [
  { name: 'messages', type: 'messages', reducer: 'add_messages', description: '对话历史' },
  { name: 'intent', type: 'string', description: '路由结果（router/condition 写入）' },
  { name: '_route', type: 'string', description: '内部路由提示（router/condition 写入）' },
  { name: 'approval', type: 'object', reducer: 'merge', default: {}, description: '人工审批结果（human 节点写入）' },
  { name: 'handoff', type: 'object', reducer: 'merge', default: {}, description: '转人工信息（handoff 节点写入）' },
  { name: 'tool_results', type: 'list', reducer: 'append', default: [], description: '工具执行结果（tool 节点写入）' },
  { name: 'retrieved_docs', type: 'list', reducer: 'replace', default: [], description: '检索证据（retrieval 节点写入）' },
]

/** 默认提示词预设（与 server 空白创建预设对齐）。 */
export const DEFAULT_PROMPTS: Record<string, PromptCfg> = {
  p_system: {
    name: '系统提示',
    template:
      '你是 {{agent_name}} 的智能助手。请基于对话上下文准确、简洁地回答用户问题；不确定时明确说明，不要编造。用户语言：{{locale}}。',
    variables: ['agent_name', 'locale'],
  },
  p_greeting: {
    name: '开场白',
    template: '您好，我是 {{agent_name}}，请问有什么可以帮您？',
    variables: ['agent_name'],
  },
}

/** 补齐缺失的核心状态通道（按 name 去重），返回新增数量。 */
export function ensureCoreChannels(spec: AgentSpecDoc): number {
  spec.state = spec.state ?? {}
  const existing = spec.state.channels ?? []
  const names = new Set(existing.map((c) => c.name))
  const missing = CORE_CHANNEL_PRESETS.filter((c) => !names.has(c.name)).map((c) => structuredClone(c))
  spec.state.channels = [...existing, ...missing]
  return missing.length
}

/** 补齐缺失的默认提示词（按 key 去重），返回新增数量。 */
export function ensureDefaultPrompts(spec: AgentSpecDoc): number {
  spec.prompts = spec.prompts ?? {}
  let added = 0
  for (const [key, value] of Object.entries(DEFAULT_PROMPTS)) {
    if (!spec.prompts[key]) {
      spec.prompts[key] = structuredClone(value)
      added += 1
    }
  }
  return added
}
