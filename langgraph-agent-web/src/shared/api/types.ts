export interface AgentSummary {
  agent_id: string
  name: string
  description: string
  tags: string[]
  created_at: string
  updated_at: string
  published_version: string | null
  draft_spec_hash: string | null
}

export interface AgentDetail extends AgentSummary {
  published: { agent_id: string; version: string; spec_id: string; published_at: string; published_by?: string } | null
  draft: { version: string; spec_hash: string; updated_at: string } | null
  has_unpublished_changes: boolean
  published_spec_hash: string | null
}

export interface ModelCfg {
  provider?: string
  name?: string
  temperature?: number
  max_tokens?: number
  base_url?: string
  secret_ref?: string
  [key: string]: unknown
}

export interface SupportedModel {
  id: string
  provider: string
  name: string
  label: string
  description?: string
  default_temperature: number
  default_max_tokens: number
  enabled: boolean
  base_url?: string
  secret_ref?: string
  created_at?: string
  updated_at?: string
}

export interface PromptCfg {
  name?: string
  template?: string
  variables?: string[]
  [key: string]: unknown
}

export interface StateChannel {
  name: string
  type: string
  reducer?: string
  default?: unknown
  description?: string
  [key: string]: unknown
}

export interface BranchRule {
  when?: string
  to?: string
  priority?: number
  [key: string]: unknown
}

export interface SpecNode {
  id: string
  type: string
  title?: string
  description?: string
  model?: string | null
  prompt?: string | null
  tools?: string[]
  middleware?: string[]
  rules?: BranchRule[]
  default?: string | null
  mode?: string | null
  template?: string
  prompt_template?: string
  response_schema?: Record<string, unknown> | null
  timeout_seconds?: number | null
  max_iterations?: number | null
  queue?: string
  reason?: string
  message?: string
  cases?: BranchRule[]
  [key: string]: unknown
}

export interface SpecEdge {
  from: string
  to?: string | BranchRule[]
  when?: string
  default?: string
  /** 线条类型（bezier 为默认；smoothstep / straight / step） */
  type?: string
  [key: string]: unknown
}

export interface ToolDef {
  id: string
  name?: string
  description?: string
  type?: string
  config?: Record<string, unknown>
  input_schema?: Record<string, unknown>
  timeout_seconds?: number | null
  retry?: Record<string, unknown> | null
  consequential?: boolean
  approval_required?: boolean
  enabled?: boolean
  ref?: string
  ref_version?: number | null
  overrides?: Record<string, unknown>
  [key: string]: unknown
}

export interface AgentSpecDoc {
  schema_version?: string
  agent?: { id?: string; name?: string; description?: string; tags?: string[]; default_language?: string; [key: string]: unknown }
  models?: Record<string, ModelCfg>
  prompts?: Record<string, PromptCfg>
  state?: { channels?: StateChannel[]; context_schema?: Record<string, unknown>; [key: string]: unknown }
  graph?: { entry?: string; entry_edge_type?: string; recursion_limit?: number | null; nodes?: SpecNode[]; edges?: SpecEdge[]; [key: string]: unknown }
  tools?: ToolDef[]
  middleware?: Array<{ type: string; [key: string]: unknown }>
  retrievers?: Array<Record<string, unknown>>
  memory?: Record<string, unknown>
  interrupts?: Record<string, unknown>
  guardrails?: Record<string, unknown>
  metadata?: Record<string, unknown>
  runtime?: { durability?: string; recursion_limit?: number | null; run_timeout_seconds?: number; max_concurrency?: number; [key: string]: unknown }
  [key: string]: unknown
}

export interface Finding {
  severity: string
  code: string
  path: string
  message: string
}

export interface ValidateResult {
  ok: boolean
  spec_hash?: string
  compiler_version?: string
  errors: Finding[]
  warnings: Finding[]
  findings: Finding[]
}

export interface SpecResponse {
  agent_id: string
  version: string
  status: string
  spec: AgentSpecDoc
  spec_hash: string
  updated_at: string
  validation?: Record<string, unknown>
}

export interface VersionSummary {
  spec_id: string
  agent_id: string
  version: string
  status: string
  spec_hash: string
  compiler_version?: string
  created_at: string
  updated_at: string
  is_current?: boolean
}

export interface VersionList {
  agent_id: string
  published_version: string | null
  versions: VersionSummary[]
}

export interface DiffChange {
  path: string
  kind: string
  before: unknown
  after: unknown
}

export interface DiffResult {
  agent_id: string
  from: { version: string; spec_hash: string }
  to: { version: string; spec_hash: string }
  changes: DiffChange[]
  count: number
}

export interface Session {
  session_id: string
  thread_id: string
  agent_id: string
  agent_version: string
  mode: string
  user_id?: string
  tenant_id?: string
  channel?: string
  source: string
  status: string
  created_at: string
}

export interface JsonSchemaProperty {
  type?: string
  title?: string
  description?: string
  default?: unknown
  anyOf?: Array<{ type?: string }>
}

export interface JsonSchema {
  type?: string
  properties?: Record<string, JsonSchemaProperty>
  required?: string[]
  [key: string]: unknown
}

export interface InterruptPayload {
  interrupt_id: string
  value: { kind?: string; prompt?: string; node_id?: string; [key: string]: unknown }
  response_schema?: JsonSchema | null
}

export interface MessageItem {
  role: string
  content: string
  type?: string
  id?: string
  [key: string]: unknown
}

export interface RunRecord {
  run_id: string
  thread_id: string
  session_id?: string
  status: string
  input?: unknown
  output?: { messages?: MessageItem[]; approval?: Record<string, unknown>; [key: string]: unknown } | null
  interrupts?: InterruptPayload[]
  usage?: Record<string, number>
  error?: { code?: string; message?: string } | null
  trace?: Record<string, unknown>
  created_at: string
  updated_at?: string
}

export interface CheckpointSnapshot {
  thread_id: string
  checkpoint_id: string
  values: { messages?: MessageItem[]; [key: string]: unknown }
  next: string[]
  interrupts: InterruptPayload[]
  metadata: { step?: number; [key: string]: unknown }
}

export interface EvalDataset {
  dataset_id: string
  agent_id: string
  name: string
  description: string
  item_count?: number
  created_at: string
}

export interface EvalItem {
  item_id: string
  dataset_id: string
  input: unknown
  expected_output: unknown
  metadata: Record<string, unknown>
  source_trace_id: string
  created_at: string
}

export interface EvalStatus {
  reserved: boolean
  phase: number
  runner_available: boolean
  datasets: number
  experiments: number
  isolation: { source: string; channel: string }
}
