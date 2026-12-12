import { BandPill } from './BandPill'
import { BulletList } from './BulletList'
import type { DrillAttempt } from '../types'

/** Everything the app says about one try: scores with quotes first, the stronger answer last. */
export function AttemptFeedback({ attempt }: { attempt: DrillAttempt }) {
  return (
    <div className="stack">
      {attempt.skills.map((s) => (
        <div key={s.dimension} className="evidence">
          <p className="small">
            <strong>{s.label}</strong> <span className="score">{s.score} / 5</span>{' '}
            <BandPill band={s.band} />
          </p>
          {s.quotes.map((quote, i) => (
            <blockquote key={i}>“{quote}”</blockquote>
          ))}
          <p className="small">{s.reason}</p>
        </div>
      ))}
      {attempt.strengths.length > 0 && (
        <div>
          <h4>What was good</h4>
          <BulletList items={attempt.strengths} />
        </div>
      )}
      {attempt.gaps.length > 0 && (
        <div>
          <h4>What to improve</h4>
          <BulletList items={attempt.gaps} />
        </div>
      )}
      {attempt.missing.length > 0 && (
        <div>
          <h4>Key points not covered</h4>
          <BulletList items={attempt.missing} />
        </div>
      )}
      {attempt.confidence_tips.length > 0 && (
        <div>
          <h4>Confidence tips</h4>
          <BulletList items={attempt.confidence_tips} />
        </div>
      )}
      <details className="reveal">
        <summary>Show a stronger answer</summary>
        <blockquote className="better">{attempt.better_answer}</blockquote>
      </details>
      <details className="reveal">
        <summary>Show what you wrote</summary>
        <p className="own-answer">{attempt.answer}</p>
      </details>
    </div>
  )
}
