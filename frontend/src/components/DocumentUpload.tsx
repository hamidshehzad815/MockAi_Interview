import { useRef, useState } from 'react'
import { api, ApiError } from '../api'
import { redactionSummary } from '../format'
import type { DocType, PreparedDocument } from '../types'
import { JobReview, ProfileReview } from './ProfileReview'

const ACCEPT = '.pdf,.docx,.md,.markdown,.txt,application/pdf,text/plain,text/markdown'
const TITLE: Record<DocType, string> = { resume: 'Resume', job_posting: 'Job posting' }
const HINT: Record<DocType, string> = {
  resume: 'Questions about your own projects and experience.',
  job_posting: 'Questions about what the job asks for.',
}

interface Props {
  docType: DocType
  knownNames: string
  value: PreparedDocument | null
  onChange: (doc: PreparedDocument | null) => void
  onBusy: (busy: boolean) => void
}

const withStop = (text: string) => (/[.!?]$/.test(text.trim()) ? text : `${text}.`)

export function DocumentUpload({ docType, knownNames, value, onChange, onBusy }: Props) {
  const input = useRef<HTMLInputElement>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [showText, setShowText] = useState(false)
  const [fileName, setFileName] = useState('')

  async function upload(file: File) {
    setError(null)
    setBusy(true)
    onBusy(true)
    setFileName(file.name)
    try {
      onChange(await api.uploadDocument(file, docType, knownNames))
    } catch (e) {
      onChange(null)
      setError(e instanceof ApiError ? e.message : 'The file could not be read.')
    } finally {
      setBusy(false)
      onBusy(false)
      if (input.current) input.current.value = ''
    }
  }

  return (
    <div className="doc">
      <div className="doc-head">
        <div>
          <h3>
            {TITLE[docType]} <span className="muted small">(optional)</span>
          </h3>
          <p className="muted small">{HINT[docType]} PDF, DOCX, Markdown or text, up to 5 MB.</p>
        </div>
        <div className="row">
          <button
            type="button"
            className="button secondary"
            disabled={busy}
            onClick={() => input.current?.click()}
          >
            {value ? 'Replace' : 'Upload'}
          </button>
          {value && (
            <button type="button" className="button ghost" onClick={() => onChange(null)}>
              Remove
            </button>
          )}
        </div>
        <input
          ref={input}
          type="file"
          accept={ACCEPT}
          hidden
          onChange={(e) => {
            const file = e.target.files?.[0]
            if (file) void upload(file)
          }}
        />
      </div>

      {busy && (
        <p className="progress" role="status">
          <span className="spinner" /> Reading {fileName}… scanned pages can take a few seconds.
        </p>
      )}
      {error && (
        <p className="error-text" role="alert">
          {error}
        </p>
      )}

      {value && !busy && (
        <div className="doc-body">
          <p className="small">
            <strong>{fileName || TITLE[docType]}</strong>
            {value.pages ? ` · ${value.pages} page${value.pages > 1 ? 's' : ''}` : ''}
            {value.ocr_pages ? ` · ${value.ocr_pages} scanned` : ''} ·{' '}
            {redactionSummary(value.redactions)}
          </p>
          {value.extraction_error && (
            <p className="notice small">
              {withStop(value.extraction_error)} The text below is still used for the questions.
            </p>
          )}
          {value.profile && (
            <ProfileReview
              profile={value.profile}
              onChange={(profile) => onChange({ ...value, profile })}
            />
          )}
          {value.job && <JobReview job={value.job} onChange={(job) => onChange({ ...value, job })} />}
          <button type="button" className="link-button small" onClick={() => setShowText((s) => !s)}>
            {showText ? 'Hide the text' : 'Check the text that will be used'}
          </button>
          {showText && (
            <label className="field">
              <span className="small muted">
                This is what the model sees. Personal details were replaced with labels like
                [EMAIL]. You can remove anything else you don't want to share.
              </span>
              <textarea
                className="doc-text"
                value={value.markdown}
                rows={12}
                onChange={(e) => onChange({ ...value, markdown: e.target.value })}
              />
            </label>
          )}
        </div>
      )}
    </div>
  )
}
