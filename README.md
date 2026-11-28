# AI Mock Interviewer

An open-source, **local-first** AI mock interviewer that helps anyone practise interviews and improve, for free.

Pick a level and a topic, answer a realistic interview with follow-up questions, and get an honest report: a band for each skill, **quotes from your own answers** as evidence, and what to work on next.

> **Status: version 1** (text interviews). Voice interviews and a drill mode are planned next.

## What it does

1. **Set up:** choose a level (beginner, intermediate or advanced) and any topic or role. Five common topics are tuned with topic guides: backend developer, frontend developer, data analyst, product manager and general behavioral. Other topics work too and are marked "less tested".
2. **Add documents (optional):** your resume and a job posting (PDF, Word .docx, Markdown or text; scanned PDFs are read on your computer). You can check and correct what was understood, and see the exact text the model will get.
3. **The interview:** a warm-up, then questions about the topic, your own experience and past situations. Up to two follow-ups per question when something important is missing. The difficulty adjusts to your answers. At the end you can ask your own questions. Optional: a timer, and "type every answer" (no pasting).
4. **The report:**
   - a short summary and the **top 3 things to work on**;
   - a band (Weak, Needs work, Solid, Strong, Excellent) for each skill, each with **quotes from your answers**;
   - your level in each area of the topic, compared with the level you chose;
   - patterns across answers, and anything that didn't fit together;
   - for every question: what was good, what was missing, what you only said after being asked, and a stronger answer;
   - a Markdown download.

### How scoring works

- Every question is written **together with its rubric and key points, before you answer**. Your answer is judged against that rubric, for the level you chose.
- Every score must be backed by a **quote that really appears in your answer**; the app checks this.
- A top score needs the key points **without** a follow-up. If you only got there after being asked, the score is capped and the report says so.
- Bands, not percentages: no false precision. Confidence and integrity are **never scored**; you only get tips, and contradictions are pointed out without a score.
- This is a practice tool, not a hiring test.

## Privacy

- **Nothing leaves your computer except what is sent to the AI model you choose.** There is no project server, no account, no analytics and no tracking.
- With a local model (Ollama or LM Studio), nothing leaves your computer at all.
- Documents are converted on your computer and the original files are never saved. Your name, email, phone number, address and profile links are removed **before** any text is sent to a model, and you can check the result.
- Interviews and reports are saved as files in the `data/` folder on your computer. You can delete them from the History screen.
- The app only accepts connections from your own computer, and the screens are not allowed to contact anything but the app itself.

## Run it

You need:
- [uv](https://docs.astral.sh/uv/getting-started/installation/) (it installs Python 3.11+ for you if needed)
- [Node.js](https://nodejs.org) 20 or newer (only to build the screens)
- a model: a free [Google Gemini API key](https://aistudio.google.com/apikey), or [Ollama](https://ollama.com) / LM Studio for a fully local setup

### Quick start (macOS and Linux)

```bash
git clone https://github.com/hamidshehzad815/MockAi_Interview.git
cd MockAi_Interview
scripts/start.sh          # creates .env the first time; add your key there, then run it again
```

Then open <http://127.0.0.1:8000>.

### Step by step (any system, including Windows)

```bash
cp .env.example .env               # then edit .env: add GEMINI_API_KEY (or set up Ollama, see below)
cd frontend
npm install
npm run build                      # builds the screens once
cd ../backend
uv sync                            # installs the Python packages
uv run python -m app.llm.check     # optional: checks that your model works
uv run python -m app               # starts the app
```

Open <http://127.0.0.1:8000>. After pulling new code, run `npm run build` again (or `scripts/start.sh --rebuild`).

## Choose your model

All settings are in `.env` (see `.env.example`).

| Model | Settings | Notes |
|---|---|---|
| **Google Gemini** (default) | `GEMINI_API_KEY=…`, optional `GEMINI_MODEL=…` | Free tier available; can be busy at peak times |
| **Ollama** (local) | `LLM_PROVIDER=openai_compatible`, `OPENAI_MODEL=qwen3:8b` | Run `ollama pull qwen3:8b` first; nothing leaves your computer |
| **LM Studio** (local) | `LLM_PROVIDER=openai_compatible`, `OPENAI_BASE_URL=http://localhost:1234/v1`, `OPENAI_MODEL=…` | Start LM Studio's local server first |
| **OpenAI or another compatible service** | `LLM_PROVIDER=openai_compatible`, `OPENAI_BASE_URL=…`, `OPENAI_API_KEY=…`, `OPENAI_MODEL=…` | Any service with the OpenAI chat API |

`uv run python -m app.llm.check` (in `backend/`) makes one tiny request and tells you whether the model works. Larger models give better questions and fairer scores; small local models work but are less reliable.

## Development

Backend (Python, FastAPI), from `backend/`:

```bash
uv run uvicorn app.main:app --reload                   # server that restarts on code changes
uv run pytest                                          # tests (no internet needed)
uv run pytest -m live                                  # tests that call Gemini with your key
uv run ruff check . && uv run ruff format --check .    # lint and formatting
uv run python -m app.evals.check                       # compare the scorer with the hand-scored answers (uses your model)
```

Frontend (React, Vite, TypeScript), from `frontend/`:

```bash
npm run dev                                            # screens on http://127.0.0.1:5173, API calls go to :8000
npm test && npm run typecheck && npm run lint          # tests, types, lint
npm run build                                          # build for the Python server
```

Project layout:

```
backend/app/
  api/         HTTP routes, security, serving the screens
  llm/         Gemini and OpenAI-compatible providers, retries
  documents/   PDF/DOCX/text → Markdown, OCR, removing personal details, extraction
  interview/   interview outline, question writing, the interview flow
  scoring/     scoring one question (standalone) and the final review
  reports/     the report and its Markdown version
  topics/      topic guides for the tuned topics
  prompts/     every prompt, as a Markdown file
  evals/       the scorer check
  storage/     one JSON file per interview under data/
backend/evals/hand_scored/   sample answers with expected scores
frontend/src/                the screens
```

## Roadmap

- **Voice:** answer by speaking, with local speech-to-text and voices.
- **Drill mode:** practise single questions and get instant feedback.
- More tuned topics, and a larger set of answers scored by people to keep the scorer honest.

## Contributing

Contributions are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)
