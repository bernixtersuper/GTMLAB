"""In-memory brute-force guard for /auth/login (#157).

Per client IP only (IPv6 by /64). Each attempt is recorded the moment it arrives, before any await,
so a burst of concurrent requests cannot slip past the check. Past `per_ip` attempts in the window
the IP is blocked for `block_s` seconds and answers 429 with Retry-After. While blocked, attempts
are not recorded and do not extend the block, so people on a shared address (venue wifi, carrier
NAT) who keep retrying get in as soon as it expires. The backoff grows only when the same IP trips
the limit again (block_s, 2x, 4x ... capped at five times, or at `max_block_s`). With
`keep_window` (venue networks) a trip keeps its attempts, so the real rate stays `per_ip` per
window however short the blocks are. A right code is not counted and
resets the backoff of its IP. There is deliberately no global cap that blocks: a few IPs must not be able to
lock everyone out. A global flood is shown as an alert in the organizer panel instead.

One ECS task serves the event (desired_count = 1), so process memory is enough; with several tasks
each would keep its own counters.
"""

import ipaddress
import time
from collections import deque


def limiter_key(ip: str) -> str:
    """IPv6 viewers rotate freely inside their /64, so the whole prefix shares one counter."""
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    if addr.version == 6:
        return str(ipaddress.ip_network(f"{addr}/64", strict=False))
    return str(addr)


class LoginLimiter:
    def __init__(
        self,
        per_ip: int,
        window_s: float = 300.0,
        block_s: float = 60.0,
        growth: bool = True,
        max_block_s: float | None = None,
        keep_window: bool = False,
    ) -> None:
        self.per_ip, self.window_s, self.block_s = per_ip, window_s, block_s
        self.max_block_s = max_block_s or (5 * block_s if growth else block_s)
        self.keep_window = keep_window  # a trip does not forget the attempts that caused it
        self._ip: dict[str, deque[float]] = {}
        self._blocked_until: dict[str, float] = {}
        self._strikes: dict[str, int] = {}
        self.clock = time.monotonic  # tests replace it

    def blocked_for(self, ip: str, now: float | None = None) -> int:
        """Seconds left on a block (0 when the IP may try). Records nothing."""
        now = self.clock() if now is None else now
        wait = self._blocked_until.get(limiter_key(ip), 0.0) - now
        return int(wait) + 1 if wait > 0 else 0

    def record(self, ip: str, now: float | None = None) -> int:
        """Count one attempt. Returns the seconds to wait (> 0 means: answer 429)."""
        now = self.clock() if now is None else now
        key = limiter_key(ip)
        if wait := self.blocked_for(ip, now):
            return wait  # blocked: not counted, the block is not extended
        q = self._ip.setdefault(key, deque())
        while q and now - q[0] > self.window_s:
            q.popleft()
        q.append(now)
        if len(q) <= self.per_ip:
            return 0
        if not self.keep_window:
            q.clear()  # the next window starts when the block ends
        self._strikes[key] = self._strikes.get(key, 0) + 1
        block = min(self.block_s * 2 ** (self._strikes[key] - 1), self.max_block_s)
        self._blocked_until[key] = now + block
        return int(block) + 1

    def success(self, ip: str) -> None:
        """A right code does not count as an attempt, and the backoff for this IP starts over."""
        key = limiter_key(ip)
        q = self._ip.get(key)
        if q:
            q.pop()
        self._strikes.pop(key, None)
