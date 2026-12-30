import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { describe, expect, it } from 'vitest'

import { installFetch } from '../../test/mockApi'
import VersionsPage from './VersionsPage'

const AGENT_ID = 'agt_v'

const detail = {
  agent_id: AGENT_ID, name: '版本Agent', description: '', tags: [],
  created_at: 't', updated_at: 't', published_version: '1.0.1', draft_spec_hash: 'h3',
  published: { agent_id: AGENT_ID, version: '1.0.1', spec_id: 's2', published_at: 't' },
  draft: { version: 'draft', spec_hash: 'h3', updated_at: 't' },
  has_unpublished_changes: true, published_spec_hash: 'h2',
}

const versions = {
  agent_id: AGENT_ID,
  published_version: '1.0.1',
  versions: [
    { spec_id: 's2', agent_id: AGENT_ID, version: '1.0.1', status: 'published', spec_hash: 'h2', created_at: 't', updated_at: 't', is_current: true },
    { spec_id: 's1', agent_id: AGENT_ID, version: '1.0.0', status: 'archived', spec_hash: 'h1', created_at: 't', updated_at: 't', is_current: false },
  ],
}

const diff = {
  agent_id: AGENT_ID,
  from: { version: '1.0.1', spec_hash: 'h2' },
  to: { version: 'draft', spec_hash: 'h3' },
  count: 1,
  changes: [{ path: 'prompts[p_system].template', kind: 'change', before: 'old', after: 'new' }],
}

function renderPage() {
  return render(
    <MemoryRouter initialEntries={[`/agents/${AGENT_ID}/versions`]}>
      <Routes>
        <Route path="/agents/:agentId/versions" element={<VersionsPage />} />
      </Routes>
    </MemoryRouter>,
  )
}

describe('VersionsPage 版本与发布', () => {
  it('AC-P2-03/04/08: 展示版本列表与差异，支持发布与回滚', async () => {
    const { calls } = installFetch([
      { method: 'GET', match: `/agents/${AGENT_ID}/versions`, handler: () => ({ body: versions }) },
      { method: 'GET', match: `/agents/${AGENT_ID}/diff`, handler: () => ({ body: diff }) },
      { method: 'GET', match: `/agents/${AGENT_ID}`, handler: () => ({ body: detail }) },
      { method: 'POST', match: `/agents/${AGENT_ID}/publish`, handler: () => ({ body: { version: '1.0.2', spec_hash: 'h3', published_at: 't' } }) },
      { method: 'POST', match: `/agents/${AGENT_ID}/rollback`, handler: () => ({ body: { version: '1.0.0' } }) },
    ])
    renderPage()
    await waitFor(() => expect(screen.getAllByText('v1.0.0').length).toBeGreaterThan(0))
    expect(screen.getAllByText('v1.0.1').length).toBeGreaterThan(0)
    await waitFor(() => expect(screen.getByTestId('diff-list')).toHaveTextContent('prompts[p_system].template'))
    expect(screen.getByTestId('diff-list')).toHaveTextContent('new')

    fireEvent.click(screen.getByTestId('publish-draft'))
    await waitFor(() => expect(screen.getByTestId('versions-message')).toHaveTextContent('1.0.2'))
    expect(calls.some((c) => c.method === 'POST' && c.url.includes('/publish'))).toBe(true)

    fireEvent.click(screen.getByTestId('rollback-1.0.0'))
    await waitFor(() => expect(calls.some((c) => c.method === 'POST' && c.url.includes('/rollback'))).toBe(true))
  })
})
