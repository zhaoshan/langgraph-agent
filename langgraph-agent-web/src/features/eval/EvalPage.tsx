import { useCallback, useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'

import { JsonTextarea } from '../../shared/ui/JsonTextarea'
import { F, TextInput } from '../../shared/ui/fields'
import type { EvalDataset, EvalItem, EvalStatus } from '../../shared/api/types'
import { addDatasetItem, createDataset, getEvalStatus, listDatasetItems, listDatasets } from './api'

const btnPrimary = 'inline-flex h-[30px] cursor-pointer items-center rounded-md bg-[var(--primary)] px-3 text-[13px] font-medium text-white disabled:opacity-50'
const btnGhost = 'inline-flex h-[30px] cursor-pointer items-center rounded-md border border-[var(--line-strong)] px-2.5 text-[13px] text-[var(--ink-2)] hover:bg-[var(--bg)]'

export default function EvalPage() {
  const { agentId } = useParams<{ agentId: string }>()
  const [status, setStatus] = useState<EvalStatus | null>(null)
  const [datasets, setDatasets] = useState<EvalDataset[]>([])
  const [selectedId, setSelectedId] = useState('')
  const [items, setItems] = useState<EvalItem[]>([])
  const [createOpen, setCreateOpen] = useState(false)
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [itemInput, setItemInput] = useState<unknown>({ messages: [{ role: 'user', content: '你好' }] })
  const [itemExpected, setItemExpected] = useState<unknown>({ must_contain: ['echo'] })
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    try {
      const [st, ds] = await Promise.all([getEvalStatus(), listDatasets(agentId)])
      setStatus(st)
      setDatasets(ds.datasets)
      setSelectedId((prev) => (prev && ds.datasets.some((d) => d.dataset_id === prev) ? prev : ds.datasets[0]?.dataset_id ?? ''))
    } catch (e) { setError(String(e)) }
  }, [agentId])

  useEffect(() => { void load() }, [load])

  useEffect(() => {
    if (!selectedId) { setItems([]); return }
    void listDatasetItems(selectedId).then((res) => setItems(res.items)).catch((e) => setError(String(e)))
  }, [selectedId])

  const create = async () => {
    if (!name.trim()) return
    try {
      const ds = await createDataset({ agent_id: agentId ?? '', name: name.trim(), description })
      setName(''); setDescription(''); setCreateOpen(false); setSelectedId(ds.dataset_id)
      await load()
    } catch (e) { setError(String(e)) }
  }

  const addItem = async () => {
    if (!selectedId) return
    try {
      await addDatasetItem(selectedId, { input: itemInput, expected_output: itemExpected, metadata: { origin: 'manual' } })
      const res = await listDatasetItems(selectedId)
      setItems(res.items)
    } catch (e) { setError(String(e)) }
  }

  const selected = datasets.find((d) => d.dataset_id === selectedId)

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex flex-none flex-wrap items-center gap-2 border-b border-[var(--line)] bg-[var(--surface)] px-4 py-2.5">
        <div className="min-w-0">
          <h2 className="text-[15px] font-semibold text-[var(--ink)]">评测中心（阶段 5 预留）</h2>
          <p className="truncate text-[12px] text-[var(--muted)]">
            数据集/条目可先行沉淀；runner、评分器、实验与发布门禁在阶段 5 实现
            {status ? `（reserved=${String(status.reserved)}，phase=${status.phase}，isolation.source=${status.isolation.source}）` : ''}
          </p>
        </div>
      </div>
      {error ? <div role="alert" className="flex-none border-b border-[var(--line)] bg-rose-50 px-4 py-2 text-[13px] text-rose-700">{error}</div> : null}

      <div className="flex min-h-0 flex-1 flex-col overflow-y-auto lg:flex-row lg:overflow-hidden">
        <section className="flex max-h-[42vh] w-full flex-none flex-col border-b border-[var(--line)] bg-[var(--surface)] lg:max-h-none lg:w-[320px] lg:border-b-0 lg:border-r">
          <div className="flex flex-none items-center justify-between border-b border-[var(--line)] px-3 py-2.5">
            <div className="flex items-center gap-2">
              <span className="text-[14px] font-semibold">数据集</span>
              <span className="rounded-full bg-[var(--bg)] px-1.5 text-[11px] text-[var(--muted)]">{datasets.length}</span>
            </div>
            <button type="button" data-testid="eval-new-dataset" className={btnPrimary} onClick={() => setCreateOpen((v) => !v)}>＋ 新建</button>
          </div>
          {createOpen ? (
            <div className="flex flex-none flex-col gap-2 border-b border-[var(--line)] bg-[var(--bg)] p-3" data-testid="eval-dataset-form">
              <F label="数据集名称"><TextInput value={name} onChange={setName} placeholder="数据集名称" /></F>
              <F label="描述"><TextInput value={description} onChange={setDescription} placeholder="描述" /></F>
              <div className="flex justify-end gap-2">
                <button type="button" className={btnGhost} onClick={() => setCreateOpen(false)}>取消</button>
                <button type="button" data-testid="create-dataset" className={btnPrimary} disabled={!name.trim()} onClick={() => void create()}>创建数据集</button>
              </div>
            </div>
          ) : null}
          <div className="flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto p-2" data-testid="eval-datasets">
            {datasets.map((d) => (
              <button
                key={d.dataset_id}
                type="button"
                data-testid={`eval-dataset-${d.dataset_id}`}
                className={`flex cursor-pointer flex-col gap-0.5 rounded-lg border px-2.5 py-2 text-left text-[13px] ${selectedId === d.dataset_id ? 'border-[var(--primary-line)] bg-[var(--primary-weak)]' : 'border-transparent hover:border-[var(--line)] hover:bg-[var(--bg)]'}`}
                onClick={() => setSelectedId(d.dataset_id)}
              >
                <span className={`truncate font-medium ${selectedId === d.dataset_id ? 'text-[var(--primary)]' : 'text-[var(--ink)]'}`}>{d.name}</span>
                <span className="truncate font-mono text-[11px] text-[var(--muted)]">{d.dataset_id}</span>
              </button>
            ))}
            {!datasets.length ? <div className="px-2 py-4 text-[13px] leading-relaxed text-[var(--muted)]">暂无数据集。点击右上角「＋ 新建」创建评测数据集。</div> : null}
          </div>
        </section>

        <main className="min-w-0 flex-1 overflow-y-auto bg-[var(--bg)] p-4">
          {selectedId ? (
            <div className="mx-auto flex max-w-[900px] flex-col gap-4" data-testid="eval-dataset-detail">
              <div className="flex items-start justify-between gap-2 border-b border-[var(--line)] pb-3">
                <div>
                  <h3 className="text-[16px] font-semibold text-[var(--ink)]">{selected?.name ?? selectedId}</h3>
                  <div className="mt-0.5 font-mono text-[12px] text-[var(--muted)]">{selectedId}</div>
                </div>
                <span className="rounded-full border border-[var(--line)] px-2 py-0.5 text-[11px] text-[var(--muted)]">{items.length} 条条目</span>
              </div>
              <section className="rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4">
                <h4 className="mb-2 text-[14px] font-semibold">条目列表</h4>
                <div className="flex flex-col gap-1" data-testid="eval-items">
                  {items.map((it) => (
                    <div key={it.item_id} className="rounded-md bg-[var(--bg)] p-2 font-mono text-[12px]">
                      {it.item_id}: input={JSON.stringify(it.input)} expected={JSON.stringify(it.expected_output)}
                    </div>
                  ))}
                  {!items.length ? <div className="text-[13px] text-[var(--muted)]">暂无条目</div> : null}
                </div>
              </section>
              <section className="rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4">
                <h4 className="mb-3 text-[14px] font-semibold">添加条目</h4>
                <div className="mb-3 grid grid-cols-1 gap-2 md:grid-cols-2">
                  <F label="input（JSON）"><JsonTextarea value={itemInput} onChange={setItemInput} rows={4} /></F>
                  <F label="expected_output（JSON）"><JsonTextarea value={itemExpected} onChange={setItemExpected} rows={4} /></F>
                </div>
                <button type="button" data-testid="eval-add-item" className={btnPrimary} onClick={() => void addItem()}>添加条目</button>
              </section>
            </div>
          ) : (
            <div className="mx-auto flex max-w-[640px] flex-col items-start gap-2 pt-6 text-[14px] text-[var(--muted)]">
              <div className="text-[16px] font-semibold text-[var(--ink)]">评测数据集</div>
              <div className="leading-relaxed">选择左侧数据集查看条目，或新建数据集沉淀评测样本。评测 runner / 评分器 / 实验对比在阶段 5 实现。</div>
            </div>
          )}
        </main>
      </div>
    </div>
  )
}
