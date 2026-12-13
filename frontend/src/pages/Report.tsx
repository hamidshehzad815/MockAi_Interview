import { ChevronDown, Download, Dumbbell, Plus, RefreshCw } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, ApiError } from '../api'
import { BandPill } from '../components/BandPill'
import { BulletList } from '../components/BulletList'
import { Meter } from '../components/Meter'
import { answerCount, BAND_LABEL, dateTime, duration, levelLabel, skillScore } from '../format'
import { navigate } from '../router'
import type { QuestionFeedback, Report } from '../types'

const COMPARED = {
  below: 'below your chosen level',
  at: 'at your chosen level',
  above: 'above your chosen level',
}

function QuestionCard({ q, n, sessionId }: { q: QuestionFeedback; n: number; sessionId: string }) {
  const [opening, setOpening] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function practise() {
    setOpening(true)
    setError(null)
    try {
      navigate({ page: 'drill', id: (await api.drillFromInterview(sessionId, q.thread_id)).id })
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'The question could not be opened.')
      setOpening(false)
    }
  }

  const facts = [q.section, `difficulty ${q.difficulty}`]
  if (q.follow_up_count) facts.push(`${q.follow_up_count} follow-up${q.follow_up_count > 1 ? 's' : ''}`)
  if (q.answer_seconds !== null) facts.push(duration(q.answer_seconds))
  if (!q.counts_toward_bands) facts.push('not counted in the scores')
  return (
    <details className="question-card">
      <summary>
        <span className="q-number">{n}</span>
        <span className="q-text">{q.question}</span>
        <span className="q-bands">
          {q.score !== null && <span className="score">{q.score} / 5</span>}
          {q.bands.map((b) => (
            <BandPill key={b.dimension} band={b.band} />
          ))}
        </span>
        <ChevronDown className="icon chevron" aria-hidden="true" />
      </summary>
      <div className="q-body stack">
        <p className="small muted">{facts.join(' · ')}</p>
        {!q.scored ? (
          <p className="notice small">This answer couldn't be scored.</p>
        ) : (
          <>
            <p className="small">
              {q.bands.map((b, i) => (
                <span key={b.dimension}>
                  {i > 0 && ' · '}
                  {b.label}: <strong className="score">{b.score} / 5</strong> ({BAND_LABEL[b.band]})
                </span>
              ))}
            </p>
            {q.strengths.length > 0 && (
              <div>
                <h4>What was good</h4>
                <BulletList items={q.strengths} />
              </div>
            )}
            {q.gaps.length > 0 && (
              <div>
                <h4>What was missing</h4>
                <BulletList items={q.gaps} />
              </div>
            )}
            {q.prompted_note && <p className="notice">{q.prompted_note}</p>}
            {q.missing.length > 0 && (
              <div>
                <h4>Key points not covered</h4>
                <BulletList items={q.missing} />
              </div>
            )}
            {q.better_answer && (
              <div>
                <h4>A stronger answer</h4>
                <blockquote className="better">{q.better_answer}</blockquote>
              </div>
            )}
          </>
        )}
        <div className="actions">
          <button
            type="button"
            className="button secondary"
            disabled={opening}
            onClick={() => void practise()}
          >
            {opening ? <span className="spinner" /> : <Dumbbell className="icon" aria-hidden="true" />}
            Practice this question
          </button>
          {error && <span className="small error-text">{error}</span>}
        </div>
      </div>
    </details>
  )
}

export function ReportPage({ id }: { id: string }) {
  const [report, setReport] = useState<Report | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [retrying, setRetrying] = useState(false)

  useEffect(() => {
    api
      .report(id)
      .then(setReport)
      .catch((e) => setError(e instanceof ApiError ? e.message : 'Could not load the report.'))
  }, [id])

  async function retryReview() {
    setRetrying(true)
    setError(null)
    try {
      const result = await api.retryReview(id)
      setReport(result.report)
      if (!result.review_available) setError('The overall review still could not be written. Try again later.')
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'The overall review could not be written.')
    } finally {
      setRetrying(false)
    }
  }

  if (!report) {
    return error ? (
      <div className="card">
        <p className="error-text">{error}</p>
        <a className="button secondary" href={`#/interview/${id}`}>
          Back to the interview
        </a>
      </div>
    ) : (
      <p className="progress">
        <span className="spinner" /> Loading the report…
      </p>
    )
  }

  const notes = [...report.notes]
  if (!report.topic_tuned) {
    notes.push("This topic isn't one of the tuned topics yet, so its questions and scores are less tested.")
  }

  return (
    <div className="stack report">
      <div className="report-head">
        <div>
          <p className="small muted">Interview report · {dateTime(report.created_at)}</p>
          <h1>
            {report.topic} <span className="muted">({levelLabel(report.level)})</span>
          </h1>
          {report.judged_on && (
            <p className="small muted">Judged only on: {report.judged_on.join(', ')}</p>
          )}
        </div>
        <div className="row">
          <a className="button secondary" href={api.reportMarkdownUrl(id)} download>
            <Download className="icon" aria-hidden="true" /> Download
          </a>
          <a className="button primary" href="#/">
            <Plus className="icon" aria-hidden="true" /> New interview
          </a>
        </div>
      </div>

      {notes.map((note, i) => (
        <p key={i} className="banner warn">
          {note}
        </p>
      ))}
      {error && <p className="banner error">{error}</p>}
      {!report.review_available && report.answered > 0 && (
        <div className="card row spread">
          <span className="small">The overall review (summary, level per area, patterns) is missing.</span>
          <button type="button" className="button secondary" onClick={retryReview} disabled={retrying}>
            <RefreshCw className="icon" aria-hidden="true" />
            {retrying ? 'Writing…' : 'Try again'}
          </button>
        </div>
      )}

      {report.overall_score !== null && (
        <section className="card overall">
          <div>
            <h2>Overall score</h2>
            <p className="small muted">
              The average of your skill scores below, judged for the{' '}
              {levelLabel(report.level).toLowerCase()} level. Based on {answerCount(report.overall_answers)}.
            </p>
          </div>
          <p className="overall-number">
            <strong>{report.overall_score}</strong> <span className="muted">/ 100</span>
          </p>
          <div className="overall-bar" aria-hidden="true">
            <i style={{ width: `${report.overall_score}%` }} />
          </div>
        </section>
      )}

      {(report.summary || report.top_three.length > 0) && (
        <section className="card stack summary-card">
          {report.summary && (
            <>
              <h2>Summary</h2>
              <p className="lead">{report.summary}</p>
            </>
          )}
          {report.top_three.length > 0 && (
            <>
              <h3>Top {report.top_three.length} things to work on</h3>
              <ol className="list numbered">
                {report.top_three.map((item, i) => (
                  <li key={i}>{item}</li>
                ))}
              </ol>
            </>
          )}
        </section>
      )}

      {report.dimensions.length > 0 && (
        <section className="stack">
          <h2>How you did</h2>
          <p className="small muted">
            Each score is the average over your answers
            {!report.judged_on && " (the warm-up isn't counted)"}, backed by quotes from them.
          </p>
          <div className="skills card">
            {report.dimensions.map((d) => (
              <details key={d.dimension} className="skill">
                <summary>
                  <span className="skill-name">{d.label}</span>
                  <Meter band={d.band} />
                  <span className="score">{skillScore(d.score)}</span>
                  <BandPill band={d.band} />
                  <span className="skill-basis small muted">
                    {answerCount(d.question_count)}
                    {d.limited_evidence ? ', limited' : ''}
                  </span>
                  <span className="skill-toggle small">
                    Evidence <ChevronDown className="icon chevron" aria-hidden="true" />
                  </span>
                </summary>
                <div className="skill-body">
                  {d.evidence.map((e, i) => (
                    <div key={i} className="evidence">
                      <p className="small">
                        <span className="score">{e.score} / 5</span> <BandPill band={e.band} />{' '}
                        <span className="muted">on</span> {e.question}
                      </p>
                      {e.quotes.map((quote, j) => (
                        <blockquote key={j}>“{quote}”</blockquote>
                      ))}
                      <p className="small">{e.reason}</p>
                    </div>
                  ))}
                </div>
              </details>
            ))}
          </div>
        </section>
      )}

      {report.areas.length > 0 && (
        <section className="card stack">
          <h2>Level by area</h2>
          <table className="areas">
            <tbody>
              {report.areas.map((a, i) => (
                <tr key={i}>
                  <th scope="row">{a.area}</th>
                  <td>
                    <span className={`compare compare-${a.compared}`}>{levelLabel(a.level)}</span>
                    <span className="small muted"> {COMPARED[a.compared]}</span>
                  </td>
                  <td className="small">{a.reason}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      {report.contradictions.length > 0 && (
        <section className="card stack">
          <h2>Consistency</h2>
          <p className="small muted">Not scored: just things to make consistent before a real interview.</p>
          {report.contradictions.map((c, i) => (
            <div key={i} className="evidence">
              <p>
                You said <q>{c.first_quote}</q>, but {c.second_thread_id ? 'another answer' : 'your resume'} says{' '}
                <q>{c.second_quote}</q>.
              </p>
              <p className="small">{c.note}</p>
            </div>
          ))}
        </section>
      )}

      {(report.recurring_gaps.length > 0 || report.communication_habits.length > 0) && (
        <section className="card stack">
          <h2>Patterns across your answers</h2>
          <BulletList
            items={[
              ...report.recurring_gaps.map((g) => `${g.gap} (${g.thread_ids.length} answers)`),
              ...report.communication_habits,
            ]}
          />
        </section>
      )}

      {report.questions.length > 0 && (
        <section className="stack">
          <h2>Question by question</h2>
          {report.questions.map((q, i) => (
            <QuestionCard key={q.thread_id} q={q} n={i + 1} sessionId={id} />
          ))}
        </section>
      )}

      {(report.confidence_tips.length > 0 || report.your_questions) && (
        <section className="card stack">
          {report.confidence_tips.length > 0 && (
            <>
              <h2>Confidence tips</h2>
              <BulletList items={report.confidence_tips} />
            </>
          )}
          {report.your_questions && (
            <>
              <h2>Your questions</h2>
              <p>{report.your_questions}</p>
            </>
          )}
        </section>
      )}
    </div>
  )
}
