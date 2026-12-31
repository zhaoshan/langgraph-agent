import type { AgentSpecDoc } from '../../../shared/api/types'

export type SpecUpdate = (mutator: (draft: AgentSpecDoc) => void) => void

export interface ModuleProps {
  spec: AgentSpecDoc
  update: SpecUpdate
  agentId?: string
}
