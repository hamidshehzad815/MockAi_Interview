import { useEffect, useState } from 'react'
import { api } from './api'
import { History } from './pages/History'
import { Interview } from './pages/Interview'
import { ReportPage } from './pages/Report'
import { Setup } from './pages/Setup'
import { href, useRoute } from './router'
import type { Health } from './types'

const PROVIDER_LABEL: Record<string, string> = {
  gemini: 'Gemini',
  openai_compatible: 'OpenAI-compatible',
}

export function App() {
  const route = useRoute()
  const [health, setHealth] = useState<Health | null>(null)
  const [offline, setOffline] = useState(false)

  useEffect(() => {
    api
      .health()
      .then((h) => {
        setHealth(h)
        setOffline(false)
      })
      .catch(() => setOffline(true))
  }, [route.page])

  return (
    <div className="app">
      <header className="topbar">
        <a className="brand" href={href({ page: 'setup' })}>
          <img src="/favicon.svg" alt="" width={28} height={28} />
          <span>AI Mock Interviewer</span>
        </a>
        <nav className="nav">
          <a className={route.page === 'setup' ? 'active' : ''} href={href({ page: 'setup' })}>
            New interview
          </a>
          <a className={route.page === 'history' ? 'active' : ''} href={href({ page: 'history' })}>
            History
          </a>
        </nav>
        {health && (
          <span
            className={`status ${health.llm_configured ? 'ok' : 'warn'}`}
            title="The model used for questions and scoring"
          >
            {health.llm_configured
              ? `${PROVIDER_LABEL[health.llm_provider] ?? health.llm_provider} · ${health.llm_model}`
              : 'No model set up'}
          </span>
        )}
      </header>

      {offline && (
        <div className="banner error" role="alert">
          Can't reach the app's server. Start it with <code>uv run python -m app</code> in the{' '}
          <code>backend</code> folder, then reload this page.
        </div>
      )}
      {health && !health.llm_configured && (
        <div className="banner warn" role="status">
          No model is set up yet. Add your <code>GEMINI_API_KEY</code> to the <code>.env</code> file
          (or set up Ollama, see <code>.env.example</code>) and restart the server.
        </div>
      )}

      <main className="main">
        {route.page === 'setup' && <Setup />}
        {route.page === 'history' && <History />}
        {route.page === 'interview' && <Interview key={route.id} id={route.id} />}
        {route.page === 'report' && <ReportPage key={route.id} id={route.id} />}
      </main>

      <footer className="footer">
        Runs on your computer. Only the model you chose sees your answers, after personal details
        are removed from documents.
      </footer>
    </div>
  )
}
