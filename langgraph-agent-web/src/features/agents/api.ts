import { apiDelete, apiGet, apiPost, apiPut } from '../../shared/api/client'
import type {
  AgentDetail,
  AgentSpecDoc,
  AgentSummary,
  DiffResult,
  RunRecord,
  Session,
  SpecResponse,
  ValidateResult,
  VersionList,
} from '../../shared/api/types'

export interface AgentTemplate {
  id: string
  name: string
  description: string
  tags?: string[]
  spec: AgentSpecDoc
}

export const listAgentTemplates = () => apiGet<{ templates: AgentTemplate[] }>('/agent-templates')
export const listAgents = () => apiGet<{ agents: AgentSummary[] }>('/agents')
export const listAgentThreads = (agentId: string) =>
  apiGet<{ threads: Session[] }>(`/threads?agent_id=${encodeURIComponent(agentId)}`)
export const listThreadRuns = (threadId: string) =>
  apiGet<{ runs: RunRecord[] }>(`/threads/${encodeURIComponent(threadId)}/runs`)
export const createAgent = (body: { name: string; description?: string; spec?: AgentSpecDoc; tags?: string[] }) =>
  apiPost<AgentDetail>('/agents', body)
export const getAgent = (agentId: string) => apiGet<AgentDetail>(`/agents/${agentId}`)
export const deleteAgent = (agentId: string) => apiDelete<{ deleted: boolean; agent_id: string }>(`/agents/${agentId}`)
export const getSpec = (agentId: string, version = 'draft') =>
  apiGet<SpecResponse>(`/agents/${agentId}/spec?version=${encodeURIComponent(version)}`)
export const saveSpec = (agentId: string, spec: AgentSpecDoc, baseSpecHash?: string) =>
  apiPut<{ spec_hash: string; updated_at: string }>(`/agents/${agentId}/spec`, { spec, base_spec_hash: baseSpecHash })
export const validateAgent = (agentId: string) => apiPost<ValidateResult>(`/agents/${agentId}/spec/validate`)
export const auditAgent = (agentId: string) =>
  apiPost<{ ok: boolean; findings: Array<{ severity: string; code: string; path: string; message: string }> }>(
    `/agents/${agentId}/audit`,
  )
export const publishAgent = (agentId: string, version?: string) =>
  apiPost<{ version: string; spec_hash: string; published_at: string }>(`/agents/${agentId}/publish`, { version })
export const listVersions = (agentId: string) => apiGet<VersionList>(`/agents/${agentId}/versions`)
export const rollbackAgent = (agentId: string, version: string) =>
  apiPost<{ version: string }>(`/agents/${agentId}/rollback`, { version })
export const deleteVersion = (agentId: string, version: string) =>
  apiDelete<{ deleted: boolean }>(`/agents/${agentId}/versions/${encodeURIComponent(version)}`)
export const diffAgent = (agentId: string, from = 'published', to = 'draft') =>
  apiGet<DiffResult>(`/agents/${agentId}/diff?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}`)

export interface LayoutResponse {
  layout: Record<string, unknown>
  updated_at?: string | null
}

export const getLayout = (agentId: string, graphId = 'main') =>
  apiGet<LayoutResponse>(`/agents/${agentId}/layout/${encodeURIComponent(graphId)}`)

export const saveLayout = (agentId: string, graphId: string, layout: Record<string, unknown>) =>
  apiPut<LayoutResponse>(`/agents/${agentId}/layout/${encodeURIComponent(graphId)}`, { layout })
