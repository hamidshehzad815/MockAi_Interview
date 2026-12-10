# Contributing

Thanks for helping make interview practice free and honest for everyone. This guide explains how to set up the project, the rules every change must follow, and how to send a change.

## Principles (please read first)

These are not up for debate in a pull request; open an issue if you think one should change.

1. **Local-first and private.** There is no project server. Only calls to the model the user chose leave the computer. Never add telemetry, analytics, remote logging, or anything loaded from the internet (fonts, scripts, images).
2. **User data stays local.** Resumes, job postings, answers and reports live in `data/`, which is never committed. Never log resume text, answers or keys.
3. **Personal details are removed** from documents before any text is sent to a model.
4. **Rubric first.** A question's rubric and key points are written together with the question, before any answer exists, and scoring always uses them.
5. **Scoring stays standalone:** it can score one question on its own and doesn't depend on how the answer was entered (text now, voice later).
6. **Honest scoring:** every score and band comes with quoted evidence and says how many answers it is based on. Never score confidence, integrity, appearance or other personal traits.

## Set up

You need [uv](https://docs.astral.sh/uv/) and Node.js 20+.

```bash
cp .env.example .env     # optional: or set the model on the app's Settings screen
cd backend && uv sync
cd ../frontend && npm install
```

Run the backend with `uv run uvicorn app.main:app --reload` (in `backend/`) and the screens with `npm run dev` (in `frontend/`), then open <http://127.0.0.1:5173>.

Desktop app: `uv run --extra desktop python -m app.desktop` (in `backend/`) opens the app in its own window; `scripts/build_desktop.sh` builds the installer for your system. Tests never touch your real keychain (they use an in-memory one) or your real data folder.

## Before you send a change

Backend (from `backend/`):

```bash
uv run ruff check . && uv run ruff format --check .
uv run pytest
```

Frontend (from `frontend/`):

```bash
npm run typecheck && npm run lint && npm test && npm run build
```

- **Tests never use the network.** Use the fake providers in `backend/tests/` (`ScriptedLLM`, `FakeProvider`). Real model calls belong in tests marked `@pytest.mark.live`.
- **No real personal data** in tests, fixtures or examples: use made-up names like "Alex Testperson" and `example.com` addresses.
- Add or update tests for every change in behaviour.

## Style

- Python: type hints everywhere, small modules with clear names, no premature abstraction. Ruff formats and lints (line length 100).
- Model output that code relies on must be **structured JSON checked against a schema**, and the code must cope when it's invalid.
- Prompts live as Markdown files in `backend/app/prompts/`, not as long strings in code. User text goes between tags and is treated as data.
- Error messages must be safe to show: never include the key, a prompt, an answer or document text.
- TypeScript: strict types; `src/api.ts` is the only place that talks to the server.
- Write for the user in plain, short sentences.

## Good first contributions

- **Score sample answers by hand.** The files in `backend/evals/hand_scored/` hold sample answers with expected scores. Many are drafts (`"reviewed": false`). Reviewing them, or adding answers for a topic, directly improves the scorer. Run `uv run python -m app.evals.check --topic <name>` to see how the scorer compares.
- **Improve a topic guide** in `backend/app/topics/guides/`, or propose a new tuned topic (a guide plus at least 10 hand-scored answers).
- Accessibility and wording improvements in the screens.

## Pull requests

- Keep each pull request to one focused change, with a short description of what and why.
- Discuss larger changes (new dependencies, new providers, changes to scoring rules) in an issue first.
- New dependencies must have a permissive license (MIT, BSD, Apache-2.0 or similar).

By contributing, you agree that your contributions are licensed under the [MIT License](LICENSE).
