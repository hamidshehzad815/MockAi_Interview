import { Lock, Settings as SettingsIcon } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api } from './api'
import { Logo } from './components/Logo'
import { DrillPage } from './pages/DrillPage'
import { History } from './pages/History'
import { Interview } from './pages/Interview'
import { Practice } from './pages/Practice'
import { ProgressPage } from './pages/Progress'
import { ReportPage } from './pages/Report'
import { SETTINGS_CHANGED, SettingsPage } from './pages/Settings'
import { Setup } from './pages/Setup'
import { href, navigate, useRoute } from './router'
import type { Health } from './types'

export function App() {
  const route = useRoute()
  const [health, setHealth] = useState<Health | null>(null)
  const [offline, setOffline] = useState(false)
  const sentToSettings = useRef(false)

  const practising = route.page === 'practice' || route.page === 'drill'

  // First start without a model: go straight to Settings (once per launch).
  useEffect(() => {
    if (health && !health.llm_configured && !sentToSettings.current) {
      sentToSettings.current = true
      if (route.page === 'setup') navigate({ page: 'settings' })
    }
  }, [health, route.page])

  useEffect(() => {
    const refresh = () =>
      api
        .health()
        .then((h) => {
          setHealth(h)
          setOffline(false)
        })
        .catch(() => setOffline(true))
    void refresh()
    window.addEventListener(SETTINGS_CHANGED, refresh)
    return () => window.removeEventListener(SETTINGS_CHANGED, refresh)
  }, [route.page])

  return (
    <div className="app">
      <header className="topbar">
        <div className="topbar-inner">
          <a className="brand" href={href({ page: 'setup' })}>
            <Logo />
            <span>Mock Interviewer</span>
          </a>
          <nav className="nav" aria-label="Main">
            <a
              className={route.page === 'setup' ? 'active' : ''}
              aria-current={route.page === 'setup' ? 'page' : undefined}
              href={href({ page: 'setup' })}
            >
              New interview
            </a>
            <a
              className={practising ? 'active' : ''}
              aria-current={route.page === 'practice' ? 'page' : undefined}
              href={href({ page: 'practice' })}
            >
              Practice
            </a>
            <a
              className={route.page === 'progress' ? 'active' : ''}
              aria-current={route.page === 'progress' ? 'page' : undefined}
              href={href({ page: 'progress' })}
            >
              Progress
            </a>
            <a
              className={route.page === 'history' ? 'active' : ''}
              aria-current={route.page === 'history' ? 'page' : undefined}
              href={href({ page: 'history' })}
            >
              History
            </a>
            <a
              className={route.page === 'settings' ? 'active' : ''}
              aria-current={route.page === 'settings' ? 'page' : undefined}
              href={href({ page: 'settings' })}
            >
              <SettingsIcon className="icon" aria-hidden="true" /> Settings
            </a>
          </nav>
          {health && (
            <a
              href={href({ page: 'settings' })}
              className={`status ${health.llm_configured ? '' : 'warn'}`}
              title="The model that writes the questions and scores your answers"
            >
              <span className="dot" aria-hidden="true" />
              {health.llm_configured ? health.llm_model : 'No model set up'}
            </a>
          )}
        </div>
      </header>

      {offline && (
        <div className="banner error" role="alert">
          Can't reach the app's server. Restart the app (or, from the code, run{' '}
          <code>uv run python -m app</code> in the <code>backend</code> folder), then reload.
        </div>
      )}
      {health && !health.llm_configured && route.page !== 'settings' && (
        <div className="banner warn" role="status">
          No AI model is set up yet.{' '}
          <a href={href({ page: 'settings' })}>Open Settings</a> to add a free Gemini key or choose
          a model on this computer.
        </div>
      )}

      <main className="main">
        {route.page === 'setup' && <Setup />}
        {route.page === 'practice' && <Practice />}
        {route.page === 'drill' && <DrillPage key={route.id} id={route.id} />}
        {route.page === 'progress' && <ProgressPage />}
        {route.page === 'history' && <History />}
        {route.page === 'settings' && <SettingsPage />}
        {route.page === 'interview' && <Interview key={route.id} id={route.id} />}
        {route.page === 'report' && <ReportPage key={route.id} id={route.id} />}
      </main>

      <footer className="footer">
        <div className="footer-inner">
          <Lock className="icon" aria-hidden="true" />
          Runs on your computer. Only the model you chose sees your answers, after personal
          details are removed from documents.
        </div>
      </footer>
    </div>
  )
}
