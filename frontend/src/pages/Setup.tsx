import { type FormEvent, useEffect, useState } from 'react'
import { api, ApiError } from '../api'
import { DocumentUpload } from '../components/DocumentUpload'
import { LEVELS } from '../format'
import { navigate } from '../router'
import type { Level, PreparedDocument, Topic, TopicCheck } from '../types'

export function Setup() {
  const [level, setLevel] = useState<Level>('beginner')
  const [topic, setTopic] = useState('')
  const [topics, setTopics] = useState<Topic[]>([])
  const [check, setCheck] = useState<TopicCheck | null>(null)
  const [resume, setResume] = useState<PreparedDocument | null>(null)
  const [job, setJob] = useState<PreparedDocument | null>(null)
  const [knownNames, setKnownNames] = useState('')
  const [softTimer, setSoftTimer] = useState(false)
  const [disablePaste, setDisablePaste] = useState(false)
  const [uploading, setUploading] = useState(0)
  const [starting, setStarting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api.topics().then(setTopics).catch(() => setTopics([]))
  }, [])

  useEffect(() => {
    const value = topic.trim()
    if (!value) return
    const timer = window.setTimeout(() => {
      api.checkTopic(value).then(setCheck).catch(() => setCheck(null))
    }, 300)
    return () => window.clearTimeout(timer)
  }, [topic])

  const shownCheck = topic.trim() ? check : null
  const onBusy = (busy: boolean) => setUploading((n) => n + (busy ? 1 : -1))

  async function start(event: FormEvent) {
    event.preventDefault()
    if (!topic.trim()) {
      setError('Enter a topic or role first.')
      return
    }
    setError(null)
    setStarting(true)
    try {
      const view = await api.start({
        level,
        topic: topic.trim(),
        resume_markdown: resume?.markdown ?? null,
        job_posting_markdown: job?.markdown ?? null,
        profile: resume?.profile ?? null,
        job: job?.job ?? null,
        options: { soft_timer: softTimer, disable_paste: disablePaste },
      })
      navigate({ page: 'interview', id: view.id })
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'The interview could not be started.')
      setStarting(false)
    }
  }

  return (
    <form className="stack setup" onSubmit={start}>
      <section className="hero">
        <h1>Practice an interview</h1>
        <p className="muted">
          Pick a level and a topic. You'll get a realistic interview with follow-up questions,
          then an honest report with quotes from your answers and what to improve.
        </p>
      </section>

      <section className="card stack">
        <h2>1. Your level</h2>
        <div className="level-grid" role="radiogroup" aria-label="Level">
          {LEVELS.map((l) => (
            <label key={l.value} className={`level-option ${level === l.value ? 'selected' : ''}`}>
              <input
                type="radio"
                name="level"
                value={l.value}
                checked={level === l.value}
                onChange={() => setLevel(l.value)}
              />
              <strong>{l.label}</strong>
              <span className="small muted">{l.hint}</span>
            </label>
          ))}
        </div>
      </section>

      <section className="card stack">
        <h2>2. Topic or role</h2>
        <label className="field">
          <span className="small muted">Any role or topic, for example "backend developer".</span>
          <input
            className="big-input"
            value={topic}
            maxLength={200}
            placeholder="e.g. Frontend developer"
            onChange={(e) => setTopic(e.target.value)}
            autoFocus
          />
        </label>
        <div className="chips">
          {topics.map((t) => (
            <button
              type="button"
              key={t.slug}
              className={`chip ${shownCheck?.title === t.title ? 'selected' : ''}`}
              onClick={() => setTopic(t.title)}
            >
              {t.title}
            </button>
          ))}
        </div>
        {shownCheck && (
          <p className={`small ${shownCheck.tuned ? 'ok-text' : 'muted'}`}>
            {shownCheck.tuned
              ? `✓ Tuned topic: ${shownCheck.title}. Questions follow a topic guide.`
              : "This topic isn't one of the tuned ones yet, so questions and scores are less tested. It still works."}
          </p>
        )}
      </section>

      <section className="card stack">
        <h2>3. Documents</h2>
        <p className="muted small">
          Optional. Files are read on this computer. Your name, email, phone, address and links
          are removed before anything is sent to the model, and you can check the result.
        </p>
        <label className="field">
          <span className="small">Other names to hide (optional, comma separated)</span>
          <input
            value={knownNames}
            maxLength={500}
            placeholder="e.g. your full name as written, a nickname"
            onChange={(e) => setKnownNames(e.target.value)}
          />
        </label>
        <DocumentUpload
          docType="resume"
          knownNames={knownNames}
          value={resume}
          onChange={setResume}
          onBusy={onBusy}
        />
        <DocumentUpload
          docType="job_posting"
          knownNames={knownNames}
          value={job}
          onChange={setJob}
          onBusy={onBusy}
        />
      </section>

      <section className="card stack">
        <h2>4. Options</h2>
        <label className="check">
          <input type="checkbox" checked={softTimer} onChange={(e) => setSoftTimer(e.target.checked)} />
          <span>
            <strong>Show a timer</strong>
            <span className="small muted"> · shows how long you've been answering; it never cuts you off</span>
          </span>
        </label>
        <label className="check">
          <input
            type="checkbox"
            checked={disablePaste}
            onChange={(e) => setDisablePaste(e.target.checked)}
          />
          <span>
            <strong>Type every answer</strong>
            <span className="small muted"> · pasting is turned off, like a real conversation</span>
          </span>
        </label>
      </section>

      {error && (
        <p className="banner error" role="alert">
          {error}
        </p>
      )}

      <div className="actions">
        <button className="button primary big" disabled={starting || uploading > 0}>
          {starting ? (
            <>
              <span className="spinner light" /> Preparing your interview…
            </>
          ) : (
            'Start interview'
          )}
        </button>
        {uploading > 0 && <span className="small muted">Waiting for the document…</span>}
      </div>
    </form>
  )
}
