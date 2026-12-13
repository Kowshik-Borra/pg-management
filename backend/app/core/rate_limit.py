from collections import defaultdict, deque
from collections.abc import Callable
from threading import Lock
import time

from fastapi import Request

from app.core.exceptions import RateLimitError


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter keyed by (scope, client_ip)."""

    def __init__(self) -> None:
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, *, scope: str, key: str, limit: int, window_seconds: int = 60) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        bucket_key = (scope, key)

        with self._lock:
            q = self._hits[bucket_key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit:
                raise RateLimitError(
                    f"Rate limit exceeded for {scope}; try again shortly",
                    error_code="RATE_LIMIT_EXCEEDED",
                )
            q.append(now)

            # Evict stale buckets when map grows large to prevent unbounded memory growth.
            if len(self._hits) > 2048:
                stale_keys = [
                    k
                    for k, entries in self._hits.items()
                    if not entries or entries[-1] <= cutoff
                ]
                for stale in stale_keys:
                    del self._hits[stale]

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


rate_limiter = SlidingWindowRateLimiter()


def rate_limit_dependency(
    *,
    scope: str,
    limit_getter: Callable[[], int],
    window_seconds: int = 60,
) -> Callable[[Request], None]:
    """Return a FastAPI dependency that enforces a per-IP sliding-window rate limit."""

    def _enforce(request: Request) -> None:
        client_host = request.client.host if request.client else "unknown"
        rate_limiter.check(
            scope=scope,
            key=client_host,
            limit=limit_getter(),
            window_seconds=window_seconds,
        )

    return _enforce
