// Talks to the local Python server. Nothing here contacts anything else.
import type {
  AppSettings,
  DocType,
  Drill,
  DrillSummary,
  Health,
  InterviewSetup,
  InterviewView,
  Level,
  Outline,
  PreparedDocument,
  Progress,
  Report,
  SessionSummary,
  SettingsInput,
  Topic,
  TopicCheck,
  WeakQuestion,
} from './types'

// The server refuses changing requests without this header, so other websites can't send them.
const CLIENT_HEADER = { 'X-Mock-Interviewer': '1' }

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }

  /** Worth trying again later (server busy, LLM busy, network). */
  get retryable(): boolean {
    return this.status === 0 || this.status === 503 || this.status >= 500
  }
}

export function errorMessage(status: number, body: unknown): string {
  if (body && typeof body === 'object' && 'detail' in body) {
    const detail = (body as { detail: unknown }).detail
    if (typeof detail === 'string') return detail
    if (Array.isArray(detail) && detail.length > 0) {
      const first = detail[0] as { msg?: string; loc?: unknown[] }
      const field = Array.isArray(first.loc) ? first.loc.slice(1).join(' → ') : ''
      return field ? `${field}: ${first.msg ?? 'invalid value'}` : (first.msg ?? 'Invalid input')
    }
  }
  if (status === 413) return 'The file is too large.'
  return `Something went wrong (error ${status}).`
}

async function request<T>(method: string, path: string, body?: BodyInit | object): Promise<T> {
  const headers: Record<string, string> = method === 'GET' ? {} : { ...CLIENT_HEADER }
  let payload: BodyInit | undefined
  if (body instanceof FormData) {
    payload = body
  } else if (body !== undefined) {
    headers['Content-Type'] = 'application/json'
    payload = JSON.stringify(body)
  }
  let response: Response
  try {
    response = await fetch(`/api${path}`, { method, headers, body: payload })
  } catch {
    throw new ApiError(0, "Can't reach the app's server. Is it still running?")
  }
  if (response.status === 204) return undefined as T
  const data: unknown = await response.json().catch(() => null)
  if (!response.ok) throw new ApiError(response.status, errorMessage(response.status, data))
  return data as T
}

export const api = {
  health: () => request<Health>('GET', '/health'),
  topics: () => request<Topic[]>('GET', '/topics'),
  checkTopic: (topic: string) =>
    request<TopicCheck>('GET', `/topics/check?topic=${encodeURIComponent(topic)}`),

  outline: (topic: string, skills: string[], resume: boolean) => {
    const query = new URLSearchParams({ topic, resume: String(resume) })
    for (const skill of skills) query.append('skills', skill)
    return request<Outline>('GET', `/outline?${query.toString()}`)
  },

  uploadDocument: (file: File, docType: DocType, knownNames: string) => {
    const form = new FormData()
    form.append('file', file)
    form.append('doc_type', docType)
    form.append('known_names', knownNames)
    return request<PreparedDocument>('POST', '/documents', form)
  },

  start: (setup: InterviewSetup) => request<InterviewView>('POST', '/interviews', setup),
  list: () => request<SessionSummary[]>('GET', '/interviews'),
  get: (id: string) => request<InterviewView>('GET', `/interviews/${id}`),
  answer: (id: string, text: string) =>
    request<InterviewView>('POST', `/interviews/${id}/answer`, { text }),
  end: (id: string) => request<InterviewView>('POST', `/interviews/${id}/end`),
  finish: (id: string) => request<InterviewView>('POST', `/interviews/${id}/finish`),
  remove: (id: string) => request<void>('DELETE', `/interviews/${id}`),

  report: (id: string) => request<Report>('GET', `/interviews/${id}/report`),
  retryReview: (id: string) =>
    request<{ review_available: boolean; report: Report }>('POST', `/interviews/${id}/review`),
  reportMarkdownUrl: (id: string) => `/api/interviews/${id}/report.md`,

  weakQuestions: () => request<WeakQuestion[]>('GET', '/drills/weak-questions'),
  drills: () => request<DrillSummary[]>('GET', '/drills'),
  drill: (id: string) => request<Drill>('GET', `/drills/${id}`),
  drillFromInterview: (sessionId: string, threadId: string) =>
    request<Drill>('POST', '/drills/from-interview', { session_id: sessionId, thread_id: threadId }),
  newDrill: (topic: string, level: Level, behavioral: boolean) =>
    request<Drill>('POST', '/drills/new', { topic, level, behavioral }),
  drillAnswer: (id: string, text: string, seconds: number | null) =>
    request<Drill>('POST', `/drills/${id}/attempts`, { text, seconds }),
  removeDrill: (id: string) => request<void>('DELETE', `/drills/${id}`),

  progress: () => request<Progress>('GET', '/progress'),

  settings: () => request<AppSettings>('GET', '/settings'),
  saveSettings: (input: SettingsInput) => request<AppSettings>('PUT', '/settings', input),
  testSettings: (input: SettingsInput) =>
    request<{ ok: boolean; message: string }>('POST', '/settings/test', input),
  listModels: (baseUrl: string, apiKey: string | null) =>
    request<{ models: string[] }>('POST', '/settings/models', {
      base_url: baseUrl,
      api_key: apiKey,
    }),
}
