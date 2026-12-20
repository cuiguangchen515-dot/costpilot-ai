import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { Layout } from './components/Layout'
import { AIDesign } from './pages/AIDesign'
import { Dashboard } from './pages/Dashboard'
import { ImportProject } from './pages/ImportProject'
import { NewProject } from './pages/NewProject'
import { PCBView } from './pages/PCBView'
import { ProjectDetail } from './pages/ProjectDetail'
import { SchematicView } from './pages/SchematicView'
import { lazy, Suspense } from 'react'
const Studio = lazy(() => import("./studio/Studio"))
const ValidationReport = lazy(() => import('./pages/ValidationReport').then(m => ({ default:m.ValidationReport })))

const Explorer=lazy(() => import('./stage84/Explorer').then(m=>({default:m.Explorer})))
const Optimization=lazy(() => import('./pages/Optimization').then(m => ({default:m.Optimization})))
const CostAnalysis=lazy(() => import('./pages/CostAnalysis').then(m => ({default:m.CostAnalysis})))
export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/studio" element={<Suspense fallback={<p>正在启动设计工作台…</p>}><Studio integrated /></Suspense>} />
        <Route element={<Layout />}>
          <Route path="/" element={<Dashboard />} />
          <Route path="/new" element={<NewProject />} />
          <Route path="/import" element={<ImportProject />} />
          <Route path="/ai-design" element={<AIDesign />} />
          <Route path="/schematic" element={<SchematicView />} />
          <Route path="/pcb" element={<PCBView />} />
          <Route path="/layers" element={<Suspense fallback={<p>正在读取工程…</p>}><Explorer /></Suspense>} />
          <Route path="/optimization" element={<Suspense fallback={<p>正在读取方案…</p>}><Optimization /></Suspense>} />
          <Route path="/cost" element={<Suspense fallback={<p>正在读取方案…</p>}><CostAnalysis /></Suspense>} />
          <Route path="/validation" element={<Suspense fallback={<p>正在读取验证记录…</p>}><ValidationReport /></Suspense>} />
          <Route path="/projects/:id" element={<ProjectDetail />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
