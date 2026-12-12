import { ArrowLeft, ArrowUp, ChevronDown, RotateCcw } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api, ApiError } from '../api'
import { AttemptFeedback } from '../components/AttemptFeedback'
import { ScoreSteps } from '../components/ScoreSteps'
import { dateTime, duration, GOOD_SCORE, levelLabel, scoreChange, sectionLabel } from '../format'
import { href } from '../router'
import type { Drill } from '../types'

const MAX_CHARS = 8000
const MAX_SECONDS = 24 * 60 * 60

export function DrillPage({ id }: { id: string }) {
  const [drill, setDrill] = useState<Drill | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [answering, setAnswering] = useState(true)
  const [draft, setDraft] = useState('')
  const [scoring, setScoring] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const startedWriting = useRef<number | null>(null)
  const justScored = useRef(false)
  const result = useRef<HTMLHeadingElement>(null)

  useEffect(() => {
    api
      .drill(id)
      .then((d) => {
        setDrill(d)
        setAnswering(d.attempts.length === 0)
      })
      .catch((e) => setLoadError(e instanceof ApiError ? e.message : 'Could not load the question.'))
  }, [id])

  // After scoring, continue from the result (keyboard and screen readers).
  useEffect(() => {
    if (!answering && justScored.current) {
      justScored.current = false
      result.current?.focus()
    }
  }, [answering])

  async function send() {
    const text = draft.trim()
    if (!text || scoring) return
    const started = startedWriting.current
    const seconds = started === null ? null : Math.min(MAX_SECONDS, (Date.now() - started) / 1000)
    setScoring(true)
    setError(null)
    try {
      setDrill(await api.drillAnswer(id, text, seconds))
      setDraft('')
      setAnswering(false)
      justScored.current = true
    } catch (e) {
      // The answer stays in the box, so it can be sent again.
      setError(e instanceof ApiError ? e.message : 'Your answer could not be scored.')
    } finally {
      setScoring(false)
    }
  }

  function tryAgain() {
    startedWriting.current = null
    setError(null)
    setAnswering(true)
  }

  if (loadError) {
    return (
      <div className="card stack">
        <p className="error-text">{loadError}</p>
        <a className="button secondary" href={href({ page: 'practice' })}>
          Back to practice
        </a>
      </div>
    )
  }
  if (!drill) {
    return (
      <p className="progress">
        <span className="spinner" /> Loading…
      </p>
    )
  }

  const latest = drill.attempts.at(-1)
  const earlier = answering ? drill.attempts : drill.attempts.slice(0, -1)
  const tries = drill.attempts.map((a) => a.score)

  return (
    <div className="stack drill">
      <a className="link-button small" href={href({ page: 'practice' })}>
        <ArrowLeft className="icon" aria-hidden="true" /> Practice
      </a>

      <section className="card stack">
        <p className="small muted">
          {drill.topic} · {levelLabel(drill.level)} · {sectionLabel(drill.section)} · difficulty{' '}
          {drill.difficulty} of 5{!drill.topic_tuned && ' · less tested topic'}
        </p>
        <h1 className="drill-question">{drill.question}</h1>
        {(drill.original_score !== null || drill.attempts.length > 0) && (
          <ScoreSteps original={drill.original_score} tries={tries} />
        )}
        {drill.session_id && (
          <p className="small">
            <a href={href({ page: 'report', id: drill.session_id })}>See the interview report</a>
          </p>
        )}
      </section>

      {answering ? (
        <form
          className="composer drill-composer"
          onSubmit={(e) => {
            e.preventDefault()
            void send()
          }}
        >
          <textarea
            value={draft}
            maxLength={MAX_CHARS}
            rows={8}
            autoFocus
            disabled={scoring}
            aria-label="Your answer"
            placeholder="Type your answer as you would say it…"
            onChange={(e) => {
              startedWriting.current ??= Date.now()
              setDraft(e.target.value)
            }}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) {
                e.preventDefault()
                void send()
              }
            }}
          />
          <div className="composer-bar">
            <span className="small muted">
              <kbd>Ctrl</kbd>/<kbd>⌘</kbd> + <kbd>Enter</kbd> to send
            </span>
            <button className="button primary" disabled={!draft.trim() || scoring}>
              {scoring ? (
                <>
                  <span className="spinner light" /> Scoring…
                </>
              ) : (
                <>
                  Get my score <ArrowUp className="icon" aria-hidden="true" />
                </>
              )}
            </button>
          </div>
        </form>
      ) : (
        latest && (
          <section className="card stack">
            <div className="row spread">
              <div>
                <h2 ref={result} tabIndex={-1}>
                  This try: {latest.score} / 5
                </h2>
                <p className="small muted">{scoreChange(drill.original_score, tries)}</p>
              </div>
              <button type="button" className="button primary" onClick={tryAgain}>
                <RotateCcw className="icon" aria-hidden="true" /> Try again
              </button>
            </div>
            {latest.score >= GOOD_SCORE && (
              <p className="banner ok">
                A strong answer.
                {drill.source === 'interview' && ' This question is off your list of weak questions.'}
              </p>
            )}
            <AttemptFeedback key={latest.id} attempt={latest} />
          </section>
        )
      )}
      {error && (
        <p className="banner error" role="alert">
          {error}
        </p>
      )}

      {earlier.length > 0 && (
        <section className="stack">
          <h2>{answering ? 'Your tries' : 'Earlier tries'}</h2>
          {earlier
            .map((a, i) => ({ a, n: i + 1 }))
            .reverse()
            .map(({ a, n }) => (
              <details key={a.id} className="question-card">
                <summary>
                  <span className="q-number">{n}</span>
                  <span className="small muted">
                    {dateTime(a.at)}
                    {a.seconds !== null && ` · ${duration(a.seconds)} writing`}
                  </span>
                  <span className="q-bands">
                    <span className="score">{a.score} / 5</span>
                  </span>
                  <ChevronDown className="icon chevron" aria-hidden="true" />
                </summary>
                <div className="q-body">
                  <AttemptFeedback attempt={a} />
                </div>
              </details>
            ))}
        </section>
      )}
    </div>
  )
}
