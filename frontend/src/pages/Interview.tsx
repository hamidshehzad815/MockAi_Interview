import { ArrowUp, Square, Timer } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { api, ApiError } from '../api'
import { Logo } from '../components/Logo'
import { SectionBar } from '../components/SectionBar'
import { clock, levelLabel } from '../format'
import { navigate } from '../router'
import type { InterviewView, Message } from '../types'

const MAX_CHARS = 8000

function Bubble({ message, pending = false }: { message: Message; pending?: boolean }) {
  const mine = message.speaker === 'candidate'
  return (
    <div className={`bubble-row ${mine ? 'mine' : ''}`}>
      {!mine && <Logo className="avatar" />}
      <div className={`bubble ${mine ? 'candidate' : 'interviewer'} ${pending ? 'pending' : ''}`}>
        <span className="who">{mine ? 'You' : 'Interviewer'}</span>
        {message.text.split(/\n+/).map((line, i) => (
          <p key={i}>{line}</p>
        ))}
      </div>
    </div>
  )
}

function useElapsed(since: string | null, running: boolean): number {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    if (!running) return
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [running])
  if (!since) return 0
  return Math.max(0, (now - new Date(since).getTime()) / 1000)
}

export function Interview({ id }: { id: string }) {
  const [view, setView] = useState<InterviewView | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [draft, setDraft] = useState('')
  const [pending, setPending] = useState<string | null>(null)
  const [error, setError] = useState<ApiError | null>(null)
  const [finishing, setFinishing] = useState(false)
  const [pasteBlocked, setPasteBlocked] = useState(false)
  const bottom = useRef<HTMLDivElement>(null)
  const box = useRef<HTMLTextAreaElement>(null)
  const finishStarted = useRef(false)

  const finish = useCallback(async () => {
    finishStarted.current = true
    setFinishing(true)
    setError(null)
    try {
      await api.finish(id)
      navigate({ page: 'report', id })
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError(0, 'The report could not be prepared.'))
      setFinishing(false)
      finishStarted.current = false
    }
  }, [id])

  useEffect(() => {
    api
      .get(id)
      .then(setView)
      .catch((e) => setLoadError(e instanceof ApiError ? e.message : 'Could not load the interview.'))
  }, [id])

  useEffect(() => {
    if (!view) return
    if (view.state === 'report') navigate({ page: 'report', id })
    else if ((view.state === 'closing' || view.state === 'scoring_final') && !finishStarted.current) {
      void finish()
    }
  }, [view, id, finish])

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [view?.messages.length, pending])

  const lastInterviewer = view
    ? [...view.messages].reverse().find((m) => m.speaker === 'interviewer')
    : undefined
  const waiting = Boolean(view?.waiting_for_answer) && pending === null
  const elapsed = useElapsed(lastInterviewer?.at ?? null, waiting && Boolean(view?.options.soft_timer))

  async function send(text: string) {
    const answer = text.trim()
    if (!answer || !view) return
    setError(null)
    setPending(answer)
    setDraft('')
    try {
      setView(await api.answer(id, answer))
    } catch (e) {
      setDraft(answer) // keep what they wrote
      setError(e instanceof ApiError ? e : new ApiError(0, 'Your answer could not be sent.'))
    } finally {
      setPending(null)
      window.setTimeout(() => box.current?.focus(), 0)
    }
  }

  async function endEarly() {
    if (!window.confirm('End the interview now? Your answers so far will still be scored.')) return
    setError(null)
    try {
      setView(await api.end(id))
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError(0, 'The interview could not be ended.'))
    }
  }

  if (loadError) {
    return (
      <div className="card">
        <p className="error-text">{loadError}</p>
        <a className="button secondary" href="#/history">
          Back to history
        </a>
      </div>
    )
  }
  if (!view) return <p className="progress"><span className="spinner" /> Loading…</p>

  const inQuestions = ['warm_up', 'question', 'follow_up'].includes(view.state)
  const progress = inQuestions
    ? `Question ${Math.min(view.answered + 1, view.planned)} of about ${view.planned}`
    : view.state === 'candidate_questions'
      ? 'Your questions for the interviewer'
      : 'Finished'

  return (
    <div className="interview">
      <div className="interview-head">
        <div>
          <h1 className="h2">{view.topic}</h1>
          <p className="small muted">
            {levelLabel(view.level)} · {progress}
            {!view.topic_tuned && ' · less tested topic'}
          </p>
        </div>
        <div className="row">
          {view.options.soft_timer && waiting && (
            <span className="timer" aria-label="Time on this answer" title="Time on this answer">
              <Timer className="icon" aria-hidden="true" /> {clock(elapsed)}
            </span>
          )}
          {view.waiting_for_answer && (
            <button type="button" className="button secondary" onClick={endEarly} disabled={pending !== null}>
              <Square className="icon" size={12} aria-hidden="true" /> End interview
            </button>
          )}
        </div>
      </div>

      {view.sections.length > 0 && (
        <SectionBar
          sections={view.sections}
          current={view.current_section}
          waiting={view.waiting_for_answer}
          followUp={view.state === 'follow_up'}
        />
      )}

      <div className="chat" aria-live="polite">
        {view.messages.map((m, i) => (
          <Bubble key={i} message={m} />
        ))}
        {pending !== null && (
          <>
            <Bubble message={{ speaker: 'candidate', text: pending, at: '' }} pending />
            <div className="bubble-row">
              <Logo className="avatar" />
              <div className="bubble interviewer typing" aria-label="The interviewer is thinking">
                <span />
                <span />
                <span />
              </div>
            </div>
          </>
        )}
        <div ref={bottom} className="chat-end" />
      </div>

      {error && (
        <div className="banner error" role="alert">
          {error.message}
          {!finishing && (view.state === 'closing' || view.state === 'scoring_final') && (
            <button type="button" className="button secondary small-button" onClick={() => void finish()}>
              Try again
            </button>
          )}
        </div>
      )}

      {finishing && (
        <div className="card center">
          <p className="progress">
            <span className="spinner" /> Scoring your answers and writing your report. This can take
            up to a minute.
          </p>
        </div>
      )}

      {view.waiting_for_answer && (
        <form
          className="composer"
          onSubmit={(e) => {
            e.preventDefault()
            void send(draft)
          }}
        >
          <textarea
            ref={box}
            value={draft}
            maxLength={MAX_CHARS}
            rows={4}
            autoFocus
            disabled={pending !== null}
            placeholder={
              view.state === 'candidate_questions'
                ? 'Ask a question about the role or the team, or say "No, thank you".'
                : 'Type your answer as you would say it…'
            }
            onChange={(e) => setDraft(e.target.value)}
            onPaste={(e) => {
              if (view.options.disable_paste) {
                e.preventDefault()
                setPasteBlocked(true)
              }
            }}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) {
                e.preventDefault()
                void send(draft)
              }
            }}
          />
          <div className="composer-bar">
            <span className="small muted">
              {pasteBlocked && view.options.disable_paste
                ? 'Pasting is turned off for this interview. '
                : ''}
              <kbd>Ctrl</kbd>/<kbd>⌘</kbd> + <kbd>Enter</kbd> to send ·{' '}
              {draft.length.toLocaleString()} / {MAX_CHARS.toLocaleString()}
            </span>
            <button className="button primary" disabled={!draft.trim() || pending !== null}>
              Send <ArrowUp className="icon" aria-hidden="true" />
            </button>
          </div>
        </form>
      )}
    </div>
  )
}
