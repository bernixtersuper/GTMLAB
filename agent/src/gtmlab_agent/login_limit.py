"""In-memory brute-force guard for /auth/login (#157).

Failed attempts are counted per client IP and across all IPs in a sliding window (one minute; 15 minutes for the organizer, who gets a tighter limiter).
Past the limit the endpoint answers 429 with a Retry-After header, and each further failure inside
the window pushes the unblock time out (backoff, capped at five windows). One ECS task serves the
event, so process memory is enough; with several tasks the limit applies per task.
"""

import time
from collections import deque


class LoginLimiter:
    def __init__(self, per_ip: int, global_: int, window_s: float = 60.0) -> None:
        self.per_ip, self.global_, self.window_s = per_ip, global_, window_s
        self.max_backoff_s = 5 * window_s
        self._ip: dict[str, deque[float]] = {}
        self._all: deque[float] = deque()
        self._blocked_until: dict[str, float] = {}

    def _trim(self, q: deque[float], now: float) -> None:
        while q and now - q[0] > self.window_s:
            q.popleft()

    def retry_after(self, ip: str, now: float | None = None) -> int:
        """Seconds the caller must wait, 0 when the attempt may go ahead."""
        now = time.monotonic() if now is None else now
        wait = self._blocked_until.get(ip, 0.0) - now
        self._trim(self._all, now)
        if len(self._all) >= self.global_:
            wait = max(wait, self.window_s - (now - self._all[0]))
        q = self._ip.get(ip)
        if q is not None:
            self._trim(q, now)
            if not q:
                del self._ip[ip]
        return max(0, int(wait) + 1) if wait > 0 else 0

    def failed(self, ip: str, now: float | None = None) -> None:
        now = time.monotonic() if now is None else now
        q = self._ip.setdefault(ip, deque())
        self._trim(q, now)
        q.append(now)
        self._all.append(now)
        if len(q) >= self.per_ip:
            over = len(q) - self.per_ip
            self._blocked_until[ip] = now + min(self.window_s * (1 + over), self.max_backoff_s)
