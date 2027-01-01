import { BrowserRouter, Route, Routes } from 'react-router-dom'

import AgentOverviewPage from '../features/agents/AgentOverviewPage'
import AgentsPage from '../features/agents/AgentsPage'
import BuildPage from '../features/build/BuildPage'
import EvalPage from '../features/eval/EvalPage'
import PlaygroundPage from '../features/playground/PlaygroundPage'
import ResourcesPage from '../features/resources/ResourcesPage'
import VersionsPage from '../features/versions/VersionsPage'
import AgentLayout from './AgentLayout'
import AppLayout from './AppLayout'

export function AppRoutes() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route path="/" element={<AgentsPage />} />
        <Route path="/resources" element={<ResourcesPage />} />
        <Route path="/agents/:agentId" element={<AgentLayout />}>
          <Route index element={<AgentOverviewPage />} />
          <Route path="build" element={<BuildPage />} />
          <Route path="playground" element={<PlaygroundPage />} />
          <Route path="versions" element={<VersionsPage />} />
          <Route path="eval" element={<EvalPage />} />
        </Route>
      </Route>
    </Routes>
  )
}

export default function AppRouter() {
  return (
    <BrowserRouter>
      <AppRoutes />
    </BrowserRouter>
  )
}
