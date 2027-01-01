import { useEffect, useState } from 'react'

import type { SupportedModel } from '../../../shared/api/types'
import { F, Select, TextInput } from '../../../shared/ui/fields'
import { listSupportedModels } from '../../platform'
import type { ModuleProps } from './types'

function catalogIdOf(cfg: { provider?: string; name?: string }, catalog: SupportedModel[]): string {
  const matched = catalog.find((m) => m.provider === cfg.provider && m.name === cfg.name)
  return matched?.id ?? ''
}

export default function BasicsModule({ spec, update }: ModuleProps) {
  const [catalog, setCatalog] = useState<SupportedModel[]>([])
  const [catalogLoading, setCatalogLoading] = useState(true)
  const [catalogError, setCatalogError] = useState('')

  useEffect(() => {
    let alive = true
    void (async () => {
      try {
        const res = await listSupportedModels()
        if (!alive) return
        setCatalog((res.models ?? []).filter((m) => m.enabled !== false))
        setCatalogError('')
      } catch (e) {
        if (!alive) return
        setCatalogError(e instanceof Error ? e.message : String(e))
      } finally {
        if (alive) setCatalogLoading(false)
      }
    })()
    return () => { alive = false }
  }, [])

  const agent = spec.agent ?? {}
  const models = spec.models ?? {}

  const setModelCfg = (key: string, patch: Record<string, unknown>) => {
    update((d) => {
      d.models = { ...(d.models ?? {}), [key]: { ...(d.models?.[key] ?? {}), ...patch } }
    })
  }

  const catalogModelPatch = (m: SupportedModel): Record<string, unknown> => {
    const patch: Record<string, unknown> = {
      provider: m.provider,
      name: m.name,
      temperature: m.default_temperature,
      max_tokens: m.default_max_tokens,
    }
    if (m.base_url) patch.base_url = m.base_url
    if (m.secret_ref) patch.secret_ref = m.secret_ref
    return patch
  }

  const applyCatalogModel = (key: string, modelId: string) => {
    const m = catalog.find((item) => item.id === modelId)
    if (!m) return
    update((d) => {
      const next: Record<string, unknown> = { ...(d.models?.[key] ?? {}), ...catalogModelPatch(m) }
      if (!m.base_url) delete next.base_url
      if (!m.secret_ref) delete next.secret_ref
      d.models = { ...(d.models ?? {}), [key]: next }
    })
  }


  return (
    <div className="min-h-0 flex-1 overflow-y-auto bg-[var(--bg)] p-4">
      <div className="flex max-w-[920px] flex-col gap-4">
        <section className="rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4">
          <h2 className="mb-1 text-[15px] font-semibold text-[var(--ink)]">基础信息</h2>
          <p className="mb-3 text-[13px] text-[var(--muted)]">Agent 的名称、描述与语言；这些字段用于列表展示和 trace 元数据。</p>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            <F label="名称">
              <TextInput
                testId="agent-name"
                value={agent.name ?? ''}
                onChange={(v) => update((d) => { d.agent = { ...(d.agent ?? {}), name: v } })}
              />
            </F>
            <F label="默认语言">
              <TextInput value={agent.default_language ?? 'zh-CN'} onChange={(v) => update((d) => { d.agent = { ...(d.agent ?? {}), default_language: v } })} />
            </F>
            <F label="描述" full>
              <TextInput rows={2} value={agent.description ?? ''} onChange={(v) => update((d) => { d.agent = { ...(d.agent ?? {}), description: v } })} />
            </F>
            <F label="标签" hint="逗号分隔" full>
              <TextInput
                value={(agent.tags ?? []).join(', ')}
                onChange={(v) => update((d) => { d.agent = { ...(d.agent ?? {}), tags: v.split(',').map((s) => s.trim()).filter(Boolean) } })}
              />
            </F>
            <F label="Agent ID" hint="只读">
              <TextInput mono readOnly value={agent.id ?? ''} />
            </F>
          </div>
        </section>

        <section className="rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4">
          <div className="mb-3">
            <h2 className="text-[15px] font-semibold text-[var(--ink)]">模型</h2>
            <p className="mt-0.5 text-[13px] text-[var(--muted)]">
              节点通过 model 键引用 `spec.models`（默认预置 default / fast）。每个模型键从系统维护的「支持的模型」目录选择具体模型；如需新模型键，在图编排的节点模型选择器中直接选择系统模型，会自动创建/复用一个模型键。
            </p>
          </div>

          {catalogError ? (
            <div className="mb-3 rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-[13px] text-rose-700" data-testid="catalog-error">
              系统模型目录加载失败：{catalogError}
            </div>
          ) : null}

          <div className="flex flex-col gap-2">
            {Object.entries(models).map(([key, cfg]) => {
              const matchedId = catalogIdOf(cfg, catalog)
              const unmatched = !catalogLoading && !catalogError && catalog.length > 0 && !matchedId
              return (
                <div key={key} className="rounded-lg border border-[var(--line)] bg-[var(--bg)] p-3">
                  <div className="mb-2 flex items-center justify-between gap-2">
                    <span className="font-mono text-[13px] font-medium text-[var(--ink-2)]">{key}</span>
                    <div className="flex items-center gap-2">
                      {unmatched ? (
                        <span className="rounded bg-[var(--warning-weak)] px-1.5 py-0.5 text-[12px] text-[var(--warning)]" data-testid={`model-unmatched-${key}`}>
                          当前模型不在系统支持列表中
                        </span>
                      ) : null}
                      <button className="text-[13px] text-rose-600 hover:underline" onClick={() => update((d) => { if (d.models) delete d.models[key] })}>删除</button>
                    </div>
                  </div>
                  <div className="flex flex-col gap-3">
                    <F label="系统模型" hint="从系统维护的支持模型目录选择">
                      <Select
                        testId={`model-catalog-${key}`}
                        value={matchedId}
                        disabled={catalogLoading || catalog.length === 0}
                        onChange={(v) => applyCatalogModel(key, v)}
                        options={[
                          ...(matchedId ? [] : [{ value: '', label: catalogLoading ? '加载中…' : '（请选择系统支持的模型）' }]),
                          ...catalog.map((m) => ({ value: m.id, label: `${m.label}（${m.provider}/${m.name}）` })),
                        ]}
                      />
                    </F>
                    <div className="grid grid-cols-2 gap-3">
                      <F label="Provider" hint="由系统模型目录带入">
                        <TextInput value={cfg.provider ?? ''} readOnly />
                      </F>
                      <F label="接口地址（base_url）" hint="由系统模型目录带入">
                        <TextInput mono readOnly value={cfg.base_url ?? ''} placeholder="默认使用 provider 官方端点" />
                      </F>
                    </div>
                    <div className="grid grid-cols-3 gap-3">
                      <F label="模型名" hint="由系统模型目录带入">
                        <TextInput mono readOnly value={cfg.name ?? ''} />
                      </F>
                      <F label="temperature" hint="运行时可覆盖目录默认值">
                        <TextInput
                          type="number"
                          value={String(cfg.temperature ?? 0.2)}
                          onChange={(v) => setModelCfg(key, { temperature: Number(v) })}
                        />
                      </F>
                      <F label="max_tokens" hint="运行时可覆盖目录默认值">
                        <TextInput
                          type="number"
                          value={String(cfg.max_tokens ?? 2048)}
                          onChange={(v) => setModelCfg(key, { max_tokens: Number(v) })}
                        />
                      </F>
                    </div>
                  </div>
                </div>
              )
            })}
            {!Object.keys(models).length ? <div className="text-[13px] text-[var(--muted)]">暂无模型配置（spec.models 为空）；可在图编排节点属性中选择系统模型自动创建。</div> : null}
          </div>
        </section>
      </div>
    </div>
  )
}
