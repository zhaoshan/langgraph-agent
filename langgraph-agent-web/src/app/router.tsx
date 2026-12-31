import { BrowserRouter, Route, Routes } from 'react-router-dom'

import AgentsPage from '../features/agents/AgentsPage'
import BuildPage from '../features/build/BuildPage'
import EvalPage from '../features/eval/EvalPage'
import PlaygroundPage from '../features/playground/PlaygroundPage'
import ResourcesPage from '../features/resources/ResourcesPage'
import VersionsPage from '../features/versions/VersionsPage'
import AppLayout from './AppLayout'

export function AppRoutes() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route path="/" element={<AgentsPage />} />
        <Route path="/resources" element={<ResourcesPage />} />
        <Route path="/agents/:agentId/build" element={<BuildPage />} />
        <Route path="/agents/:agentId/playground" element={<PlaygroundPage />} />
        <Route path="/agents/:agentId/versions" element={<VersionsPage />} />
        <Route path="/agents/:agentId/eval" element={<EvalPage />} />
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
