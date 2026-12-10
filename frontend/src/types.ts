// The shapes the Python API sends and receives (see backend/app/api and app/models).

export type Level = 'beginner' | 'intermediate' | 'advanced'
export type Band = 'weak' | 'needs_work' | 'solid' | 'strong' | 'excellent'
export type SessionState =
  | 'preparing'
  | 'warm_up'
  | 'question'
  | 'follow_up'
  | 'candidate_questions'
  | 'closing'
  | 'scoring_final'
  | 'report'

export interface Health {
  status: 'ok'
  version: string
  llm_configured: boolean
  llm_provider: string
  llm_model: string
}

export interface Topic {
  slug: string
  title: string
}

export interface TopicCheck {
  tuned: boolean
  title: string | null
}

export interface ExperienceEntry {
  title: string
  company?: string | null
  start?: string | null
  end?: string | null
  highlights: string[]
}

export interface Project {
  name: string
  description?: string | null
  skills: string[]
}

export interface Education {
  degree: string
  school?: string | null
  year?: string | null
}

export interface CandidateProfile {
  summary?: string | null
  skills: string[]
  experience: ExperienceEntry[]
  projects: Project[]
  education: Education[]
  years_of_experience?: number | null
}

export interface JobRequirements {
  title?: string | null
  must_have: string[]
  nice_to_have: string[]
  responsibilities: string[]
  seniority?: string | null
}

export type DocType = 'resume' | 'job_posting'

export interface PreparedDocument {
  doc_type: DocType
  markdown: string
  kind: 'pdf' | 'docx' | 'markdown' | 'text'
  pages: number | null
  ocr_pages: number
  redactions: Record<string, number>
  profile: CandidateProfile | null
  job: JobRequirements | null
  extraction_error: string | null
}

export interface InterviewOptions {
  soft_timer: boolean
  disable_paste: boolean
}

export interface InterviewSetup {
  level: Level
  topic: string
  resume_markdown?: string | null
  job_posting_markdown?: string | null
  profile?: CandidateProfile | null
  job?: JobRequirements | null
  options: InterviewOptions
}

export interface Message {
  speaker: 'interviewer' | 'candidate'
  text: string
  at: string
}

export interface SectionProgress {
  name: string
  planned: number
  answered: number
}

export interface InterviewView {
  id: string
  topic: string
  topic_tuned: boolean
  level: Level
  state: SessionState
  options: InterviewOptions
  messages: Message[]
  planned: number
  answered: number
  sections: SectionProgress[]
  current_section: string | null
  waiting_for_answer: boolean
  report_ready: boolean
  review_available: boolean
  created_at: string
}

export interface SessionSummary {
  id: string
  topic: string
  level: Level
  state: SessionState
  created_at: string
  updated_at: string
  overall_score: number | null // out of 100; null until the report is ready
}

export interface Evidence {
  thread_id: string
  question: string
  score: number
  band: Band
  quotes: string[]
  reason: string
}

export interface DimensionResult {
  dimension: string
  label: string
  score: number
  band: Band
  question_count: number
  limited_evidence: boolean
  evidence: Evidence[]
}

export interface DimensionBand {
  dimension: string
  label: string
  score: number
  band: Band
}

export interface QuestionFeedback {
  thread_id: string
  question: string
  section: string
  difficulty: number
  follow_up_count: number
  answer_seconds: number | null
  counts_toward_bands: boolean
  scored: boolean
  score: number | null // 1–5
  bands: DimensionBand[]
  strengths: string[]
  gaps: string[]
  prompted: string[]
  prompted_note: string | null
  missing: string[]
  better_answer: string | null
  confidence_tips: string[]
}

export interface AreaResult {
  area: string
  level: Level
  compared: 'below' | 'at' | 'above'
  reason: string
  thread_ids: string[]
}

export interface Contradiction {
  first_quote: string
  first_thread_id: string
  second_quote: string
  second_thread_id: string | null
  note: string
}

export interface RecurringGap {
  gap: string
  thread_ids: string[]
}

export interface Report {
  session_id: string
  topic: string
  level: Level
  topic_tuned: boolean
  created_at: string
  planned: number
  answered: number
  overall_score: number | null // out of 100
  overall_answers: number
  review_available: boolean
  summary: string | null
  dimensions: DimensionResult[]
  questions: QuestionFeedback[]
  areas: AreaResult[]
  contradictions: Contradiction[]
  recurring_gaps: RecurringGap[]
  communication_habits: string[]
  your_questions: string | null
  confidence_tips: string[]
  top_three: string[]
  notes: string[]
}

export type ProviderName = 'gemini' | 'openai_compatible'

export interface KeyInfo {
  set: boolean
  hint: string | null
  source: 'app' | 'env' | null
}

export interface AppSettings {
  llm_provider: ProviderName
  gemini_model: string
  openai_base_url: string
  openai_model: string
  gemini_key: KeyInfo
  openai_key: KeyInfo
  configured: boolean
  keychain: boolean
  data_dir: string
}

export interface SettingsInput {
  llm_provider: ProviderName
  gemini_model: string
  openai_base_url: string
  openai_model: string
  gemini_api_key?: string | null // undefined/null: keep, '': remove
  openai_api_key?: string | null
}
