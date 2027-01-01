import { useMemo, useRef, useState } from 'react'

import { ApiError } from '../../shared/api/client'
import type { AgentSpecDoc } from '../../shared/api/types'
import { createAgent } from './api'
import ModalShell from './ModalShell'

function errText(e: unknown): string {
  if (e instanceof ApiError) return `${e.code}: ${e.message}`
  return e instanceof Error ? e.message : String(e)
}

function parseSpec(text: string): { spec?: AgentSpecDoc; error?: string } {
  if (!text.trim()) return { error: '请粘贴或选择 Agent JSON' }
  try {
    const parsed = JSON.parse(text) as unknown
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return { error: '顶层必须是 AgentSpec JSON 对象' }
    return { spec: parsed as AgentSpecDoc }
  } catch (e) {
    return { error: `JSON 格式无效：${e instanceof Error ? e.message : String(e)}` }
  }
}

export default function ImportAgentModal({ onClose, onCreated }: {
  onClose: () => void
  onCreated: (agentId: string) => void
}) {
  const [text, setText] = useState('')
  const [fileName, setFileName] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const fileRef = useRef<HTMLInputElement>(null)

  const parsed = useMemo(() => parseSpec(text), [text])
  const spec = parsed.spec
  const specAgent = spec?.agent as { name?: string; description?: string } | undefined
  const summary = useMemo(() => {
    if (!spec) return null
    return [
      { label: '模型', n: Object.keys(spec.models ?? {}).length },
      { label: '提示词', n: Object.keys(spec.prompts ?? {}).length },
      { label: '节点', n: spec.graph?.nodes?.length ?? 0 },
      { label: '边', n: spec.graph?.edges?.length ?? 0 },
      { label: '工具', n: spec.tools?.length ?? 0 },
    ]
  }, [spec])

  const loadFile = (file: File | undefined) => {
    if (!file) return
    setFileName(file.name)
    setError('')
    const reader = new FileReader()
    reader.onload = () => setText(typeof reader.result === 'string' ? reader.result : '')
    reader.onerror = () => setError('读取文件失败')
    reader.readAsText(file)
  }

  const submit = async () => {
    if (busy) return
    const result = parseSpec(text)
    if (!result.spec) {
      setError(result.error ?? 'JSON 格式无效')
      return
    }
    const imported = result.spec
    const agentMeta = imported.agent as { name?: string; description?: string } | undefined
    const fallbackName = fileName.replace(/\.json$/i, '') || '导入的 Agent'
    setBusy(true)
    setError('')
    try {
      const agent = await createAgent({
        name: (agentMeta?.name ?? '').trim() || fallbackName,
        description: (agentMeta?.description ?? '').trim(),
        spec: imported,
      })
      onCreated(agent.agent_id)
    } catch (e) {
      setError(errText(e))
      setBusy(false)
    }
  }

  return (
    <ModalShell
      title="从 JSON 导入 Agent"
      description="粘贴 AgentSpec JSON 或选择 .json 文件；校验通过后保存为草稿并进入构建工作台编辑。"
      width="w-[640px]"
      onClose={onClose}
      testId="import-agent-modal"
    >
      <form
        data-testid="import-agent-form"
        className="mt-4 flex flex-col gap-3"
        onSubmit={(e) => { e.preventDefault(); void submit() }}
      >
        <textarea
          data-testid="import-agent-json"
          className="h-[220px] w-full resize-y rounded-lg border border-[var(--line-strong)] bg-[var(--bg)] p-3 font-mono text-[13px] leading-relaxed text-[var(--ink)] outline-none focus:border-[var(--primary)]"
          placeholder='粘贴 AgentSpec JSON…（例如 {"schema_version":"1.0","agent":{"name":"…"},"graph":{...}}）'
          spellCheck={false}
          value={text}
          onChange={(e) => { setText(e.target.value); setError('') }}
        />
        <div className="flex flex-wrap items-center gap-2 text-[13px] text-[var(--muted)]">
          <input
            ref={fileRef}
            data-testid="import-agent-file"
            type="file"
            accept=".json,application/json"
            className="hidden"
            onChange={(e) => loadFile(e.target.files?.[0])}
          />
          <button
            type="button"
            className="h-[30px] cursor-pointer rounded-md border border-[var(--line-strong)] bg-[var(--surface)] px-2.5 text-[13px] text-[var(--ink-2)] hover:bg-[var(--bg)]"
            onClick={() => fileRef.current?.click()}
          >
            选择文件…
          </button>
          {fileName ? <span className="truncate font-mono text-[12px]">{fileName}</span> : null}
          {text && !parsed.spec && parsed.error ? <span className="text-[12px] text-rose-600">{parsed.error}</span> : null}
        </div>

        {spec && summary ? (
          <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3" data-testid="import-preview">
            <div className="text-[13px] font-semibold text-emerald-700">
              校验通过 · {specAgent?.name?.trim() || fileName.replace(/\.json$/i, '') || '未命名 Agent'}
            </div>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {summary.map((item) => (
                <span key={item.label} className="rounded bg-white/75 px-1.5 py-0.5 text-[12px] text-emerald-800">
                  {item.label} <b className="font-mono">{item.n}</b>
                </span>
              ))}
            </div>
          </div>
        ) : null}

        {error ? <div role="alert" className="rounded-md bg-rose-50 px-3 py-2 text-[13px] text-rose-700">{error}</div> : null}

        <div className="flex items-center justify-end gap-2 border-t border-[var(--line)] pt-4">
          <button type="button" data-testid="import-agent-cancel" className="h-[34px] cursor-pointer rounded-md border border-[var(--line-strong)] px-3.5 text-[14px] text-[var(--ink-2)] hover:bg-[var(--bg)]" onClick={onClose}>取消</button>
          <button type="submit" data-testid="import-agent-submit" disabled={!text.trim() || busy} className="h-[34px] cursor-pointer rounded-md bg-[var(--primary)] px-4 text-[14px] font-medium text-white disabled:cursor-not-allowed disabled:opacity-50">
            {busy ? '导入中…' : '导入并进入编辑'}
          </button>
        </div>
      </form>
    </ModalShell>
  )
}
