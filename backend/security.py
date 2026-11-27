"""Small dependency-free safeguards for public-facing API deployments."""
from __future__ import annotations

from collections import defaultdict, deque
from math import ceil
from time import monotonic

from fastapi import HTTPException, Request


class InMemoryRateLimiter:
    """Per-process sliding-window limiter.

    It protects costly routes in a simple local/single-instance deployment. A
    shared store such as Redis should replace it when the API has multiple
    workers or instances.
    """

    def __init__(self, max_requests: int, window_seconds: int):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._events: dict[tuple[str, str], deque[float]] = defaultdict(deque)

    def retry_after(self, client: str, action: str) -> int | None:
        now = monotonic()
        events = self._events[(client, action)]
        while events and now - events[0] >= self.window_seconds:
            events.popleft()
        if len(events) >= self.max_requests:
            return max(1, ceil(self.window_seconds - (now - events[0])))
        events.append(now)
        return None


def expensive_rate_limit(request: Request) -> None:
    """Limit a costly endpoint without tracking request bodies or personal data."""
    settings = request.app.state.settings
    if not settings.rate_limit_enabled:
        return
    client = request.client.host if request.client else "unknown"
    retry_after = request.app.state.rate_limiter.retry_after(client, request.url.path)
    if retry_after is not None:
        raise HTTPException(
            status_code=429,
            detail="Too many requests to this analysis endpoint. Please wait a moment and try again.",
            headers={"Retry-After": str(retry_after)},
        )
