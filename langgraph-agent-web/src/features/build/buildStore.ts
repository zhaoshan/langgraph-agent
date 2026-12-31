import { create } from 'zustand'

import { ApiError } from '../../shared/api/client'
import type { AgentDetail, AgentSpecDoc, Finding } from '../../shared/api/types'
import { auditAgent, getAgent, getSpec, publishAgent, saveSpec, validateAgent } from '../agents/api'

interface BuildState {
  agentId: string
  detail: AgentDetail | null
  spec: AgentSpecDoc
  baseHash: string
  version: string
  loading: boolean
  busy: boolean
  message: string
  error: string
  dirty: boolean
  findings: Finding[]
  auditFindings: Finding[]
  load: (agentId: string) => Promise<void>
  update: (mutator: (draft: AgentSpecDoc) => void) => void
  saveDraft: () => Promise<void>
  validate: () => Promise<void>
  audit: () => Promise<void>
  publish: (version?: string) => Promise<void>
  reset: () => void
}

const emptySpec: AgentSpecDoc = { schema_version: '1.0', agent: {}, models: {}, prompts: {}, state: { channels: [] }, graph: { entry: '', nodes: [], edges: [] }, tools: [], runtime: {} }

function errText(e: unknown): string {
  if (e instanceof ApiError) return `${e.code}: ${e.message}`
  return e instanceof Error ? e.message : String(e)
}

export const useBuildStore = create<BuildState>((set, get) => ({
  agentId: '',
  detail: null,
  spec: emptySpec,
  baseHash: '',
  version: 'draft',
  loading: false,
  busy: false,
  message: '',
  error: '',
  dirty: false,
  findings: [],
  auditFindings: [],
  reset: () =>
    set({
      agentId: '',
      detail: null,
      spec: emptySpec,
      baseHash: '',
      version: 'draft',
      loading: false,
      busy: false,
      message: '',
      error: '',
      dirty: false,
      findings: [],
      auditFindings: [],
    }),
  load: async (agentId: string) => {
    set({ loading: true, error: '', message: '', agentId })
    try {
      const [detail, specResp] = await Promise.all([getAgent(agentId), getSpec(agentId, 'draft')])
      set({
        detail,
        spec: specResp.spec,
        baseHash: specResp.spec_hash,
        version: specResp.version,
        loading: false,
        dirty: false,
        findings: [],
        auditFindings: [],
      })
    } catch (e) {
      set({ loading: false, error: errText(e) })
    }
  },
  update: (mutator) => {
    const next = structuredClone(get().spec)
    mutator(next)
    set({ spec: next, dirty: true, message: '' })
  },
  saveDraft: async () => {
    const { agentId, spec, baseHash } = get()
    set({ busy: true, error: '', message: '' })
    try {
      const saved = await saveSpec(agentId, spec, baseHash || undefined)
      const detail = await getAgent(agentId)
      set({ baseHash: saved.spec_hash, detail, dirty: false, busy: false, message: '草稿已保存' })
    } catch (e) {
      set({ busy: false, error: errText(e) })
    }
  },
  validate: async () => {
    const { agentId } = get()
    set({ busy: true, error: '', message: '' })
    try {
      const res = await validateAgent(agentId)
      set({
        busy: false,
        findings: res.findings ?? [...(res.errors ?? []), ...(res.warnings ?? [])],
        message: res.ok ? '校验通过' : `校验未通过（${res.errors?.length ?? 0} 个 error）`,
      })
    } catch (e) {
      set({ busy: false, error: errText(e) })
    }
  },
  audit: async () => {
    const { agentId } = get()
    set({ busy: true, error: '', message: '' })
    try {
      const res = await auditAgent(agentId)
      set({ busy: false, auditFindings: res.findings, message: res.ok ? '静态审计通过' : '静态审计发现 error 项' })
    } catch (e) {
      set({ busy: false, error: errText(e) })
    }
  },
  publish: async (version?: string) => {
    const { agentId } = get()
    set({ busy: true, error: '', message: '' })
    try {
      const published = await publishAgent(agentId, version)
      const detail = await getAgent(agentId)
      set({ busy: false, detail, dirty: false, message: `已发布版本 ${published.version}` })
    } catch (e) {
      set({ busy: false, error: errText(e) })
      if (e instanceof ApiError && Array.isArray(e.body.findings)) {
        set({ findings: e.body.findings as Finding[] })
      }
    }
  },
}))
