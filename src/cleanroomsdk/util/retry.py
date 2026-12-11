"""Bounded exponential backoff for retryable remote errors (HTTP 429 / 5xx, TEMPORARILY_UNAVAILABLE).

The clock (``sleep``) and the jitter source (``rand``) are injectable so tests run instantly.
When attempts run out the last exception is re-raised unchanged; callers map it to
``RemoteError`` (exit 40) where appropriate.
"""
from __future__ import annotations

import random
import time
from typing import Callable, TypeVar

T = TypeVar("T")

RETRYABLE_ERROR_CODES = frozenset(
    {"TEMPORARILY_UNAVAILABLE", "TOO_MANY_REQUESTS", "REQUEST_LIMIT_EXCEEDED", "INTERNAL_ERROR", "SERVICE_UNAVAILABLE"}
)


def _status_code(exc: BaseException) -> int | None:
    """Best-effort HTTP status from an SDK error, a requests error, or a test fake."""
    for attr in ("status_code", "http_status"):
        value = getattr(exc, attr, None)
        if isinstance(value, int):
            return value
    response = getattr(exc, "response", None)
    value = getattr(response, "status_code", None)
    return value if isinstance(value, int) else None


def is_retryable(exc: BaseException) -> bool:
    """True for HTTP 429, HTTP 5xx and ``TEMPORARILY_UNAVAILABLE``-style SDK errors."""
    try:  # databricks-sdk maps HTTP status to typed errors
        from databricks.sdk.errors import InternalError, TemporarilyUnavailable, TooManyRequests

        if isinstance(exc, (TooManyRequests, TemporarilyUnavailable, InternalError)):
            return True
    except ImportError:  # pragma: no cover - the SDK is a hard dependency
        pass
    code = _status_code(exc)
    if code is not None and (code == 429 or 500 <= code <= 599):
        return True
    error_code = getattr(exc, "error_code", None)
    return isinstance(error_code, str) and error_code.upper() in RETRYABLE_ERROR_CODES


def backoff_delay(attempt: int, *, base: float = 2, cap: float = 32, jitter: float = 0.2, rand: Callable[[], float] = random.random) -> float:
    """Delay before retry number ``attempt`` (0-based): ``min(cap, base**attempt)`` scaled by ±``jitter``."""
    delay = min(float(cap), float(base) ** attempt)
    return max(0.0, delay * (1 + jitter * (2 * rand() - 1)))


def retry(
    fn: Callable[[], T],
    *,
    attempts: int = 5,
    base: float = 2,
    cap: float = 32,
    jitter: float = 0.2,
    retry_on: Callable[[BaseException], bool] = is_retryable,
    sleep: Callable[[float], None] = time.sleep,
    rand: Callable[[], float] = random.random,
) -> T:
    """Call ``fn`` up to ``attempts`` times, sleeping with exponential backoff between retryable failures."""
    if attempts < 1:
        raise ValueError("attempts must be >= 1")
    for attempt in range(attempts):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001 - filtered by retry_on, re-raised otherwise
            if attempt == attempts - 1 or not retry_on(exc):
                raise
            sleep(backoff_delay(attempt, base=base, cap=cap, jitter=jitter, rand=rand))
    raise AssertionError("unreachable")  # pragma: no cover
