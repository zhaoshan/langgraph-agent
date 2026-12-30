import { apiGet, apiPost } from '../../shared/api/client'
import type { EvalDataset, EvalItem, EvalStatus } from '../../shared/api/types'

export const getEvalStatus = () => apiGet<EvalStatus>('/eval/status')
export const listDatasets = (agentId?: string) =>
  apiGet<{ datasets: EvalDataset[] }>(`/eval/datasets${agentId ? `?agent_id=${encodeURIComponent(agentId)}` : ''}`)
export const createDataset = (body: { agent_id?: string; name: string; description?: string }) =>
  apiPost<EvalDataset>('/eval/datasets', body)
export const listDatasetItems = (datasetId: string) =>
  apiGet<{ dataset_id: string; items: EvalItem[] }>(`/eval/datasets/${datasetId}/items`)
export const addDatasetItem = (
  datasetId: string,
  body: { input: unknown; expected_output?: unknown; metadata?: Record<string, unknown> },
) => apiPost<EvalItem>(`/eval/datasets/${datasetId}/items`, body)
export const listExperiments = (agentId?: string) =>
  apiGet<{ experiments: Array<Record<string, unknown>> }>(
    `/eval/experiments${agentId ? `?agent_id=${encodeURIComponent(agentId)}` : ''}`,
  )
