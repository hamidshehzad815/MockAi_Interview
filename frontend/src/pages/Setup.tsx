import { ArrowRight, Check, Info, Lock, Minus } from 'lucide-react'
import { type FormEvent, useEffect, useState } from 'react'
import { api, ApiError } from '../api'
import { DocumentUpload } from '../components/DocumentUpload'
import { SkillPicker } from '../components/SkillPicker'
import { LEVELS, levelLabel } from '../format'
import { navigate } from '../router'
import type { Health, Level, Outline, PreparedDocument, Topic, TopicCheck } from '../types'

export function Setup() {
  const [level, setLevel] = useState<Level>('beginner')
  const [topic, setTopic] = useState('')
  const [topics, setTopics] = useState<Topic[]>([])
  const [check, setCheck] = useState<TopicCheck | null>(null)
  const [everything, setEverything] = useState(true)
  const [chosen, setChosen] = useState<string[]>([])
  const [outline, setOutline] = useState<Outline | null>(null)
  const [resume, setResume] = useState<PreparedDocument | null>(null)
  const [job, setJob] = useState<PreparedDocument | null>(null)
  const [knownNames, setKnownNames] = useState('')
  const [softTimer, setSoftTimer] = useState(false)
  const [disablePaste, setDisablePaste] = useState(false)
  const [uploading, setUploading] = useState(0)
  const [starting, setStarting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [health, setHealth] = useState<Health | null>(null)

  useEffect(() => {
    api.topics().then(setTopics).catch(() => setTopics([]))
    api.health().then(setHealth).catch(() => setHealth(null))
  }, [])

  useEffect(() => {
    const value = topic.trim()
    if (!value) return
    const timer = window.setTimeout(() => {
      api.checkTopic(value).then(setCheck).catch(() => setCheck(null))
    }, 300)
    return () => window.clearTimeout(timer)
  }, [topic])

  // The server decides the outline, so the summary always shows what will happen.
  const hasResume = resume !== null
  useEffect(() => {
    let current = true
    const timer = window.setTimeout(() => {
      api
        .outline(topic.trim(), everything ? [] : chosen, hasResume)
        .then((o) => current && setOutline(o))
        .catch(() => current && setOutline(null))
    }, 200)
    return () => {
      current = false
      window.clearTimeout(timer)
    }
  }, [topic, everything, chosen, hasResume])

  const shownCheck = topic.trim() ? check : null
  const offered = outline?.skills ?? []
  // A topic can rule out a skill picked earlier (it stays picked if the topic changes back).
  const judged = offered.filter((s) => s.available && chosen.includes(s.id))
  const noSkills = !everything && judged.length === 0
  const onBusy = (busy: boolean) => setUploading((n) => n + (busy ? 1 : -1))

  async function start(event: FormEvent) {
    event.preventDefault()
    if (!topic.trim()) {
      setError('Enter a topic or role first.')
      return
    }
    if (noSkills) {
      setError('Choose at least one skill to be judged on.')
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
        skills: everything ? null : judged.map((s) => s.id),
        options: { soft_timer: softTimer, disable_paste: disablePaste },
      })
      navigate({ page: 'interview', id: view.id })
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'The interview could not be started.')
      setStarting(false)
    }
  }

  return (
    <form className="setup" onSubmit={start}>
      <section className="hero">
        <span className="eyebrow">
          <Lock className="icon" aria-hidden="true" /> Free, open source, runs on your computer
        </span>
        <h1>Practice an interview</h1>
        <p className="muted">
          Pick a level and a topic. You'll get a realistic interview with follow-up questions,
          then an honest report with quotes from your answers and what to improve.
        </p>
      </section>

      <div className="setup-grid">
      <div className="stack">
      <section className="card stack">
        <div className="section-title">
          <span className="step">1</span>
          <h2>Your level</h2>
        </div>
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
        <div className="section-title">
          <span className="step">2</span>
          <h2>Topic or role</h2>
        </div>
        <label className="field">
          <span className="small muted">Any role or topic, for example "backend developer".</span>
          <input
            className="big-input"
            value={topic}
            maxLength={200}
            placeholder="Frontend developer"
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
          <p className={`small hint ${shownCheck.tuned ? 'ok-text' : 'muted'}`}>
            {shownCheck.tuned ? (
              <>
                <Check className="icon" aria-hidden="true" /> Tuned topic: {shownCheck.title}.
                Questions follow a topic guide.
              </>
            ) : (
              <>
                <Info className="icon" aria-hidden="true" /> Not a tuned topic yet, so questions
                and scores are less tested. It still works.
              </>
            )}
          </p>
        )}
      </section>

      <section className="card stack">
        <div className="section-title">
          <span className="step">3</span>
          <h2>What to judge</h2>
        </div>
        <SkillPicker
          everything={everything}
          onEverything={setEverything}
          skills={offered}
          chosen={chosen}
          onChosen={setChosen}
        />
      </section>

      <section className="card stack">
        <div className="section-title">
          <span className="step">4</span>
          <h2>Documents</h2>
          <span className="small muted">optional</span>
        </div>
        <p className="muted small">
          Files are read on this computer. Your name, email, phone, address and links are removed
          before anything is sent to the model, and you can check the result.
        </p>
        <label className="field">
          <span className="field-label">Other names to hide</span>
          <input
            value={knownNames}
            maxLength={500}
            placeholder="Your full name as written, a nickname (comma separated)"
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
          allowPaste
        />
      </section>

      <section className="card stack">
        <div className="section-title">
          <span className="step">5</span>
          <h2>Options</h2>
        </div>
        <label className="check">
          <input type="checkbox" checked={softTimer} onChange={(e) => setSoftTimer(e.target.checked)} />
          <span className="check-text">
            <span className="field-label">Show a timer</span>
            <span className="small muted">Shows how long you've been answering. It never cuts you off.</span>
          </span>
        </label>
        <label className="check">
          <input
            type="checkbox"
            checked={disablePaste}
            onChange={(e) => setDisablePaste(e.target.checked)}
          />
          <span className="check-text">
            <span className="field-label">Type every answer</span>
            <span className="small muted">Pasting is turned off, like a real conversation.</span>
          </span>
        </label>
      </section>

      </div>

      <aside className="summary card" aria-label="Your interview">
        <h3>Your interview</h3>
        <dl className="summary-list">
          <div>
            <dt>Level</dt>
            <dd>{levelLabel(level)}</dd>
          </div>
          <div>
            <dt>Topic</dt>
            <dd>
              {topic.trim() || <span className="muted">Not chosen yet</span>}
              {shownCheck && (
                <span className={`state ${shownCheck.tuned ? 'done' : ''}`}>
                  {shownCheck.tuned ? 'Tuned' : 'Less tested'}
                </span>
              )}
            </dd>
          </div>
          <div>
            <dt>Judged on</dt>
            <dd>
              {everything && 'Everything'}
              {noSkills && <span className="muted">Choose skills</span>}
              {!everything && judged.map((s) => s.label).join(', ')}
            </dd>
          </div>
          <div>
            <dt>Resume</dt>
            <dd>{yesNo(resume !== null)}</dd>
          </div>
          <div>
            <dt>Job posting</dt>
            <dd>{yesNo(job !== null)}</dd>
          </div>
          <div>
            <dt>Questions</dt>
            <dd>{outline && !noSkills ? `About ${outline.questions}, with follow-ups` : '–'}</dd>
          </div>
          <div>
            <dt>Time</dt>
            <dd>
              {outline && !noSkills
                ? `About ${outline.questions * 3}–${outline.questions * 4} min`
                : '–'}
            </dd>
          </div>
          {(softTimer || disablePaste) && (
            <div>
              <dt>Options</dt>
              <dd>{[softTimer && 'Timer', disablePaste && 'Typing only'].filter(Boolean).join(', ')}</dd>
            </div>
          )}
          {health?.llm_configured && (
            <div>
              <dt>Model</dt>
              <dd className="mono">{health.llm_model}</dd>
            </div>
          )}
        </dl>

        {error && (
          <p className="banner error" role="alert">
            {error}
          </p>
        )}
        <button className="button primary big wide" disabled={starting || uploading > 0}>
          {starting ? (
            <>
              <span className="spinner light" /> Preparing…
            </>
          ) : (
            <>
              Start interview <ArrowRight className="icon" aria-hidden="true" />
            </>
          )}
        </button>
        <p className="small muted">
          {uploading > 0
            ? 'Waiting for the document…'
            : 'The first question is ready in a few seconds. No scores are shown until the end.'}
        </p>
      </aside>
      </div>
    </form>
  )
}

function yesNo(added: boolean) {
  return added ? (
    <span className="hint">
      <Check className="icon ok-text" aria-hidden="true" /> Added
    </span>
  ) : (
    <span className="hint muted">
      <Minus className="icon" aria-hidden="true" /> None
    </span>
  )
}
