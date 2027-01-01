import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { describe, expect, it } from 'vitest'

import { installFetch } from '../../test/mockApi'
import EvalPage from './EvalPage'

const AGENT_ID = 'agt_eval'

describe('EvalPage（阶段 5 预留入口）', () => {
  it('AC-P2-10: 展示预留状态并可创建数据集与条目', async () => {
    const { calls } = installFetch([
      { method: 'GET', match: '/api/v1/eval/status', handler: () => ({ body: { reserved: true, phase: 5, runner_available: false, datasets: 0, experiments: 0, isolation: { source: 'eval', channel: 'eval' } } }) },
      { method: 'GET', match: '/api/v1/eval/datasets', handler: () => ({ body: { datasets: [] } }) },
      { method: 'POST', match: '/api/v1/eval/datasets', handler: () => ({ status: 201, body: { dataset_id: 'dset_1', agent_id: AGENT_ID, name: '回归集', description: '', created_at: 't' } }) },
      { method: 'GET', match: '/api/v1/eval/datasets/dset_1/items', handler: () => ({ body: { dataset_id: 'dset_1', items: [] } }) },
    ])
    render(
      <MemoryRouter initialEntries={[`/agents/${AGENT_ID}/eval`]}>
        <Routes>
          <Route path="/agents/:agentId/eval" element={<EvalPage />} />
        </Routes>
      </MemoryRouter>,
    )
    await waitFor(() => expect(screen.getByText(/reserved=true/)).toBeInTheDocument())
    fireEvent.click(screen.getByTestId('eval-new-dataset'))
    fireEvent.change(screen.getByPlaceholderText('数据集名称'), { target: { value: '回归集' } })
    fireEvent.click(screen.getByTestId('create-dataset'))
    await waitFor(() => expect(calls.some((c) => c.method === 'POST' && c.url.includes('/eval/datasets'))).toBe(true))
  })
})
