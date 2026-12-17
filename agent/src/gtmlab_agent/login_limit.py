"""In-memory brute-force guard for /auth/login (#157).

Per client IP only. Each attempt is recorded the moment it arrives (before any await, so a burst
of concurrent requests cannot slip past the check) and forgiven when the code turns out right, so
only failures count. Past the limit the IP gets 429 with Retry-After; every further attempt while
blocked is recorded too, so the backoff grows (capped at five windows). There is deliberately no
global cap that blocks: a few IPs must not be able to lock everyone out. A global flood is shown
as an alert in the organizer panel instead (`/organizer/security`).

One ECS task serves the event (desired_count = 1), so process memory is enough; with several tasks
each would keep its own counters.
"""

import time
from collections import deque


class LoginLimiter:
    def __init__(self, per_ip: int, window_s: float = 60.0) -> None:
        self.per_ip, self.window_s = per_ip, window_s
        self.max_backoff_s = 5 * window_s
        self._ip: dict[str, deque[float]] = {}
        self._blocked_until: dict[str, float] = {}

    def record(self, ip: str, now: float | None = None) -> int:
        """Count one attempt. Returns the seconds to wait (> 0 means: answer 429)."""
        now = time.monotonic() if now is None else now
        q = self._ip.setdefault(ip, deque())
        while q and now - q[0] > self.window_s:
            q.popleft()
        q.append(now)
        over = len(q) - self.per_ip
        if over > 0:
            self._blocked_until[ip] = now + min(self.window_s * over, self.max_backoff_s)
        wait = self._blocked_until.get(ip, 0.0) - now
        if wait <= 0:
            self._blocked_until.pop(ip, None)
            return 0
        return int(wait) + 1

    def forgive(self, ip: str) -> None:
        """The attempt was a right code: it does not count."""
        q = self._ip.get(ip)
        if q:
            q.pop()
            if not q:
                del self._ip[ip]
