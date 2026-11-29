"""Check that the configured LLM works: `uv run python -m app.llm.check`.

Makes one tiny real request. Prints the model and response time, or a clear error.
Never prints the API key.
"""

import asyncio
import sys
import time

from pydantic import BaseModel

from app.core.user_settings import effective_settings
from app.llm import LLMError, LLMProvider, get_provider

SYSTEM = "You are a connectivity check. Follow the instructions exactly."
PROMPT = 'Reply with JSON: {"ok": true}'
# A check should answer fast: one try, 20 s at most.
CHECK_TIMEOUT_S = 20.0
LABELS = {"gemini": "Gemini", "openai-compatible": "OpenAI-compatible server"}


class CheckReply(BaseModel):
    ok: bool


async def run_check(provider: LLMProvider) -> str:
    """One tiny JSON request. Returns a one-line success message or raises `LLMError`."""
    started = time.monotonic()
    reply = await provider.generate_json(
        system=SYSTEM, prompt=PROMPT, schema=CheckReply, temperature=0
    )
    elapsed = time.monotonic() - started
    if not reply.ok:
        raise LLMError(f"{provider.name} answered, but not as expected")
    label = LABELS.get(provider.name, provider.name.capitalize())
    return f"{label} OK (model {provider.model}, {elapsed:.1f}s)"


def main() -> int:
    try:
        provider = get_provider(
            effective_settings(), timeout_s=CHECK_TIMEOUT_S, transient_retries=0
        )
        print(asyncio.run(run_check(provider)))
    except LLMError as exc:
        print(f"LLM check failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
