"""HTTP GET with retry, back-off and rate limiting, shared by every ingest module (stdlib only).

Retry policy (R14 in IT4043E FINAL_PROJECT_PLAN.md):
- retry only what can succeed later: 408, 425, 429, 5xx gateway/server errors, network errors;
  other 4xx (401, 403, 404, 422 ...) fail at once, because retrying them only burns quota;
- wait for the server's `Retry-After`, else `X-Ratelimit-Reset` on 429, else `backoff * attempt`
  with jitter, so parallel workers do not retry in lockstep;
- every 429 is logged (logger "aqp.http"), never with the URL when it holds a secret.

Pass a shared `RateLimiter` to keep a client under an API limit across calls and threads; it also
pauses when the server reports `X-Ratelimit-Remaining: 0`.
"""
import email.utils
import http.client
import logging
import random
import threading
import time
import urllib.error
import urllib.request

from aqp.config import USER_AGENT

log = logging.getLogger("aqp.http")

RETRY_STATUS = frozenset({408, 425, 429, 500, 502, 503, 504})
MAX_WAIT_S = 300.0


class RateLimiter:
    """Token bucket: at most `per_minute` requests per minute, bursts up to `burst`. Thread-safe."""

    def __init__(self, per_minute: float, burst: int = 1):
        self.rate = per_minute / 60.0
        self.capacity = float(burst)
        self.tokens = float(burst)
        self.updated = time.monotonic()
        self.blocked_until = 0.0
        self.lock = threading.Lock()

    def acquire(self) -> None:
        while True:
            with self.lock:
                now = time.monotonic()
                self.tokens = min(self.capacity, self.tokens + (now - self.updated) * self.rate)
                self.updated = now
                wait = max(self.blocked_until - now, 0.0)
                if wait == 0.0 and self.tokens >= 1.0:
                    self.tokens -= 1.0
                    return
                if wait == 0.0:
                    wait = (1.0 - self.tokens) / self.rate
            time.sleep(wait)

    def observe(self, headers) -> None:
        """Pause every caller until the reset when the server says the quota is used up."""
        remaining, reset = _header_float(headers, "X-Ratelimit-Remaining"), _header_float(headers, "X-Ratelimit-Reset")
        if remaining is not None and remaining <= 0 and reset is not None:
            with self.lock:
                self.blocked_until = max(self.blocked_until, time.monotonic() + min(reset, MAX_WAIT_S))


def _header_float(headers, name: str) -> float | None:
    try:
        value = headers.get(name) if headers is not None else None
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _retry_after(headers) -> float | None:
    """Seconds to wait from `Retry-After` (seconds or HTTP date), else from `X-Ratelimit-Reset`."""
    if headers is None:
        return None
    value = headers.get("Retry-After")
    if value is not None:
        try:
            return max(float(value), 0.0)
        except ValueError:
            try:
                return max(email.utils.parsedate_to_datetime(value).timestamp() - time.time(), 0.0)
            except (TypeError, ValueError):
                pass
    return _header_float(headers, "X-Ratelimit-Reset")


def _is_retryable(e: Exception) -> bool:
    if isinstance(e, urllib.error.HTTPError):
        return e.code in RETRY_STATUS
    return isinstance(e, (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException))


def _fail(e: Exception, secret_in_url: bool):
    if secret_in_url:
        code = f" {e.code}" if isinstance(e, urllib.error.HTTPError) else ""
        raise SystemExit(f"request failed: {type(e).__name__}{code}") from None
    raise e


def get(url: str, *, headers: dict | None = None, timeout: int = 60, attempts: int = 5,
        backoff: float = 5.0, secret_in_url: bool = False, limiter: RateLimiter | None = None) -> bytes:
    """Return the response body.

    attempts: total tries; only retryable errors are tried again (see module docstring).
    backoff: base wait in seconds; try n waits about backoff * n when the server gives no hint.
    secret_in_url: the URL holds a key, so failures and logs never show the URL.
    limiter: shared RateLimiter for this API.
    """
    req = urllib.request.Request(url, headers={**USER_AGENT, **(headers or {})})
    shown = "<url hidden>" if secret_in_url else url
    for attempt in range(1, attempts + 1):
        if limiter is not None:
            limiter.acquire()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                if limiter is not None:
                    limiter.observe(r.headers)
                return r.read()
        except Exception as e:
            if not _is_retryable(e) or attempt == attempts:
                _fail(e, secret_in_url)
            hint = _retry_after(getattr(e, "headers", None)) if isinstance(e, urllib.error.HTTPError) else None
            wait = min(hint if hint is not None else backoff * attempt * random.uniform(0.75, 1.25), MAX_WAIT_S)
            if isinstance(e, urllib.error.HTTPError) and e.code == 429:
                if limiter is not None:
                    limiter.observe({"X-Ratelimit-Remaining": "0", "X-Ratelimit-Reset": str(wait)})
                log.warning("429 rate limited: %s (try %d/%d), waiting %.1f s", shown, attempt, attempts, wait)
            else:
                log.info("retryable %s: %s (try %d/%d), waiting %.1f s", type(e).__name__, shown, attempt, attempts, wait)
            time.sleep(wait)
    raise AssertionError("unreachable")
