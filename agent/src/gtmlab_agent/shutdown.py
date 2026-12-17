"""Tell long-lived responses (SSE) that the server is going down.

uvicorn closes its listeners and then waits for open connections *before* it runs the lifespan
shutdown, so a stream that waits for the lifespan to end would hold the process until the
graceful timeout. The flag is set from the SIGTERM/SIGINT handler instead, ahead of uvicorn's own.
"""

import asyncio
import signal
from collections.abc import Callable
from types import FrameType
from typing import Any

_SIGNALS = (signal.SIGINT, signal.SIGTERM)


def install(event: asyncio.Event) -> Callable[[], None]:
    """Set `event` on SIGINT/SIGTERM, then run the handler that was there (uvicorn's).

    Call it from the running loop. Returns a function that puts the previous handlers back. It is
    a no-op outside the main thread (test clients), where signals can't be installed.
    """
    loop = asyncio.get_running_loop()
    previous: dict[signal.Signals, Any] = {}

    def make(prev: Any) -> Callable[[int, FrameType | None], None]:
        def handler(signum: int, frame: FrameType | None) -> None:
            loop.call_soon_threadsafe(event.set)
            if callable(prev):
                prev(signum, frame)

        return handler

    try:
        for sig in _SIGNALS:
            previous[sig] = signal.signal(sig, make(signal.getsignal(sig)))
    except ValueError:  # not the main thread
        pass

    def restore() -> None:
        for sig, prev in previous.items():
            signal.signal(sig, prev)

    return restore
