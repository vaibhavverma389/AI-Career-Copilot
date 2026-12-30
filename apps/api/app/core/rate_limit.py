import asyncio
import time
from collections import defaultdict, deque


class SlidingWindowRateLimiter:
    """In-memory async-safe sliding-window rate limiter keyed by client/user + bucket."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()

    async def check(self, key: str, limit: int, window_seconds: int = 60) -> tuple[bool, int, int]:
        now = time.monotonic()
        cutoff = now - window_seconds
        async with self._lock:
            bucket = self._hits[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                retry_after = max(1, int(window_seconds - (now - bucket[0])))
                return False, 0, retry_after
            bucket.append(now)
            remaining = max(0, limit - len(bucket))
            return True, remaining, 0

    async def reset(self) -> None:
        async with self._lock:
            self._hits.clear()


rate_limiter = SlidingWindowRateLimiter()
