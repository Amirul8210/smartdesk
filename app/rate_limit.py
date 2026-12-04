import time
from collections import defaultdict, deque


class RateLimiter:
    """Allow `limit` calls per `window` seconds for each key (kept in memory)."""

    def __init__(self, limit: int, window: int):
        self.limit, self.window = limit, window
        self.calls = defaultdict(deque)

    def allow(self, key: str, at: float | None = None) -> bool:
        at = time.monotonic() if at is None else at
        calls = self.calls[key]
        while calls and at - calls[0] >= self.window:
            calls.popleft()
        if len(calls) >= self.limit:
            return False
        calls.append(at)
        return True
