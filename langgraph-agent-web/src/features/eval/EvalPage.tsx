import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'

import { JsonTextarea } from '../../shared/ui/JsonTextarea'
import type { EvalDataset, EvalItem, EvalStatus } from '../../shared/api/types'
import { addDatasetItem, createDataset, getEvalStatus, listDatasetItems, listDatasets } from './api'

const inputCls = 'rounded-md border border-[var(--line)] bg-white px-2 py-1.5 text-[13px]'

export default function EvalPage() {
  const { agentId } = useParams<{ agentId: string }>()
  const [status, setStatus] = useState<EvalStatus | null>(null)
  const [datasets, setDatasets] = useState<EvalDataset[]>([])
  const [selectedId, setSelectedId] = useState('')
  const [items, setItems] = useState<EvalItem[]>([])
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [itemInput, setItemInput] = useState<unknown>({ messages: [{ role: 'user', content: '你好' }] })
  const [itemExpected, setItemExpected] = useState<unknown>({ must_contain: ['echo'] })
  const [error, setError] = useState('')

  const load = async () => {
    try {
      const [st, ds] = await Promise.all([getEvalStatus(), listDatasets(agentId)])
      setStatus(st)
      setDatasets(ds.datasets)
      if (ds.datasets.length && !selectedId) setSelectedId(ds.datasets[0].dataset_id)
    } catch (e) {
      setError(String(e))
    }
  }

  useEffect(() => {
    void load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [agentId])

  useEffect(() => {
    if (!selectedId) { setItems([]); return }
    void listDatasetItems(selectedId).then((res) => setItems(res.items)).catch((e) => setError(String(e)))
  }, [selectedId])

  const create = async () => {
    if (!name.trim()) return
    try {
      const ds = await createDataset({ agent_id: agentId ?? '', name: name.trim(), description })
      setName('')
      setDescription('')
      setSelectedId(ds.dataset_id)
      await load()
    } catch (e) {
      setError(String(e))
    }
  }

  const addItem = async () => {
    if (!selectedId) return
    try {
      await addDatasetItem(selectedId, { input: itemInput, expected_output: itemExpected, metadata: { origin: 'manual' } })
      const res = await listDatasetItems(selectedId)
      setItems(res.items)
    } catch (e) {
      setError(String(e))
    }
  }

  return (
    <div className="mx-auto flex max-w-5xl flex-col gap-4 p-6">
      <header>
        <h1 className="text-[18px] font-semibold">评测中心（阶段 5 预留）</h1>
        <p className="text-[13px] text-[var(--ink-2)]">
          已预留数据模型与入口：数据集/条目可先行沉淀；评测 runner、评分器、实验与发布门禁在阶段 5 实现。
          {status ? `（reserved=${String(status.reserved)}，phase=${status.phase}，isolation.source=${status.isolation.source}）` : ''}
        </p>
      </header>
      {error ? <div className="rounded-md bg-rose-50 px-3 py-1.5 text-[12px] text-rose-700">{error}</div> : null}

      <section className="rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4">
        <h2 className="mb-2 text-[14px] font-semibold">数据集</h2>
        <div className="mb-3 flex flex-wrap gap-2">
          <input className={inputCls} placeholder="数据集名称" value={name} onChange={(e) => setName(e.target.value)} />
          <input className={inputCls} placeholder="描述" value={description} onChange={(e) => setDescription(e.target.value)} />
          <button data-testid="create-dataset" className="rounded-md bg-indigo-600 px-3 py-1.5 text-[13px] text-white" onClick={() => void create()}>
            创建数据集
          </button>
        </div>
        <div className="flex flex-wrap gap-2">
          {datasets.map((d) => (
            <button
              key={d.dataset_id}
              className={`rounded-md border px-2.5 py-1 text-[12px] ${selectedId === d.dataset_id ? 'border-indigo-300 bg-indigo-50 text-indigo-700' : 'border-[var(--line)]'}`}
              onClick={() => setSelectedId(d.dataset_id)}
            >
              {d.name}（{d.dataset_id}）
            </button>
          ))}
          {!datasets.length ? <span className="text-[12px] text-[var(--muted)]">暂无数据集</span> : null}
        </div>
      </section>

      {selectedId ? (
        <section className="rounded-xl border border-[var(--line)] bg-[var(--surface)] p-4">
          <h2 className="mb-2 text-[14px] font-semibold">条目（{items.length}）</h2>
          <div className="mb-3 grid grid-cols-1 gap-2 md:grid-cols-2">
            <label className="flex flex-col gap-1 text-[12px] text-[var(--ink-2)]">
              input（JSON）
              <JsonTextarea value={itemInput} onChange={setItemInput} rows={4} />
            </label>
            <label className="flex flex-col gap-1 text-[12px] text-[var(--ink-2)]">
              expected_output（JSON）
              <JsonTextarea value={itemExpected} onChange={setItemExpected} rows={4} />
            </label>
          </div>
          <button className="mb-3 rounded-md bg-indigo-600 px-3 py-1.5 text-[13px] text-white" onClick={() => void addItem()}>添加条目</button>
          <div className="flex flex-col gap-1">
            {items.map((it) => (
              <div key={it.item_id} className="rounded-md bg-slate-50 p-2 font-mono text-[11px]">
                {it.item_id}: input={JSON.stringify(it.input)} expected={JSON.stringify(it.expected_output)}
              </div>
            ))}
          </div>
        </section>
      ) : null}
    </div>
  )
}
