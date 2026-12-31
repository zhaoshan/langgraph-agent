import { apiDelete, apiGet, apiPost } from '../../shared/api/client'

export interface RegistryTool {
  id: string
  name: string
  description: string
  type: string
  config: Record<string, unknown>
  input_schema: Record<string, unknown>
  enabled: boolean
  version?: number
  status?: string
}

export interface KnowledgeCollection {
  collection_id: string
  name: string
  description: string
  document_count?: number
  created_at?: string
}

export interface KnowledgeDocument {
  document_id: string
  collection_id: string
  title: string
  content: string
  chunk_count?: number
  created_at?: string
}

export interface KnowledgeHit {
  chunk_id: string
  document_id: string
  content: string
  source: string
  score: number
  keyword_score?: number
}

export interface McpServer {
  id: string
  name: string
  description: string
  transport: string
  url: string
  command: string
  auth_ref: string
  tools_allowlist: string[]
  enabled: boolean
}

export interface SkillItem {
  id: string
  name: string
  description: string
  mode: string
  prompt: string
  script: string
  enabled: boolean
}

export interface MemoryItem {
  namespace: string[]
  key: string
  value: unknown
  score?: number | null
  updated_at?: string
}

export const listRegistryTools = () => apiGet<{ tools: RegistryTool[] }>('/tools')
export const createRegistryTool = (body: Record<string, unknown>) => apiPost<RegistryTool>('/tools', body)
export const deleteRegistryTool = (id: string) => apiDelete<void>(`/tools/${encodeURIComponent(id)}`)

export const listKnowledgeCollections = () => apiGet<{ collections: KnowledgeCollection[] }>('/knowledge/collections')
export const createKnowledgeCollection = (body: { name: string; description?: string }) =>
  apiPost<KnowledgeCollection>('/knowledge/collections', body)
export const deleteKnowledgeCollection = (id: string) => apiDelete<void>(`/knowledge/collections/${encodeURIComponent(id)}`)
export const listKnowledgeDocuments = (collectionId: string) =>
  apiGet<{ documents: KnowledgeDocument[] }>(`/knowledge/collections/${encodeURIComponent(collectionId)}/documents`)
export const addKnowledgeDocument = (collectionId: string, body: { title: string; content: string }) =>
  apiPost<KnowledgeDocument>(`/knowledge/collections/${encodeURIComponent(collectionId)}/documents`, body)
export const deleteKnowledgeDocument = (docId: string) => apiDelete<void>(`/knowledge/documents/${encodeURIComponent(docId)}`)
export const searchKnowledge = (collectionId: string, body: { query: string; top_k?: number; min_score?: number }) =>
  apiPost<{ results: KnowledgeHit[]; total: number }>(`/knowledge/collections/${encodeURIComponent(collectionId)}/search`, body)

export const listMcpServers = () => apiGet<{ mcp_servers: McpServer[] }>('/mcp-servers')
export const createMcpServer = (body: Record<string, unknown>) => apiPost<McpServer>('/mcp-servers', body)
export const deleteMcpServer = (id: string) => apiDelete<void>(`/mcp-servers/${encodeURIComponent(id)}`)

export const listSkills = () => apiGet<{ skills: SkillItem[] }>('/skills')
export const createSkill = (body: Record<string, unknown>) => apiPost<SkillItem>('/skills', body)
export const deleteSkill = (id: string) => apiDelete<void>(`/skills/${encodeURIComponent(id)}`)

export const searchMemory = (namespace: string, query = '', limit = 20) => {
  const qs = new URLSearchParams({ namespace, query, limit: String(limit) })
  return apiGet<{ namespace: string[]; items: MemoryItem[] }>(`/memory/items?${qs.toString()}`)
}
export const deleteMemory = (namespace: string, key: string) => {
  const qs = new URLSearchParams({ namespace, key })
  return apiDelete<{ deleted: boolean }>(`/memory/items?${qs.toString()}`)
}
