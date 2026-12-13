import { ArrowRight, Dumbbell, Plus } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, ApiError } from '../api'
import { TrendChart } from '../components/TrendChart'
import { answerCount, levelLabel, shortDate, signed, skillScore, tryCount } from '../format'
import { href } from '../router'
import type { PracticeProgress, Progress, SkillTrend, Track } from '../types'

const SHOWN_QUESTIONS = 5

export function ProgressPage() {
  const [progress, setProgress] = useState<Progress | null>(null)
  const [chosen, setChosen] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api
      .progress()
      .then(setProgress)
      .catch((e) => setError(e instanceof ApiError ? e.message : 'Could not load your progress.'))
  }, [])

  if (!progress) {
    return error ? (
      <p className="banner error" role="alert">
        {error}
      </p>
    ) : (
      <p className="progress">
        <span className="spinner" /> Loading…
      </p>
    )
  }

  const { tracks, practice } = progress
  const track = tracks.find((t) => t.key === chosen) ?? tracks[0]

  return (
    <div className="stack progress-page">
      <div>
        <h1>Progress</h1>
        <p className="muted">How your scores change over interviews and practice.</p>
      </div>

      {tracks.length === 0 && practice.questions.length === 0 && (
        <div className="card center">
          <h3>Nothing to compare yet</h3>
          <p className="small muted">Finish an interview to see your first scores here.</p>
          <a className="button primary" href={href({ page: 'setup' })}>
            <Plus className="icon" aria-hidden="true" /> New interview
          </a>
        </div>
      )}

      {tracks.length > 1 && (
        <div className="chips" role="group" aria-label="Topic, level and skills">
          {tracks.map((t) => (
            <button
              type="button"
              key={t.key}
              className={`chip ${t === track ? 'selected' : ''}`}
              aria-pressed={t === track}
              onClick={() => setChosen(t.key)}
            >
              {t.topic} · {levelLabel(t.level)}
              {t.judged_on && ` · only ${t.judged_on.join(', ').toLowerCase()}`} ({t.interviews.length})
            </button>
          ))}
        </div>
      )}
      {track && <TrackView key={track.key} track={track} />}
      {practice.questions.length > 0 && <Practised practice={practice} />}
    </div>
  )
}

function TrackView({ track }: { track: Track }) {
  const { interviews, skills } = track
  const latest = interviews[interviews.length - 1]
  const first = interviews[0]
  const before = interviews[interviews.length - 2]
  const slot = new Map(interviews.map((p, i) => [p.id, i]))

  return (
    <>
      <section className="card stack">
        <div className="row spread">
          <div>
            <h2>Overall score</h2>
            <p className="small muted">
              {track.topic} · {levelLabel(track.level)}
              {track.judged_on && ` · judged only on ${track.judged_on.join(', ').toLowerCase()}`} ·{' '}
              {interviews.length}{' '}
              {interviews.length === 1 ? 'interview' : 'interviews'}
            </p>
          </div>
          <div className="progress-latest">
            <p className="overall-number">
              <strong>{latest.overall_score}</strong> <span className="muted">/ 100</span>
            </p>
            {before && (
              <p className="small muted">
                {signed(latest.overall_score - before.overall_score)} since the one before
                {interviews.length > 2 &&
                  ` · ${signed(latest.overall_score - first.overall_score)} since your first`}
              </p>
            )}
          </div>
        </div>
        {before ? (
          <TrendChart
            name="Overall score out of 100"
            height={200}
            min={0}
            max={100}
            ticks={[0, 50, 100]}
            slots={interviews.length}
            points={interviews.map((p, i) => ({
              slot: i,
              value: p.overall_score,
              label: `${p.overall_score} / 100`,
              when: shortDate(p.at),
              detail: `Based on ${answerCount(p.answers)}`,
            }))}
          />
        ) : (
          <p className="notice-plain small">
            One interview so far. Do another one on {track.topic} at the{' '}
            {levelLabel(track.level).toLowerCase()} level{track.judged_on && ', with the same skills,'}{' '}
            to see how your scores change.
          </p>
        )}
        {before && (
          <p className="small muted">
            A few points up or down can be chance. Look at the direction over several interviews.
          </p>
        )}
      </section>

      <section className="card stack">
        <div>
          <h2>Skills</h2>
          <p className="small muted">
            {before
              ? 'From 1 to 5, over the same interviews. The last number is the change since the first time.'
              : 'Out of 5.'}
          </p>
        </div>
        <div className="skill-trends">
          {skills.map((s) => (
            <SkillRow key={s.dimension} skill={s} track={track} slot={slot} />
          ))}
        </div>
      </section>

      <details className="reveal">
        <summary>Show all numbers</summary>
        <NumbersTable track={track} />
      </details>
    </>
  )
}

function SkillRow({
  skill,
  track,
  slot,
}: {
  skill: SkillTrend
  track: Track
  slot: Map<string, number>
}) {
  const { points } = skill
  const latest = points[points.length - 1]
  const at = (id: string) => track.interviews[slot.get(id) ?? 0].at
  return (
    <div className={`skill-trend ${track.interviews.length === 1 ? 'single' : ''}`}>
      <span className="skill-name">{skill.label}</span>
      {track.interviews.length > 1 && (
        <TrendChart
          name={`${skill.label} out of 5`}
          height={48}
          min={1}
          max={5}
          slots={track.interviews.length}
          points={points.map((p) => ({
            slot: slot.get(p.interview_id) ?? 0,
            value: p.score,
            label: skillScore(p.score),
            when: shortDate(at(p.interview_id)),
            detail: `Based on ${answerCount(p.answers)}`,
          }))}
        />
      )}
      <span className="score">{skillScore(latest.score)}</span>
      {track.interviews.length > 1 && (
        <span className="small muted skill-change">
          {points.length > 1 && signed(latest.score - points[0].score, 1)}
        </span>
      )}
    </div>
  )
}

function NumbersTable({ track }: { track: Track }) {
  const newestFirst = [...track.interviews].reverse()
  return (
    <div className="table-scroll" tabIndex={0} role="region" aria-label="All numbers">
      <table className="numbers">
        <thead>
          <tr>
            <th scope="col">Interview</th>
            <th scope="col">Overall</th>
            {track.skills.map((s) => (
              <th scope="col" key={s.dimension}>
                {s.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {newestFirst.map((p) => (
            <tr key={p.id}>
              <th scope="row">
                <a href={href({ page: 'report', id: p.id })}>{shortDate(p.at)}</a>
              </th>
              <td>{p.overall_score}</td>
              {track.skills.map((s) => (
                <td key={s.dimension}>
                  {s.points.find((x) => x.interview_id === p.id)?.score.toFixed(1) ?? '–'}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function Practised({ practice }: { practice: PracticeProgress }) {
  const [showAll, setShowAll] = useState(false)
  const questions = showAll ? practice.questions : practice.questions.slice(0, SHOWN_QUESTIONS)
  return (
    <section className="stack">
      <div className="row spread">
        <h2>Practice</h2>
        <a className="button secondary" href={href({ page: 'practice' })}>
          <Dumbbell className="icon" aria-hidden="true" /> Practice
        </a>
      </div>
      <dl className="stats card">
        <Stat label="Questions practiced" value={practice.questions.length} />
        <Stat label="Tries" value={practice.tries} />
        <Stat label="Improved" value={practice.improved} />
        <Stat label="Strong now (4 or 5)" value={practice.strong} />
      </dl>
      <ul className="history">
        {questions.map((q) => (
          <li key={q.drill_id} className="history-item">
            <a href={href({ page: 'drill', id: q.drill_id })} className="history-main">
              <strong>{q.question}</strong>
              <span className="small muted">
                {q.topic} · {levelLabel(q.level)} · {tryCount(q.tries)}
              </span>
            </a>
            <span className="score" aria-label={`From ${q.start_score} to ${q.best_score} out of 5`}>
              {q.start_score} <ArrowRight className="icon" aria-hidden="true" /> {q.best_score}{' '}
              <span className="muted">/ 5</span>
            </span>
          </li>
        ))}
      </ul>
      {practice.questions.length > SHOWN_QUESTIONS && !showAll && (
        <button type="button" className="link-button small" onClick={() => setShowAll(true)}>
          Show all {practice.questions.length}
        </button>
      )}
    </section>
  )
}

function Stat({ label, value }: { label: string; value: number }) {
  return (
    <div>
      <dt className="small muted">{label}</dt>
      <dd>{value}</dd>
    </div>
  )
}
