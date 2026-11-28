"""The retry rules every provider shares.

- busy, rate limited, network problem or timeout: retried `transient_retries` times,
  waiting 1 s, 2 s, 4 s… (`retry_delay_s` doubles)
- broken or empty output: retried once
- anything else (bad key, unknown model…): not retried
"""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from typing import TypeVar

from app.llm.errors import LLMError, LLMInvalidOutput, LLMRateLimited, LLMUnavailable

logger = logging.getLogger(__name__)

R = TypeVar("R")

DEFAULT_TIMEOUT_S = 45.0
TRANSIENT_RETRIES = 2
INVALID_OUTPUT_RETRIES = 1


async def with_retries(
    send: Callable[[], Awaitable[str]],
    parse: Callable[[str], R],
    *,
    transient_retries: int,
    retry_delay_s: float,
    log_name: str,
) -> R:
    """Call `send()` and `parse()` its text, retrying by the rules above."""
    transient_left = transient_retries
    invalid_left = INVALID_OUTPUT_RETRIES
    attempt = 0
    while True:
        attempt += 1
        started = time.monotonic()
        try:
            result = parse(await send())
        except LLMInvalidOutput as exc:
            _log(log_name, attempt, started, exc)
            if invalid_left > 0:
                invalid_left -= 1
                continue
            raise
        except (LLMRateLimited, LLMUnavailable) as exc:
            _log(log_name, attempt, started, exc)
            if transient_left > 0:
                used = transient_retries - transient_left
                transient_left -= 1
                await asyncio.sleep(retry_delay_s * (2**used))
                continue
            raise
        except LLMError as exc:
            _log(log_name, attempt, started, exc)
            raise
        _log(log_name, attempt, started, None)
        return result


def _log(name: str, attempt: int, started: float, error: Exception | None) -> None:
    # Metadata only: never the key, the prompt or the model's answer.
    logger.debug(
        "%s attempt=%d duration=%.2fs result=%s",
        name,
        attempt,
        time.monotonic() - started,
        type(error).__name__ if error else "ok",
    )
