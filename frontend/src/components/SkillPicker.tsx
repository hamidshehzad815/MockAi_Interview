import type { SkillOption } from '../types'

const HINT: Record<string, string> = {
  knowledge: 'Concepts and how things work',
  problem_solving: 'Finding causes, weighing options, trade-offs',
  communication: 'Clear, structured, to the point',
  behavioral: 'Real stories with your own actions and results',
  collaboration: 'Working with others, disagreement, leading',
  motivation: 'Why this kind of role, and where you want to go',
}

interface Props {
  everything: boolean
  onEverything: (everything: boolean) => void
  skills: SkillOption[]
  chosen: string[]
  onChosen: (chosen: string[]) => void
}

/** Judge everything, or only the skills the candidate picks. */
export function SkillPicker({ everything, onEverything, skills, chosen, onChosen }: Props) {
  const toggle = (id: string) =>
    onChosen(chosen.includes(id) ? chosen.filter((s) => s !== id) : [...chosen, id])

  return (
    <div className="stack">
      <div className="level-grid" role="radiogroup" aria-label="What to judge">
        <label className={`level-option ${everything ? 'selected' : ''}`}>
          <input type="radio" name="judge" checked={everything} onChange={() => onEverything(true)} />
          <strong>Everything</strong>
          <span className="small muted">A full interview with a mix of questions</span>
        </label>
        <label className={`level-option ${everything ? '' : 'selected'}`}>
          <input type="radio" name="judge" checked={!everything} onChange={() => onEverything(false)} />
          <strong>Only what I choose</strong>
          <span className="small muted">Questions and scores on those skills, nothing else</span>
        </label>
      </div>
      {!everything && (
        <fieldset className="skill-choices">
          <legend className="field-label">Choose one or more</legend>
          {skills.map((s) => (
            <label key={s.id} className={s.available ? '' : 'unavailable'}>
              <input
                type="checkbox"
                checked={s.available && chosen.includes(s.id)}
                disabled={!s.available}
                onChange={() => toggle(s.id)}
              />
              <span className="check-text">
                <span className="field-label">{s.label}</span>
                <span className="small muted">
                  {s.available ? HINT[s.id] : 'Not part of a behavioral interview'}
                </span>
              </span>
            </label>
          ))}
        </fieldset>
      )}
    </div>
  )
}
