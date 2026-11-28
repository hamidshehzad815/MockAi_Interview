# AI Mock Interviewer

An open-source, **local-first** AI mock interviewer that helps anyone practice interviews and improve, for free.

> 🚧 **Status: early development.** Version 1 (text-only interview mode) is being built.

## What it does (version 1)

1. Pick a **level** (beginner / intermediate / advanced) and a **topic or role**.
2. Optionally add your **resume** and a **job posting** (PDF, Word .docx, Markdown or plain text; scanned PDFs are read with text recognition on your computer).
3. The AI prepares an interview, then interviews you with realistic follow-up questions.
4. You get a report that scores you across 8 dimensions (topic knowledge, problem solving, communication, and more) with **quoted evidence** and **suggested better answers**.

## Privacy

There is no project server, and everything is stored on your machine.
**Nothing leaves your machine except what you send to the AI provider whose key you entered.** Once local models (Ollama) are supported, using one means nothing leaves your machine at all. Your files are converted on your computer, the original files are never saved, and personal details (name, email, phone, address, profile links) are removed before anything is sent to a remote AI provider.

## Bring your own model

- Version 1 starts with **Google Gemini** using your own API key (Gemini has a free tier).
- Coming next: free local models through [Ollama](https://ollama.com) and other providers.

## Run it locally

> Version 1 is still being built. The interview engine, scoring and the report work, but there are no screens yet: the server only has a health check.

You need Python 3.11 or newer and [uv](https://docs.astral.sh/uv/getting-started/installation/).

```bash
git clone https://github.com/hamidshehzad815/MockAi_Interview.git
cd MockAi_Interview
cp .env.example .env    # then put your Gemini API key in .env
cd backend
uv sync                 # install dependencies
uv run python -m app    # start the server
```

Open <http://127.0.0.1:8000/api/health> to check that it is running. The server only listens on your own computer.

### Development

Run these from the `backend/` folder:

```bash
uv run pytest                                          # tests (no internet needed)
uv run pytest -m live                                  # tests that call Gemini with your key
uv run python -m app.llm.check                         # check that your key and model work
uv run ruff check . && uv run ruff format --check .    # lint and formatting
uv run uvicorn app.main:app --reload                   # server that restarts on code changes
```

## Roadmap

Planned after version 1: voice interviews and a drill mode for practicing individual questions.

## Contributing

Contribution guidelines will be added soon.

## License

To be decided.
