import { Briefcase, ClipboardPaste, Eye, EyeOff, FileText, ShieldCheck, Upload } from 'lucide-react'
import { useRef, useState } from 'react'
import { api, ApiError } from '../api'
import { redactionSummary } from '../format'
import type { DocType, PreparedDocument } from '../types'
import { JobReview, ProfileReview } from './ProfileReview'

const MAX_PASTE_CHARS = 50_000
const PASTED_NAME = 'Pasted text'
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
  allowPaste?: boolean // also offer "Paste text" (used for the job posting)
}

const withStop = (text: string) => (/[.!?]$/.test(text.trim()) ? text : `${text}.`)

export function DocumentUpload({
  docType,
  knownNames,
  value,
  onChange,
  onBusy,
  allowPaste = false,
}: Props) {
  const input = useRef<HTMLInputElement>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [showText, setShowText] = useState(false)
  const [fileName, setFileName] = useState('')
  const [dragging, setDragging] = useState(false)
  const [pasting, setPasting] = useState(false)
  const [pasted, setPasted] = useState('')

  async function upload(file: File, name = file.name) {
    setError(null)
    setBusy(true)
    onBusy(true)
    setFileName(name)
    try {
      onChange(await api.uploadDocument(file, docType, knownNames))
      setPasting(false)
      setPasted('')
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
    <div
      className={`doc ${dragging ? 'dragging' : ''}`}
      onDragOver={(e) => {
        e.preventDefault()
        setDragging(true)
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={(e) => {
        e.preventDefault()
        setDragging(false)
        const file = e.dataTransfer.files?.[0]
        if (file && !busy) void upload(file)
      }}
    >
      <div className="doc-head">
        <div className="doc-title">
          <span className="doc-icon" aria-hidden="true">
            {docType === 'resume' ? <FileText size={18} /> : <Briefcase size={18} />}
          </span>
          <div>
            <h3>{TITLE[docType]}</h3>
            <p className="muted small">{HINT[docType]}</p>
            <p className="muted small">
              {allowPaste ? 'Upload a file, drop one here, or paste the text.' : 'Upload a file or drop one here.'}{' '}
              PDF, DOCX, Markdown or text, up to 5 MB.
            </p>
          </div>
        </div>
        <div className="row">
          <button
            type="button"
            className="button secondary"
            disabled={busy}
            onClick={() => input.current?.click()}
          >
            <Upload className="icon" aria-hidden="true" />
            {value ? 'Replace' : 'Upload'}
          </button>
          {allowPaste && (
            <button
              type="button"
              className="button secondary"
              disabled={busy}
              aria-expanded={pasting}
              onClick={() => setPasting((p) => !p)}
            >
              <ClipboardPaste className="icon" aria-hidden="true" /> Paste text
            </button>
          )}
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

      {pasting && !busy && (
        <div className="paste-box">
          <label className="field">
            <span className="field-label">Paste the {TITLE[docType].toLowerCase()}</span>
            <textarea
              value={pasted}
              rows={8}
              maxLength={MAX_PASTE_CHARS}
              placeholder="Paste the full text here: title, responsibilities, requirements…"
              onChange={(e) => setPasted(e.target.value)}
              autoFocus
            />
          </label>
          <div className="row spread">
            <span className="small muted">
              {pasted.length.toLocaleString()} / {MAX_PASTE_CHARS.toLocaleString()} characters
            </span>
            <div className="row">
              <button type="button" className="button ghost" onClick={() => setPasting(false)}>
                Cancel
              </button>
              <button
                type="button"
                className="button primary"
                disabled={!pasted.trim()}
                onClick={() =>
                  void upload(new File([pasted], 'pasted.txt', { type: 'text/plain' }), PASTED_NAME)
                }
              >
                Use this text
              </button>
            </div>
          </div>
        </div>
      )}

      {busy && (
        <p className="progress" role="status">
          <span className="spinner" />{' '}
          {fileName === PASTED_NAME
            ? 'Reading the pasted text…'
            : `Reading ${fileName}… scanned pages can take a few seconds.`}
        </p>
      )}
      {error && (
        <p className="error-text" role="alert">
          {error}
        </p>
      )}

      {value && !busy && (
        <div className="doc-body">
          <div className="doc-file small">
            <strong>{fileName || TITLE[docType]}</strong>
            <span className="muted">
              {value.pages ? `${value.pages} page${value.pages > 1 ? 's' : ''}` : value.kind}
              {value.ocr_pages ? `, ${value.ocr_pages} scanned` : ''}
            </span>
            <span className="state">
              <ShieldCheck className="icon" aria-hidden="true" /> {redactionSummary(value.redactions)}
            </span>
          </div>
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
            {showText ? <EyeOff className="icon" aria-hidden="true" /> : <Eye className="icon" aria-hidden="true" />}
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
