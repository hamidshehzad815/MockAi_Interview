// Review and correct what was extracted from the resume or job posting.
import { X } from 'lucide-react'
import { type ReactNode, useState } from 'react'
import { splitList } from '../format'
import type { CandidateProfile, JobRequirements } from '../types'

function ListField({
  label,
  values,
  onChange,
}: {
  label: string
  values: string[]
  onChange: (values: string[]) => void
}) {
  const [text, setText] = useState(values.join(', '))
  return (
    <label className="field">
      <span className="small">{label}</span>
      <input
        value={text}
        onChange={(e) => setText(e.target.value)}
        onBlur={() => onChange(splitList(text))}
      />
    </label>
  )
}

function RemovableList({
  title,
  items,
  render,
  onRemove,
}: {
  title: string
  items: unknown[]
  render: (index: number) => ReactNode
  onRemove: (index: number) => void
}) {
  if (items.length === 0) return null
  return (
    <div className="field">
      <span className="small">{title}</span>
      <ul className="chips-list">
        {items.map((_, i) => (
          <li key={i}>
            <span>{render(i)}</span>
            <button
              type="button"
              className="chip-remove"
              aria-label="Remove"
              title="Remove (wrong or not relevant)"
              onClick={() => onRemove(i)}
            >
              <X size={14} aria-hidden="true" />
            </button>
          </li>
        ))}
      </ul>
    </div>
  )
}

export function ProfileReview({
  profile,
  onChange,
}: {
  profile: CandidateProfile
  onChange: (profile: CandidateProfile) => void
}) {
  const without = <T,>(list: T[], i: number) => list.filter((_, j) => j !== i)
  return (
    <details className="review" open>
      <summary>What we understood from your resume (check and correct)</summary>
      <ListField
        label="Skills (comma separated)"
        values={profile.skills}
        onChange={(skills) => onChange({ ...profile, skills })}
      />
      <RemovableList
        title="Experience"
        items={profile.experience}
        render={(i) => {
          const e = profile.experience[i]
          const when = [e.start, e.end].filter(Boolean).join(' – ')
          return [e.title, e.company, when].filter(Boolean).join(' · ')
        }}
        onRemove={(i) => onChange({ ...profile, experience: without(profile.experience, i) })}
      />
      <RemovableList
        title="Projects"
        items={profile.projects}
        render={(i) => profile.projects[i].name}
        onRemove={(i) => onChange({ ...profile, projects: without(profile.projects, i) })}
      />
      <RemovableList
        title="Education"
        items={profile.education}
        render={(i) => {
          const e = profile.education[i]
          return [e.degree, e.school, e.year].filter(Boolean).join(' · ')
        }}
        onRemove={(i) => onChange({ ...profile, education: without(profile.education, i) })}
      />
    </details>
  )
}

export function JobReview({
  job,
  onChange,
}: {
  job: JobRequirements
  onChange: (job: JobRequirements) => void
}) {
  return (
    <details className="review" open>
      <summary>
        What we understood from the job posting{job.title ? `: ${job.title}` : ''} (check and
        correct)
      </summary>
      <ListField
        label="Must have (comma separated)"
        values={job.must_have}
        onChange={(must_have) => onChange({ ...job, must_have })}
      />
      <ListField
        label="Nice to have"
        values={job.nice_to_have}
        onChange={(nice_to_have) => onChange({ ...job, nice_to_have })}
      />
    </details>
  )
}
