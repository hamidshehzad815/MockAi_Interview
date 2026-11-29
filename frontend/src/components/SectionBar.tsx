import { sectionLabel } from '../format'
import type { SectionProgress } from '../types'

/** One small segment per planned question, grouped by section. */
export function SectionBar({
  sections,
  current,
  waiting,
  followUp = false,
}: {
  sections: SectionProgress[]
  current: string | null
  waiting: boolean
  followUp?: boolean // still on the current question: it isn't done yet
}) {
  const answered = sections.reduce((n, s) => n + s.answered, 0)
  const planned = sections.reduce((n, s) => n + s.planned, 0)
  return (
    <div
      className="section-bar"
      role="progressbar"
      aria-valuemin={0}
      aria-valuemax={planned}
      aria-valuenow={answered}
      aria-label="Interview progress"
    >
      {sections.map((s) => (
        <div key={s.name} className="section-group" style={{ flex: s.planned }}>
          <div className="segments">
            {Array.from({ length: s.planned }, (_, i) => {
              const done = s.answered - (followUp && s.name === current ? 1 : 0)
              const now = waiting && s.name === current && i === done
              return <i key={i} className={i < done ? 'done' : now ? 'now' : ''} />
            })}
          </div>
          <span className={`section-name ${s.name === current ? 'current' : ''}`}>
            {sectionLabel(s.name)}
          </span>
        </div>
      ))}
    </div>
  )
}
