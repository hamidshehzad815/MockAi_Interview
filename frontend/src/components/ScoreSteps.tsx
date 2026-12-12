import { scoreBand } from '../format'

const SHOWN_TRIES = 6

/** Old and new scores side by side: the interview, then each try. */
export function ScoreSteps({ original, tries }: { original: number | null; tries: number[] }) {
  const steps = tries.map((score, i) => ({ label: `Try ${i + 1}`, score }))
  const hidden = Math.max(0, steps.length - SHOWN_TRIES)
  return (
    <ol className="score-steps" aria-label="Your scores on this question">
      {original !== null && <Step label="Interview" score={original} />}
      {hidden > 0 && (
        <li className="score-gap small muted">
          {hidden} earlier {hidden === 1 ? 'try' : 'tries'}
        </li>
      )}
      {steps.slice(-SHOWN_TRIES).map((s) => (
        <Step key={s.label} label={s.label} score={s.score} />
      ))}
    </ol>
  )
}

function Step({ label, score }: { label: string; score: number }) {
  return (
    <li className={`score-step band-${scoreBand(score)}`}>
      <span className="small">{label}</span>
      <strong>
        {score} <span className="muted">/ 5</span>
      </strong>
    </li>
  )
}
