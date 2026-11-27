"""HTTP GET with retry and back-off, shared by every ingest module (stdlib only)."""
import time
import urllib.request

from aqp.config import USER_AGENT


def get(url: str, *, headers: dict | None = None, timeout: int = 60, attempts: int = 5,
        backoff: float = 5.0, secret_in_url: bool = False) -> bytes:
    """Return the response body. Waits backoff * attempt seconds between tries (429 / network errors).

    secret_in_url: the URL holds a key, so a failure reports the error type only, never the URL.
    """
    req = urllib.request.Request(url, headers={**USER_AGENT, **(headers or {})})
    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:
            if attempt == attempts:
                if secret_in_url:
                    raise SystemExit(f"request failed: {type(e).__name__}") from None
                raise
            time.sleep(backoff * attempt)
