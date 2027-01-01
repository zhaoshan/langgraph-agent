// AC-FE-04：全局导航与 Agent 上下文栏/Tabs 拆分、Agent 切换保留当前 tab
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { describe, expect, it } from 'vitest'

import { installFetch } from '../test/mockApi'
import AgentLayout from './AgentLayout'
import AppLayout from './AppLayout'

function detailOf(agentId: string, name: string) {
  return {
    agent_id: agentId,
    name,
    description: '',
    tags: [],
    created_at: 't',
    updated_at: 't',
    published_version: '1.0.0',
    published: { agent_id: agentId, version: '1.0.0', spec_id: 's', published_at: 't' },
    draft: { version: 'draft', spec_hash: 'h', updated_at: 't' },
    has_unpublished_changes: false,
    published_spec_hash: 'h',
  }
}

function LocationSpy() {
  const loc = useLocation()
  return <div data-testid="location-spy">{loc.pathname}{loc.search}</div>
}

describe('全局 / Agent 布局拆分', () => {
  it('AC-FE-04: 全局侧栏只放全局入口；Agent 上下文栏 + Tabs 切换与 Agent 切换器保持当前 tab', async () => {
    installFetch([
      { method: 'GET', match: /\/agents\/agt_a$/, handler: () => ({ body: detailOf('agt_a', 'Agent A') }) },
      { method: 'GET', match: /\/agents\/agt_b$/, handler: () => ({ body: detailOf('agt_b', 'Agent B') }) },
      {
        method: 'GET',
        match: /\/agents$/,
        handler: () => ({
          body: {
            agents: [
              { agent_id: 'agt_a', name: 'Agent A', description: '', tags: [], created_at: 't', updated_at: 't', published_version: '1.0.0', draft_spec_hash: 'h' },
              { agent_id: 'agt_b', name: 'Agent B', description: '', tags: [], created_at: 't', updated_at: 't', published_version: '1.0.0', draft_spec_hash: 'h' },
            ],
          },
        }),
      },
    ])
    localStorage.clear()
    sessionStorage.clear()
    render(
      <MemoryRouter initialEntries={['/agents/agt_a/playground']}>
        <Routes>
          <Route element={<AppLayout />}>
            <Route path="/agents/:agentId" element={<AgentLayout />}>
              <Route path="build" element={<div data-testid="page-build">build-page</div>} />
              <Route path="playground" element={<div data-testid="page-playground">playground-page</div>} />
              <Route path="versions" element={<div data-testid="page-versions">versions-page</div>} />
              <Route path="eval" element={<div data-testid="page-eval">eval-page</div>} />
            </Route>
          </Route>
        </Routes>
      </MemoryRouter>,
    )

    // 进入 Agent 路由默认自动折叠全局侧栏（图标轨）；展开后只展示全局入口，不混入 Agent 专属菜单
    expect(screen.getByTestId('global-nav').className).toContain('w-[56px]')
    expect(screen.getByTestId('nav-agents')).toHaveAttribute('aria-label', 'Agents')
    for (const key of ['tools', 'knowledge', 'mcp', 'skills', 'memory']) {
      expect(screen.getByTestId(`nav-resources-${key}`)).toHaveAttribute('aria-label')
    }
    fireEvent.click(screen.getByTestId('global-nav-toggle'))
    const globalNav = screen.getByTestId('global-nav')
    expect(globalNav).toHaveTextContent('Agents')
    expect(globalNav).toHaveTextContent('资源中心')
    expect(globalNav).toHaveTextContent('工具')
    expect(globalNav).toHaveTextContent('知识库')
    expect(globalNav).toHaveTextContent('MCP 服务器')
    expect(globalNav).toHaveTextContent('技能')
    expect(globalNav).toHaveTextContent('长期记忆')
    expect(screen.getByTestId('nav-resources-knowledge')).toHaveAttribute('href', '/resources?category=knowledge&from=agent:agt_a')
    expect(globalNav).not.toHaveTextContent('构建工作台')
    expect(globalNav).not.toHaveTextContent('版本与发布')
    fireEvent.click(screen.getByTestId('global-nav-toggle'))
    expect(globalNav.className).toContain('w-[56px]')

    // Agent 上下文栏与 Tabs
    await waitFor(() => expect(screen.getByTestId('agent-context-name')).toHaveTextContent('Agent A'))
    expect(screen.getByTestId('agent-tabs')).toHaveTextContent('构建')
    expect(screen.getByTestId('agent-tab-playground')).toHaveAttribute('aria-current', 'page')
    expect(screen.getByTestId('page-playground')).toBeInTheDocument()

    // 切换 tab 保持同一 Agent
    fireEvent.click(screen.getByTestId('agent-tab-build'))
    expect(await screen.findByTestId('page-build')).toBeInTheDocument()
    expect(screen.getByTestId('agent-tab-build')).toHaveAttribute('aria-current', 'page')

    // 通过 Agent 切换器切换到另一 Agent，并保持当前 tab（build）
    fireEvent.click(screen.getByTestId('agent-switcher'))
    await waitFor(() => expect(screen.getByTestId('agent-switcher-menu')).toBeInTheDocument())
    fireEvent.click(await screen.findByTestId('agent-switch-agt_b'))
    await waitFor(() => expect(screen.getByTestId('agent-context-name')).toHaveTextContent('Agent B'))
    expect(screen.getByTestId('page-build')).toBeInTheDocument()
    expect(screen.getByTestId('agent-tab-build')).toHaveAttribute('aria-current', 'page')

    // 最近访问 Agent 进入全局侧栏底部（最多 3 个，最近优先）
    fireEvent.click(screen.getByTestId('global-nav-toggle'))
    await waitFor(() => expect(screen.getByTestId('recent-agents')).toHaveTextContent('Agent B'))
    expect(screen.getByTestId('recent-agent-agt_b')).toHaveAttribute('href', '/agents/agt_b')
    expect(screen.getByTestId('recent-agent-agt_a')).toHaveAttribute('href', '/agents/agt_a')
  })

  it('AC-FE-03: 资源分类切换写入 URL query 并高亮当前分类，深链刷新保持分类', async () => {
    localStorage.clear()
    sessionStorage.clear()
    render(
      <MemoryRouter initialEntries={['/resources?category=knowledge']}>
        <Routes>
          <Route element={<AppLayout />}>
            <Route path="/resources" element={<LocationSpy />} />
          </Route>
        </Routes>
      </MemoryRouter>,
    )
    await waitFor(() => expect(screen.getByTestId('nav-resources-knowledge')).toHaveAttribute('aria-current', 'page'))
    expect(screen.getByTestId('location-spy')).toHaveTextContent('/resources?category=knowledge')
    fireEvent.click(screen.getByTestId('nav-resources-tools'))
    expect(screen.getByTestId('location-spy')).toHaveTextContent('/resources?category=tools')
    expect(screen.getByTestId('nav-resources-tools')).toHaveAttribute('aria-current', 'page')
    expect(screen.getByTestId('nav-resources-knowledge')).not.toHaveAttribute('aria-current')
  })
})
