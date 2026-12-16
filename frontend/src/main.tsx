import React from 'react'
import { createRoot } from 'react-dom/client'
import { RouterProvider, createBrowserRouter } from 'react-router-dom'
import '@xyflow/react/dist/style.css'
import './index.css'
import Layout from './components/Layout'
import Dashboard from './pages/Dashboard'
import Workflows from './pages/Workflows'
import Studio from './pages/Studio'
import Agents from './pages/Agents'
import Runs from './pages/Runs'
import RunDetail from './pages/RunDetail'
import Lab from './pages/Lab'
import Compare from './pages/Compare'
import Evals from './pages/Evals'
import Insights from './pages/Insights'
import Templates from './pages/Templates'
import Knowledge from './pages/Knowledge'
import Integrations from './pages/Integrations'
import AuthGate from './components/AuthGate'
import Security from './pages/Security'
import SettingsPage from './pages/Settings'
import { Empty } from './components/ui'

// A data router (not <BrowserRouter>) so Studio can block navigation away from unsaved work with useBlocker.
const router = createBrowserRouter([{
  element: <Layout />,
  children: [
    { index: true, element: <Dashboard /> },
    { path: 'workflows', element: <Workflows /> },
    { path: 'workflows/:id', element: <Studio /> },
    { path: 'agents', element: <Agents /> },
    { path: 'runs', element: <Runs /> },
    { path: 'runs/:id', element: <RunDetail /> },
    { path: 'lab', element: <Lab /> },
    { path: 'compare', element: <Compare /> },
    { path: 'evals', element: <Evals /> },
    { path: 'insights', element: <Insights /> },
    { path: 'templates', element: <Templates /> },
    { path: 'knowledge', element: <Knowledge /> },
    { path: 'security', element: <Security /> },
    { path: 'integrations', element: <Integrations /> },
    { path: 'settings', element: <SettingsPage /> },
    { path: '*', element: <Empty title="Page not found">That route does not exist.</Empty> },
  ],
}])

createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <AuthGate><RouterProvider router={router} /></AuthGate>
  </React.StrictMode>,
)
