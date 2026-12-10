import { MessagesSquare, Plus, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, ApiError } from '../api'
import { dateTime, levelLabel, stateLabel } from '../format'
import { href } from '../router'
import type { SessionSummary } from '../types'

export function History() {
  const [items, setItems] = useState<SessionSummary[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api
      .list()
      .then(setItems)
      .catch((e) => setError(e instanceof ApiError ? e.message : 'Could not load your history.'))
  }, [])

  async function remove(item: SessionSummary) {
    if (!window.confirm(`Delete the "${item.topic}" interview and its report? This can't be undone.`)) {
      return
    }
    try {
      await api.remove(item.id)
      setItems((list) => (list ?? []).filter((i) => i.id !== item.id))
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'The interview could not be deleted.')
    }
  }

  return (
    <div className="stack">
      <div className="row spread">
        <h1>Your interviews</h1>
        <a className="button primary" href="#/">
          <Plus className="icon" aria-hidden="true" /> New interview
        </a>
      </div>
      <p className="small muted">Saved only on this computer, in the project's data folder.</p>
      {error && <p className="banner error">{error}</p>}
      {items === null && !error && (
        <p className="progress">
          <span className="spinner" /> Loading…
        </p>
      )}
      {items?.length === 0 && (
        <div className="card center">
          <MessagesSquare size={28} className="muted" aria-hidden="true" />
          <h3>Start your first interview</h3>
          <p className="small muted">Your interviews and reports will be listed here.</p>
          <a className="button primary" href="#/">
            <Plus className="icon" aria-hidden="true" /> New interview
          </a>
        </div>
      )}
      {items && items.length > 0 && (
        <ul className="history">
          {items.map((item) => {
            const done = item.state === 'report'
            const target = done ? href({ page: 'report', id: item.id }) : href({ page: 'interview', id: item.id })
            return (
              <li key={item.id} className="history-item">
                <a href={target} className="history-main">
                  <strong>{item.topic}</strong>
                  <span className="small muted">
                    {levelLabel(item.level)} · {dateTime(item.created_at)}
                  </span>
                </a>
                {item.overall_score !== null && (
                  <span className="score" aria-label={`Overall score ${item.overall_score} out of 100`}>
                    {item.overall_score} <span className="muted">/ 100</span>
                  </span>
                )}
                <span className={`state ${done ? 'done' : ''}`}>{stateLabel(item.state)}</span>
                <a className="button secondary" href={target}>
                  {done ? 'View report' : 'Continue'}
                </a>
                <button
                  type="button"
                  className="button ghost"
                  aria-label={`Delete the ${item.topic} interview`}
                  title="Delete"
                  onClick={() => void remove(item)}
                >
                  <Trash2 className="icon" aria-hidden="true" />
                </button>
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}
