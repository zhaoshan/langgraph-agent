import { apiGet, apiPost } from '../../shared/api/client'
import type { AgentSpecDoc, Finding, SupportedModel } from '../../shared/api/types'

export const listSupportedModels = () => apiGet<{ models: SupportedModel[] }>('/platform/models')

export interface PlatformTool {
  id: string
  name: string
  description: string
  type: string
  config: Record<string, unknown>
  input_schema: Record<string, unknown>
  timeout_seconds?: number | null
  retry?: Record<string, unknown> | null
  consequential?: boolean
  approval_required?: boolean
  enabled: boolean
  version: number
  status: string
}

export interface BuiltinTool {
  id: string
  name: string
  description: string
  type: string
  config: Record<string, unknown>
  input_schema: Record<string, unknown>
}

export interface ToolRefInfo {
  id: string
  ref: string
  ref_version: number | null
  resolved_version: number
  latest_version: number
  update_available: boolean
}

export const listPlatformTools = () => apiGet<{ tools: PlatformTool[] }>('/tools')
export const listBuiltinTools = () => apiGet<{ tools: BuiltinTool[] }>('/tools/builtin')
export const resolveAgentTools = (agentId: string) =>
  apiPost<{ agent_id: string; spec: AgentSpecDoc; findings: Finding[]; tool_refs: ToolRefInfo[]; spec_hash: string }>(
    `/agents/${agentId}/spec/resolve-tools`,
  )
