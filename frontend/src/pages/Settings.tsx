import { Check, CircleAlert, ExternalLink, FolderOpen, KeyRound, RefreshCw, Search } from 'lucide-react'
import { type FormEvent, useEffect, useState } from 'react'
import { api, ApiError } from '../api'
import type { AppSettings, KeyInfo, ProviderName, SettingsInput } from '../types'

/** Sent after saving, so the header shows the new model right away. */
export const SETTINGS_CHANGED = 'settings-changed'

const GEMINI_MODELS = ['gemini-3.8-flash', 'gemini-3.5-flash', 'gemini-3.5-flash-lite', 'gemini-3.1-flash-lite']
const SERVERS = [
  { label: 'Ollama', url: 'http://localhost:11434/v1' },
  { label: 'LM Studio', url: 'http://localhost:1234/v1' },
  { label: 'OpenAI', url: 'https://api.openai.com/v1' },
]

function KeyField({
  label,
  info,
  value,
  onChange,
  optional = false,
}: {
  label: string
  info: KeyInfo
  value: string
  onChange: (value: string) => void
  optional?: boolean
}) {
  const saved = info.set ? `Saved (${info.hint ?? '…'})${info.source === 'env' ? ' in .env' : ''}` : ''
  return (
    <label className="field">
      <span className="field-label">
        {label} {optional && <span className="muted small">optional</span>}
      </span>
      <input
        type="password"
        autoComplete="off"
        spellCheck={false}
        value={value}
        placeholder={saved ? `${saved}. Type a new key to replace it` : 'Paste your key'}
        onChange={(e) => onChange(e.target.value.trim())}
      />
      {info.set && info.source === 'env' && (
        <span className="small muted">Comes from the .env file. A key saved here takes its place.</span>
      )}
    </label>
  )
}

export function SettingsPage() {
  const [current, setCurrent] = useState<AppSettings | null>(null)
  const [provider, setProvider] = useState<ProviderName>('gemini')
  const [geminiModel, setGeminiModel] = useState('')
  const [baseUrl, setBaseUrl] = useState('')
  const [openaiModel, setOpenaiModel] = useState('')
  const [geminiKey, setGeminiKey] = useState('')
  const [openaiKey, setOpenaiKey] = useState('')
  const [models, setModels] = useState<string[]>([])
  const [busy, setBusy] = useState<'save' | 'test' | 'models' | null>(null)
  const [result, setResult] = useState<{ ok: boolean; message: string } | null>(null)
  const [error, setError] = useState<string | null>(null)

  function load(s: AppSettings) {
    setCurrent(s)
    setProvider(s.llm_provider)
    setGeminiModel(s.gemini_model)
    setBaseUrl(s.openai_base_url)
    setOpenaiModel(s.openai_model)
    setGeminiKey('')
    setOpenaiKey('')
  }

  useEffect(() => {
    api
      .settings()
      .then(load)
      .catch((e) => setError(e instanceof ApiError ? e.message : 'Could not load the settings.'))
  }, [])

  function input(removeGeminiKey = false): SettingsInput {
    return {
      llm_provider: provider,
      gemini_model: geminiModel.trim(),
      openai_base_url: baseUrl.trim(),
      openai_model: openaiModel.trim(),
      gemini_api_key: removeGeminiKey ? '' : geminiKey || null,
      openai_api_key: openaiKey || null,
    }
  }

  async function run(kind: 'save' | 'test', body: SettingsInput) {
    setBusy(kind)
    setError(null)
    setResult(null)
    try {
      if (kind === 'test') {
        setResult(await api.testSettings(body))
      } else {
        load(await api.saveSettings(body))
        window.dispatchEvent(new Event(SETTINGS_CHANGED))
        setResult({ ok: true, message: 'Settings saved. New interviews use them right away.' })
      }
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Something went wrong.')
    } finally {
      setBusy(null)
    }
  }

  async function findModels() {
    setBusy('models')
    setError(null)
    try {
      const { models: found } = await api.listModels(baseUrl.trim(), openaiKey || null)
      setModels(found)
      if (found.length === 0) setError('The server has no models yet. With Ollama, run "ollama pull qwen3:8b" first.')
      else if (!openaiModel) setOpenaiModel(found[0])
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not list the models.')
    } finally {
      setBusy(null)
    }
  }

  if (!current) {
    return error ? (
      <p className="banner error">{error}</p>
    ) : (
      <p className="progress">
        <span className="spinner" /> Loading…
      </p>
    )
  }

  const submit = (e: FormEvent) => {
    e.preventDefault()
    void run('save', input())
  }

  return (
    <form className="stack settings" onSubmit={submit}>
      <div>
        <h1>Settings</h1>
        <p className="muted">Choose the AI model that writes the questions and scores your answers.</p>
      </div>

      <section className="card stack">
        <h2>Model</h2>
        <div className="level-grid" role="radiogroup" aria-label="Model provider">
          <label className={`level-option ${provider === 'gemini' ? 'selected' : ''}`}>
            <input
              type="radio"
              name="provider"
              checked={provider === 'gemini'}
              onChange={() => setProvider('gemini')}
            />
            <strong>Google Gemini</strong>
            <span className="small muted">Your own API key. Has a free tier.</span>
          </label>
          <label className={`level-option ${provider === 'openai_compatible' ? 'selected' : ''}`}>
            <input
              type="radio"
              name="provider"
              checked={provider === 'openai_compatible'}
              onChange={() => setProvider('openai_compatible')}
            />
            <strong>Ollama, LM Studio or OpenAI</strong>
            <span className="small muted">A model on this computer, or any OpenAI-compatible service.</span>
          </label>
        </div>

        {provider === 'gemini' ? (
          <div className="stack">
            <KeyField label="Gemini API key" info={current.gemini_key} value={geminiKey} onChange={setGeminiKey} />
            <p className="small muted hint">
              <KeyRound className="icon" aria-hidden="true" /> No key yet?{' '}
              <a href="https://aistudio.google.com/apikey" target="_blank" rel="noreferrer">
                Get a free one from Google AI Studio <ExternalLink className="icon" aria-hidden="true" />
              </a>
            </p>
            <label className="field">
              <span className="field-label">Model</span>
              <input
                list="gemini-models"
                value={geminiModel}
                onChange={(e) => setGeminiModel(e.target.value)}
                spellCheck={false}
              />
              <datalist id="gemini-models">
                {GEMINI_MODELS.map((m) => (
                  <option key={m} value={m} />
                ))}
              </datalist>
              <span className="small muted">
                If the model is often busy, a "lite" model is faster and usually available.
              </span>
            </label>
          </div>
        ) : (
          <div className="stack">
            <label className="field">
              <span className="field-label">Server address</span>
              <input value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} spellCheck={false} />
              <div className="chips">
                {SERVERS.map((s) => (
                  <button
                    key={s.label}
                    type="button"
                    className={`chip ${baseUrl === s.url ? 'selected' : ''}`}
                    onClick={() => {
                      setBaseUrl(s.url)
                      setModels([])
                    }}
                  >
                    {s.label}
                  </button>
                ))}
              </div>
            </label>
            <label className="field">
              <span className="field-label">Model</span>
              <div className="row">
                <input
                  className="grow"
                  list="server-models"
                  value={openaiModel}
                  placeholder="qwen3:8b"
                  onChange={(e) => setOpenaiModel(e.target.value)}
                  spellCheck={false}
                />
                <button type="button" className="button secondary" onClick={findModels} disabled={busy !== null}>
                  {busy === 'models' ? <span className="spinner" /> : <Search className="icon" aria-hidden="true" />}
                  Find models
                </button>
              </div>
              <datalist id="server-models">
                {models.map((m) => (
                  <option key={m} value={m} />
                ))}
              </datalist>
              <span className="small muted">
                With Ollama, install it from ollama.com and run "ollama pull qwen3:8b" first. Larger
                models give better questions and fairer scores.
              </span>
            </label>
            <KeyField
              label="API key"
              info={current.openai_key}
              value={openaiKey}
              onChange={setOpenaiKey}
              optional
            />
          </div>
        )}
      </section>

      {result && (
        <p className={`banner ${result.ok ? 'ok' : 'error'}`} role="status">
          {result.ok ? <Check className="icon" aria-hidden="true" /> : <CircleAlert className="icon" aria-hidden="true" />}
          {result.message}
        </p>
      )}
      {error && (
        <p className="banner error" role="alert">
          {error}
        </p>
      )}

      <div className="actions">
        <button className="button primary" disabled={busy !== null}>
          {busy === 'save' ? <span className="spinner light" /> : <Check className="icon" aria-hidden="true" />}
          Save
        </button>
        <button type="button" className="button secondary" disabled={busy !== null} onClick={() => void run('test', input())}>
          {busy === 'test' ? <span className="spinner" /> : <RefreshCw className="icon" aria-hidden="true" />}
          Test connection
        </button>
        {provider === 'gemini' && current.gemini_key.source === 'app' && (
          <button type="button" className="button ghost" disabled={busy !== null} onClick={() => void run('save', input(true))}>
            Remove saved key
          </button>
        )}
      </div>

      <section className="card stack small">
        <p className="hint">
          <KeyRound className="icon" aria-hidden="true" />
          {current.keychain
            ? "Keys are kept in your system's keychain, never in a plain file, and are only sent to the provider you chose."
            : 'Keys are kept in a private file in the data folder (no system keychain was found), and are only sent to the provider you chose.'}
        </p>
        <p className="hint">
          <FolderOpen className="icon" aria-hidden="true" /> Your interviews are saved in{' '}
          <code>{current.data_dir}</code>
        </p>
      </section>
    </form>
  )
}
