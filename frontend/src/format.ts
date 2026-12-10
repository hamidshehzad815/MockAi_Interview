// Small display helpers (kept free of React so they're easy to test).
import type { Band, Level, SessionState } from './types'

export const BAND_LABEL: Record<Band, string> = {
  weak: 'Weak',
  needs_work: 'Needs work',
  solid: 'Solid',
  strong: 'Strong',
  excellent: 'Excellent',
}

export const LEVELS: { value: Level; label: string; hint: string }[] = [
  { value: 'beginner', label: 'Beginner', hint: 'Students, first job, or new to the topic' },
  { value: 'intermediate', label: 'Intermediate', hint: 'A few years of real work' },
  { value: 'advanced', label: 'Advanced', hint: 'Senior: design, trade-offs, leading others' },
]

export function levelLabel(level: Level): string {
  return LEVELS.find((l) => l.value === level)?.label ?? level
}

const STATE_LABEL: Record<SessionState, string> = {
  preparing: 'Preparing',
  warm_up: 'In progress',
  question: 'In progress',
  follow_up: 'In progress',
  candidate_questions: 'In progress',
  closing: 'Finishing',
  scoring_final: 'Finishing',
  report: 'Report ready',
}

export function stateLabel(state: SessionState): string {
  return STATE_LABEL[state] ?? state
}

/** "45 s", "2 min 5 s", "1 h 3 min" */
export function duration(seconds: number): string {
  const total = Math.max(0, Math.round(seconds))
  const h = Math.floor(total / 3600)
  const m = Math.floor((total % 3600) / 60)
  const s = total % 60
  if (h > 0) return `${h} h ${m} min`
  if (m > 0) return `${m} min ${s} s`
  return `${s} s`
}

/** "0:07", "12:34" for the soft timer */
export function clock(seconds: number): string {
  const total = Math.max(0, Math.floor(seconds))
  const m = Math.floor(total / 60)
  const s = String(total % 60).padStart(2, '0')
  return `${m}:${s}`
}

export function dateTime(iso: string): string {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return iso
  return date.toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
}

/** "1 email, 2 phone numbers and the name" for the redaction summary */
export function redactionSummary(counts: Record<string, number>): string {
  const names: Record<string, [string, string]> = {
    name: ['name', 'names'],
    email: ['email address', 'email addresses'],
    phone: ['phone number', 'phone numbers'],
    link: ['link', 'links'],
    address: ['address', 'addresses'],
  }
  const parts = Object.entries(counts)
    .filter(([, n]) => n > 0)
    .map(([kind, n]) => {
      const [one, many] = names[kind] ?? [kind, kind]
      return `${n} ${n === 1 ? one : many}`
    })
  if (parts.length === 0) return 'No personal details found'
  if (parts.length === 1) return `Removed ${parts[0]}`
  return `Removed ${parts.slice(0, -1).join(', ')} and ${parts[parts.length - 1]}`
}

/** "a, b , ,c" → ["a", "b", "c"] (no duplicates) */
export function splitList(text: string): string[] {
  const seen = new Set<string>()
  const result: string[] = []
  for (const part of text.split(/[,\n]/)) {
    const item = part.trim()
    const key = item.toLowerCase()
    if (item && !seen.has(key)) {
      seen.add(key)
      result.push(item)
    }
  }
  return result
}

/** "core skills" → "Core skills" */
export function sectionLabel(name: string): string {
  return name.charAt(0).toUpperCase() + name.slice(1)
}

/** How many questions the interview will have (the outline is fixed per topic type). */
export function expectedQuestions(topic: string, hasResume: boolean): number {
  if (/behaviou?ral|soft skills/i.test(topic)) return 6 // warm-up, 4 behavioral, motivation
  return 1 + 4 + (hasResume ? 1 : 0) + 2 // warm-up, core, experience, behavioral
}

/** "3.6 / 5" for a skill (always one decimal, so the column lines up) */
export function skillScore(score: number): string {
  return `${score.toFixed(1)} / 5`
}

/** "1 answer", "3 answers" */
export function answerCount(n: number): string {
  return `${n} answer${n === 1 ? '' : 's'}`
}
