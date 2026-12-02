"""In-process token-bucket rate limiter for ingest endpoints."""

import time


class TokenBucketRateLimiter:
    """Simple non-blocking token bucket rate limiter."""

    def __init__(self, rate_per_sec: float, capacity: float) -> None:
        self._rate = rate_per_sec
        self._capacity = capacity
        self._tokens = capacity
        self._last_refill = time.monotonic()

    def allow(self, cost: float = 1.0) -> bool:
        now = time.monotonic()
        elapsed = now - self._last_refill
        self._last_refill = now
        self._tokens = min(self._capacity, self._tokens + elapsed * self._rate)
        if self._tokens >= cost:
            self._tokens -= cost
            return True
        return False


ingest_rate_limiter = TokenBucketRateLimiter(rate_per_sec=500.0, capacity=1000.0)
