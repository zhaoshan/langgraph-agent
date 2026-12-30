import { apiGet, apiPost } from '../../shared/api/client'
import type { CheckpointSnapshot, MessageItem, RunRecord, Session } from '../../shared/api/types'

export const createThread = (body: {
  agent_id: string
  version?: string | null
  mode?: 'draft' | 'published'
  channel?: string
  source?: string
}) => apiPost<Session>('/threads', body)
export const listThreads = (agentId: string) =>
  apiGet<{ threads: Session[] }>(`/threads?agent_id=${encodeURIComponent(agentId)}`)
export const listMessages = (threadId: string) =>
  apiGet<{ thread_id: string; messages: MessageItem[] }>(`/threads/${threadId}/messages`)
export const getState = (threadId: string) =>
  apiGet<CheckpointSnapshot & { values: Record<string, unknown>; next: string[]; interrupts: unknown[] }>(
    `/threads/${threadId}/state`,
  )
export const getHistory = (threadId: string, limit = 20) =>
  apiGet<{ history: CheckpointSnapshot[] }>(`/threads/${threadId}/history?limit=${limit}`)
export const forkThread = (threadId: string, body: { checkpoint_id?: string; update: Record<string, unknown> }) =>
  apiPost<CheckpointSnapshot>(`/threads/${threadId}/fork`, body)
export const getRun = (runId: string) => apiGet<RunRecord>(`/runs/${runId}`)
export const cancelRun = (runId: string) => apiPost<Record<string, unknown>>(`/runs/${runId}/cancel`)
export const listRuns = (threadId: string) => apiGet<{ runs: RunRecord[] }>(`/threads/${threadId}/runs`)
