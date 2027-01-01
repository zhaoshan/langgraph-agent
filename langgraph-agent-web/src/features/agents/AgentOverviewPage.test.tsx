// AC-FE-09：Agent 概览页（默认落地页）展示发布状态/草稿状态/最近版本与快捷操作
import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { describe, expect, it } from 'vitest'

import { installFetch } from '../../test/mockApi'
import AgentOverviewPage from './AgentOverviewPage'

describe('AgentOverviewPage', () => {
  it('AC-FE-09: 展示 Agent 概览、版本与快捷入口', async () => {
    installFetch([
      {
        method: 'GET',
        match: /\/agents\/agt_o$/,
        handler: () => ({
          body: {
            agent_id: 'agt_o', name: '概览 Agent', description: '描述', tags: ['demo'],
            created_at: 't', updated_at: 't', published_version: '1.0.0',
            published: { agent_id: 'agt_o', version: '1.0.0', spec_id: 's', published_at: 't' },
            draft: { version: 'draft', spec_hash: 'draft-hash', updated_at: 't' },
            has_unpublished_changes: true, published_spec_hash: 'h',
          },
        }),
      },
      {
        method: 'GET',
        match: /\/threads\?agent_id=agt_o$/,
        handler: () => ({ body: { threads: [{ session_id: 'ses_1', thread_id: 'thr_1', agent_id: 'agt_o', agent_version: 'draft', mode: 'draft', source: 'manual', status: 'active', created_at: 't' }] } }),
      },
      {
        method: 'GET',
        match: /\/threads\/thr_1\/runs$/,
        handler: () => ({ body: { runs: [{ run_id: 'run_1', thread_id: 'thr_1', status: 'success', created_at: '2026-01-02T00:00:00Z' }] } }),
      },
      {
        method: 'GET',
        match: /\/agents\/agt_o\/versions$/,
        handler: () => ({
          body: {
            agent_id: 'agt_o', published_version: '1.0.0',
            versions: [{ spec_id: 's', agent_id: 'agt_o', version: '1.0.0', status: 'published', spec_hash: 'h', created_at: 't', updated_at: 't', is_current: true }],
          },
        }),
      },
    ])
    render(
      <MemoryRouter initialEntries={['/agents/agt_o']}>
        <Routes>
          <Route path="/agents/:agentId" element={<AgentOverviewPage />} />
        </Routes>
      </MemoryRouter>,
    )
    await waitFor(() => expect(screen.getByTestId('agent-overview')).toHaveTextContent('概览 Agent'))
    expect(screen.getByTestId('agent-overview')).toHaveTextContent('v1.0.0')
    expect(screen.getByTestId('agent-overview')).toHaveTextContent('有未发布更改')
    expect(screen.getByTestId('overview-go-build')).toHaveAttribute('href', '/agents/agt_o/build')
    expect(screen.getByTestId('overview-versions')).toHaveTextContent('v1.0.0')
    await waitFor(() => expect(screen.getByTestId('overview-recent-runs')).toHaveTextContent('run_1'))
    expect(screen.getByTestId('overview-recent-runs')).toHaveTextContent('thread=thr_1')
    expect(screen.getByTestId('overview-recent-runs')).toHaveTextContent('success')
  })
})
