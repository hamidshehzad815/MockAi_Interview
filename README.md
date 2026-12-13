# AI Mock Interviewer

An open-source, **local-first** AI mock interviewer that helps anyone practise interviews and improve, for free.

Pick a level and a topic, answer a realistic interview with follow-up questions, and get an honest report: a score for each skill, **quotes from your own answers** as evidence, and what to work on next.

> **Status:** version 1 (text interviews) is released. Version 2 is being built: number scores, practice mode, progress tracking and choosing what to be judged on are in the code and will be in the next download (0.2.0). Voice interviews come after that.

## Download

**Latest version: 0.1.1** · [All releases](https://github.com/hamidshehzad815/MockAi_Interview/releases)

| System | Download |
|---|---|
| macOS, Apple silicon (M1 and newer) | [MockInterviewer-0.1.1-macos-arm64.dmg](https://github.com/hamidshehzad815/MockAi_Interview/releases/download/v0.1.1/MockInterviewer-0.1.1-macos-arm64.dmg) |
| macOS, Intel | [MockInterviewer-0.1.1-macos-x86_64.dmg](https://github.com/hamidshehzad815/MockAi_Interview/releases/download/v0.1.1/MockInterviewer-0.1.1-macos-x86_64.dmg) |
| Windows 10 / 11 (64-bit) | [MockInterviewer-0.1.1-windows-x64.zip](https://github.com/hamidshehzad815/MockAi_Interview/releases/download/v0.1.1/MockInterviewer-0.1.1-windows-x64.zip) |
| Linux | [Run it from the code](#run-from-the-code) |

Not sure which Mac you have? Apple menu → **About This Mac**: "Apple M…" means Apple silicon, "Intel" means Intel. Then follow [Install](#install) below; it takes a minute.

## What it does

1. **Set up:** choose a level (beginner, intermediate or advanced) and any topic or role. Five common topics are tuned with topic guides: backend developer, frontend developer, data analyst, product manager and general behavioral. Other topics work too and are marked "less tested".
2. **Choose what to be judged on:** everything, or only the skills you pick: topic knowledge, problem solving, communication, behavioral examples, collaboration and leadership, motivation and fit. If you pick, the questions, scores and report are about those skills and nothing else.
3. **Add documents (optional):** your resume and a job posting (PDF, Word .docx, Markdown or text; scanned PDFs are read on your computer). You can check and correct what was understood, and see the exact text the model will get.
4. **The interview:** a warm-up, then questions about the topic, your own experience and past situations (or only about the skills you picked). Up to two follow-ups per question when something important is missing. The difficulty adjusts to your answers. At the end you can ask your own questions. Optional: a timer, and "type every answer" (no pasting).
5. **The report:**
   - a short summary and the **top 3 things to work on**;
   - an **overall score out of 100**, and a score out of 5 with a band (Weak, Needs work, Solid, Strong, Excellent) for each skill, each with **quotes from your answers**;
   - your level in each area of the topic, compared with the level you chose;
   - patterns across answers, and anything that didn't fit together;
   - for every question: what was good, what was missing, what you only said after being asked, and a stronger answer;
   - a Markdown download.

6. **Practice mode:** work on one question at a time. Pick one of your weak questions from past interviews, any question in a report, or a new one for a topic. You get your score and feedback right after each answer, try again as often as you like, and see your old and new scores side by side.
7. **Progress:** your overall score and each skill over time, as simple charts. Only interviews on the same topic, level and skills are compared, because scores are judged for the level. It also shows how much your practiced questions improved.

### How scoring works

- Every question is written **together with its rubric and key points, before you answer**. Your answer is judged against that rubric, for the level you chose.
- Every score must be backed by a **quote that really appears in your answer**; the app checks this.
- A top score needs the key points **without** a follow-up. If you only got there after being asked, the score is capped and the report says so.
- A skill's score is the average of its question scores (the warm-up isn't counted). The overall score is the average of your skill scores, out of 100. Every score says how many answers it's based on: the fewer answers, the less it means.
- Confidence and integrity are **never scored**; you only get tips, and contradictions are pointed out without a score.
- This is a practice tool, not a hiring test.

## Privacy

- **Nothing leaves your computer except what is sent to the AI model you choose.** There is no project server, no account, no analytics and no tracking.
- With a local model (Ollama or LM Studio), nothing leaves your computer at all.
- Documents are converted on your computer and the original files are never saved. Your name, email, phone number, address and profile links are removed **before** any text is sent to a model, and you can check the result.
- Interviews, reports and settings are saved as files on your computer (in the app's data folder, or `data/` when running from the code). You can delete interviews from the History screen, and practice questions from the Practice screen (they are kept when you delete their interview).
- API keys entered on the Settings screen are kept in your system's keychain, never in a plain file.
- The app only accepts connections from your own computer, and the screens are not allowed to contact anything but the app itself.

## Install

Get the file for your system from [Download](#download), then install it like any other app. You don't need the code or anything else.

| System | Install |
|---|---|
| **macOS** | Open the `.dmg` and drag **Mock Interviewer** into Applications |
| **Windows** 10 / 11 | Unzip the `.zip` anywhere and open **Mock Interviewer.exe** inside the folder |
| **Linux** | Not packaged yet: [run it from the code](#run-from-the-code) |

**First launch:** the app isn't signed with a paid developer certificate yet, so your system warns you once.
- macOS: right-click the app → **Open** → **Open**. (Or System Settings → Privacy & Security → **Open Anyway**.)
- Windows: on the blue SmartScreen box, click **More info** → **Run anyway**.

**Set up a model:** the app opens on the Settings screen if no model is set up yet. Choose one:
- **Google Gemini:** paste a free API key from [Google AI Studio](https://aistudio.google.com/apikey), press **Test connection**, then **Save**.
- **Ollama** (everything stays on your computer): install [Ollama](https://ollama.com), run `ollama pull qwen3:8b`, then in Settings choose "Ollama, LM Studio or OpenAI", press **Find models**, pick the model and **Save**.

Keys are kept in your system's keychain (macOS Keychain or Windows Credential Manager) and are only sent to the provider you chose. Your interviews and settings are saved on your computer, in `~/Library/Application Support/AiMockInterviewer` on macOS and `%LOCALAPPDATA%\AiMockInterviewer` on Windows. The Settings screen shows the exact folder.

## Run from the code

For developers, Linux users, or anyone who wants the latest code. You need [uv](https://docs.astral.sh/uv/getting-started/installation/) (it installs Python 3.11+ for you if needed) and [Node.js](https://nodejs.org) 20 or newer.

### Quick start (macOS and Linux)

```bash
git clone https://github.com/hamidshehzad815/MockAi_Interview.git
cd MockAi_Interview
scripts/start.sh
```

Then open <http://127.0.0.1:8000> and set up a model on the Settings screen.

### Step by step (any system, including Windows)

```bash
cd frontend
npm install
npm run build                      # builds the screens once
cd ../backend
uv sync                            # installs the Python packages
uv run python -m app               # starts the app at http://127.0.0.1:8000
```

After pulling new code, run `npm run build` again (or `scripts/start.sh --rebuild`).

To open it in its own window instead of the browser: `uv run --extra desktop python -m app.desktop` (in `backend/`).

### Build the desktop app yourself

```bash
scripts/build_desktop.sh          # macOS: a .app and a .dmg; Windows (Git Bash): a .zip; Linux: a .tar.gz
```

The result is in `backend/dist/`. A build only runs on the system it was made on (and the processor type: Apple silicon or Intel). Pushing a version tag (for example `v0.1.0`) builds the macOS and Windows installers on GitHub and attaches them to a release.

## Choose your model

The easiest way is the **Settings** screen. Developers can also use a `.env` file (copy `.env.example`); anything saved on the Settings screen takes its place.

| Model | Settings screen | `.env` | Notes |
|---|---|---|---|
| **Google Gemini** (default) | Google Gemini → API key, model | `GEMINI_API_KEY=…`, `GEMINI_MODEL=…` | Free tier available; can be busy at peak times (a "lite" model helps) |
| **Ollama** (local) | Ollama → Find models | `LLM_PROVIDER=openai_compatible`, `OPENAI_MODEL=qwen3:8b` | Run `ollama pull qwen3:8b` first; nothing leaves your computer |
| **LM Studio** (local) | LM Studio → Find models | `LLM_PROVIDER=openai_compatible`, `OPENAI_BASE_URL=http://localhost:1234/v1`, `OPENAI_MODEL=…` | Start LM Studio's local server first |
| **OpenAI or another compatible service** | OpenAI → API key, model | `LLM_PROVIDER=openai_compatible`, `OPENAI_BASE_URL=…`, `OPENAI_API_KEY=…`, `OPENAI_MODEL=…` | Any service with the OpenAI chat API |

**Test connection** on the Settings screen (or `uv run python -m app.llm.check` in `backend/`) makes one tiny request and tells you whether the model works. Larger models give better questions and fairer scores; small local models work but are less reliable.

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
  api/         HTTP routes (incl. settings), security, serving the screens
  core/        settings: .env, saved settings, keys in the keychain
  desktop.py   the desktop app: own window, per-user data folder
  llm/         Gemini and OpenAI-compatible providers, retries
  documents/   PDF/DOCX/text → Markdown, OCR, removing personal details, extraction
  interview/   interview outline, question writing, the interview flow
  scoring/     scoring one question (standalone) and the final review
  drill/       practice mode: weak questions, new questions, scored attempts
  reports/     the report and its Markdown version
  progress.py  scores over time, per topic and level
  topics/      topic guides for the tuned topics
  prompts/     every prompt, as a Markdown file
  evals/       the scorer check
  storage/     one JSON file per interview or drill under data/
backend/evals/hand_scored/   sample answers with expected scores
backend/packaging/           desktop app recipe (PyInstaller) and icons
frontend/src/                the screens
scripts/                     start.sh (run from the code), build_desktop.sh (build the app)
```

## Roadmap

- **Version 2 (built, in the next download):**
  - number scores in the report and history;
  - practice mode: single questions with instant feedback and retries;
  - progress tracking: see how your scores change over time;
  - choose what to be judged on, and get questions only about that.
- **Version 3, voice:** answer by speaking, with local speech-to-text and voices.
- More tuned topics, and a larger set of answers scored by people to keep the scorer honest.

## Contributing

Contributions are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)
