import { ArrowRight, Dumbbell, Plus, Trash2 } from 'lucide-react'
import { type FormEvent, useEffect, useState } from 'react'
import { api, ApiError } from '../api'
import { dateTime, GOOD_SCORE, levelLabel, LEVELS, sectionLabel, tryCount } from '../format'
import { href, navigate } from '../router'
import type { DrillSummary, Level, Topic, WeakQuestion } from '../types'

const SHOWN_WEAK = 5

export function Practice() {
  const [weak, setWeak] = useState<WeakQuestion[] | null>(null)
  const [drills, setDrills] = useState<DrillSummary[] | null>(null)
  const [showAll, setShowAll] = useState(false)
  const [starting, setStarting] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    Promise.all([api.weakQuestions(), api.drills()])
      .then(([w, d]) => {
        // Questions already being practised are in the list of drills.
        setWeak(w.filter((q) => q.drill_id === null))
        setDrills(d)
      })
      .catch((e) => setError(e instanceof ApiError ? e.message : 'Could not load your questions.'))
  }, [])

  async function practise(q: WeakQuestion) {
    setStarting(q.thread_id)
    setError(null)
    try {
      const drill = await api.drillFromInterview(q.session_id, q.thread_id)
      navigate({ page: 'drill', id: drill.id })
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'The question could not be opened.')
      setStarting(null)
    }
  }

  async function remove(drill: DrillSummary) {
    if (!window.confirm("Delete this question and all your tries? This can't be undone.")) return
    try {
      await api.removeDrill(drill.id)
      setDrills((list) => (list ?? []).filter((d) => d.id !== drill.id))
      // A weak question goes back to the first list.
      setWeak((await api.weakQuestions()).filter((q) => q.drill_id === null))
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'It could not be deleted.')
    }
  }

  const shownWeak = showAll ? (weak ?? []) : (weak ?? []).slice(0, SHOWN_WEAK)

  return (
    <div className="stack practice">
      <div>
        <h1>Practice</h1>
        <p className="muted">
          One question at a time. Answer it, get your score right away, and try again until it's
          strong.
        </p>
      </div>
      {error && (
        <p className="banner error" role="alert">
          {error}
        </p>
      )}
      {weak === null && !error && (
        <p className="progress">
          <span className="spinner" /> Loading…
        </p>
      )}

      {weak !== null && (
        <section className="stack">
          <div>
            <h2>Your weak questions</h2>
            <p className="small muted">
              From your interviews, weakest first: answers that scored 3 / 5 or lower.
            </p>
          </div>
          {weak.length === 0 ? (
            <p className="card small muted">
              None right now. After an interview, answers worth practicing show up here.
            </p>
          ) : (
            <ul className="history">
              {shownWeak.map((q) => (
                <li key={q.thread_id} className="history-item">
                  <span className="score">{q.score} / 5</span>
                  <span className="history-main">
                    <strong>{q.question}</strong>
                    <span className="small muted">
                      {q.topic} · {levelLabel(q.level)} · {sectionLabel(q.section)}
                    </span>
                  </span>
                  <button
                    type="button"
                    className="button secondary"
                    disabled={starting !== null}
                    onClick={() => void practise(q)}
                  >
                    {starting === q.thread_id ? (
                      <span className="spinner" />
                    ) : (
                      <Dumbbell className="icon" aria-hidden="true" />
                    )}
                    Practice
                  </button>
                </li>
              ))}
            </ul>
          )}
          {weak.length > SHOWN_WEAK && !showAll && (
            <button type="button" className="link-button small" onClick={() => setShowAll(true)}>
              Show all {weak.length}
            </button>
          )}
        </section>
      )}

      <NewQuestion onError={setError} />

      {drills !== null && drills.length > 0 && (
        <section className="stack">
          <h2>Questions you're practicing</h2>
          <ul className="history">
            {drills.map((d) => (
              <li key={d.id} className="history-item">
                <a href={href({ page: 'drill', id: d.id })} className="history-main">
                  <strong>{d.question}</strong>
                  <span className="small muted">
                    {d.topic} · {levelLabel(d.level)}
                    {d.attempt_count > 0 && ` · ${tryCount(d.attempt_count)}`} ·{' '}
                    {dateTime(d.updated_at)}
                  </span>
                </a>
                <Scores drill={d} />
                <a className="button secondary" href={href({ page: 'drill', id: d.id })}>
                  {d.attempt_count > 0 ? 'Continue' : 'Answer'}
                </a>
                <button
                  type="button"
                  className="button ghost"
                  aria-label={`Delete the question: ${d.question}`}
                  title="Delete"
                  onClick={() => void remove(d)}
                >
                  <Trash2 className="icon" aria-hidden="true" />
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}

/** "1 → 4 / 5": where it started and the best so far. */
function Scores({ drill }: { drill: DrillSummary }) {
  const start = drill.original_score ?? drill.first_score
  if (drill.best_score === null) return <span className="state">Not tried yet</span>
  return (
    <>
      <span className="score" aria-label={`Started at ${start}, best ${drill.best_score} out of 5`}>
        {start} <ArrowRight className="icon" aria-hidden="true" /> {drill.best_score}{' '}
        <span className="muted">/ 5</span>
      </span>
      {drill.best_score >= GOOD_SCORE && <span className="state done">Strong now</span>}
    </>
  )
}

function NewQuestion({ onError }: { onError: (message: string | null) => void }) {
  const [topics, setTopics] = useState<Topic[]>([])
  const [topic, setTopic] = useState('')
  const [level, setLevel] = useState<Level>('beginner')
  const [behavioral, setBehavioral] = useState(false)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api.topics().then(setTopics).catch(() => setTopics([]))
  }, [])

  async function create(event: FormEvent) {
    event.preventDefault()
    if (!topic.trim()) {
      onError('Enter a topic or role first.')
      return
    }
    setBusy(true)
    onError(null)
    try {
      const drill = await api.newDrill(topic.trim(), level, behavioral)
      navigate({ page: 'drill', id: drill.id })
    } catch (e) {
      onError(e instanceof ApiError ? e.message : 'The question could not be written.')
      setBusy(false)
    }
  }

  return (
    <form className="card stack" onSubmit={create}>
      <h2>A new question</h2>
      <label className="field">
        <span className="field-label">Topic or role</span>
        <input
          value={topic}
          maxLength={200}
          placeholder="Frontend developer"
          onChange={(e) => setTopic(e.target.value)}
        />
      </label>
      <div className="chips">
        {topics.map((t) => (
          <button
            type="button"
            key={t.slug}
            className={`chip ${topic === t.title ? 'selected' : ''}`}
            onClick={() => setTopic(t.title)}
          >
            {t.title}
          </button>
        ))}
      </div>
      <div className="new-question-options">
        <Choice
          label="Level"
          name="drill-level"
          value={level}
          options={LEVELS.map((l) => ({ value: l.value, label: l.label }))}
          onChange={(v) => setLevel(v as Level)}
        />
        <Choice
          label="Kind of question"
          name="drill-kind"
          value={behavioral ? 'behavioral' : 'skills'}
          options={[
            { value: 'skills', label: 'Skills' },
            { value: 'behavioral', label: 'Past situations' },
          ]}
          onChange={(v) => setBehavioral(v === 'behavioral')}
        />
      </div>
      <div className="actions">
        <button className="button primary" disabled={busy}>
          {busy ? (
            <>
              <span className="spinner light" /> Writing a question…
            </>
          ) : (
            <>
              <Plus className="icon" aria-hidden="true" /> Get a question
            </>
          )}
        </button>
      </div>
    </form>
  )
}

function Choice({
  label,
  name,
  value,
  options,
  onChange,
}: {
  label: string
  name: string
  value: string
  options: { value: string; label: string }[]
  onChange: (value: string) => void
}) {
  return (
    <fieldset className="choice">
      <legend className="field-label">{label}</legend>
      <div className="choice-options">
        {options.map((o) => (
          <label key={o.value} className={o.value === value ? 'selected' : ''}>
            <input
              type="radio"
              name={name}
              checked={o.value === value}
              onChange={() => onChange(o.value)}
            />
            {o.label}
          </label>
        ))}
      </div>
    </fieldset>
  )
}
