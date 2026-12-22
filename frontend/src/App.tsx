import { Routes, Route } from 'react-router-dom'
import AppShell from './components/AppShell'
import Dashboard from './pages/Dashboard'
import NewRun from './pages/NewRun'
import PipelineView from './pages/PipelineView'

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<AppShell />}>
        <Route index element={<Dashboard />} />
        <Route path="new" element={<NewRun />} />
        <Route path="run/:threadId" element={<PipelineView />} />
      </Route>
    </Routes>
  )
}
