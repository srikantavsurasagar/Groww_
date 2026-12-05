from __future__ import annotations

from backend.app.services.ratelimit import RateLimiter, TokenBucket


def test_token_bucket_refills_over_time(monkeypatch):
    clock = {"now": 0.0}
    monkeypatch.setattr("time.monotonic", lambda: clock["now"])
    bucket = TokenBucket(capacity=2, refill_per_second=1.0)
    assert bucket.consume()
    assert bucket.consume()
    assert not bucket.consume()
    clock["now"] = 1.0
    assert bucket.consume()


def test_rate_limiter_is_per_key(monkeypatch):
    clock = {"now": 0.0}
    monkeypatch.setattr("time.monotonic", lambda: clock["now"])
    limiter = RateLimiter(per_minute=1)
    assert limiter.allow("a")
    assert not limiter.allow("a")
    assert limiter.allow("b")
    limiter.reset("a")
    assert limiter.allow("a")
