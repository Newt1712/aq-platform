"""aqp.http: retry only what can succeed later, honour server rate-limit hints, never leak secret URLs."""
import email.message
import io
import urllib.error

import pytest

from aqp import http


def _headers(**kv):
    m = email.message.Message()
    for k, v in kv.items():
        m[k.replace("_", "-")] = str(v)
    return m


def _http_error(code, **hdrs):
    return urllib.error.HTTPError("https://x.test/?key=SECRET", code, "err", _headers(**hdrs), io.BytesIO(b""))


class _Resp(io.BytesIO):
    def __init__(self, body=b"ok", **hdrs):
        super().__init__(body)
        self.headers = _headers(**hdrs)


@pytest.fixture
def run(monkeypatch):
    """Feed urlopen a scripted sequence of responses/errors; record sleeps instead of sleeping."""
    sleeps, calls = [], []

    def _run(script, **kw):
        seq = iter(script)

        def fake_urlopen(req, timeout):
            calls.append(req.full_url)
            item = next(seq)
            if isinstance(item, Exception):
                raise item
            return item

        monkeypatch.setattr(http.urllib.request, "urlopen", fake_urlopen)
        monkeypatch.setattr(http.time, "sleep", sleeps.append)
        return http.get("https://x.test/?key=SECRET", **kw)

    _run.sleeps, _run.calls = sleeps, calls
    return _run


def test_returns_body(run):
    assert run([_Resp(b"hello")]) == b"hello"
    assert run.sleeps == []


def test_404_is_not_retried(run):
    with pytest.raises(urllib.error.HTTPError):
        run([_http_error(404), _Resp()], attempts=5)
    assert len(run.calls) == 1 and run.sleeps == []


def test_429_waits_for_retry_after(run):
    assert run([_http_error(429, Retry_After=7), _Resp(b"ok")]) == b"ok"
    assert run.sleeps == [7.0]


def test_429_falls_back_to_ratelimit_reset(run):
    run([_http_error(429, X_Ratelimit_Reset=12), _Resp()])
    assert run.sleeps == [12.0]


def test_5xx_and_network_errors_back_off_with_jitter(run):
    run([_http_error(503), urllib.error.URLError("down"), _Resp()], backoff=10)
    assert len(run.sleeps) == 2
    assert 7.5 <= run.sleeps[0] <= 12.5 and 15.0 <= run.sleeps[1] <= 25.0


def test_wait_is_capped(run):
    run([_http_error(429, Retry_After=99999), _Resp()])
    assert run.sleeps == [http.MAX_WAIT_S]


def test_gives_up_after_attempts(run):
    with pytest.raises(urllib.error.HTTPError):
        run([_http_error(503)] * 3, attempts=3)
    assert len(run.calls) == 3


def test_secret_url_never_leaks(run, caplog):
    with pytest.raises(SystemExit) as exc:
        run([_http_error(429, Retry_After=1), _http_error(401)], secret_in_url=True)
    assert "SECRET" not in str(exc.value) and "401" in str(exc.value)
    assert "SECRET" not in caplog.text


def test_limiter_spaces_requests(monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(http.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(http.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    lim = http.RateLimiter(per_minute=60)
    for _ in range(4):
        lim.acquire()
    assert clock[0] == pytest.approx(3.0)  # first is free, then one per second


def test_limiter_pauses_when_quota_used_up(monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(http.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(http.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    lim = http.RateLimiter(per_minute=600, burst=10)
    lim.observe(_headers(X_Ratelimit_Remaining=0, X_Ratelimit_Reset=30))
    lim.acquire()
    assert clock[0] == pytest.approx(30.0)
