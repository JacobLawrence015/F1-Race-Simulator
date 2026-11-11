"""Polite HTTP fetching (brief 7.1: respect rate limits, cache everything).

One `PoliteFetcher` per source sends one request at a time, keeps a fixed minimum spacing between
requests, honours HTTP 429 (`Retry-After` when given), and retries server errors and network failures
with growing waits. The network call itself is a `Transport` function that is passed in, so tests run
with a fake one and never touch the network. Offline work never creates a fetcher at all.
"""
from __future__ import annotations

import time
from typing import Callable

from f1sim import __version__
from f1sim.data.raw_cache import Response
from f1sim.errors import SourceError

# Names the application, as Jolpica asks; carries no personal details.
USER_AGENT = f"f1sim/{__version__} (personal non-commercial research project)"
MAX_RETRY_AFTER_S = 900.0

Transport = Callable[[str, dict, float], Response]


class TransientError(Exception):
    """A network failure worth retrying (connection reset, timeout, DNS hiccup)."""


def requests_transport() -> Transport:
    """The real network transport (one `requests.Session`, so connections are reused)."""
    import requests

    session = requests.Session()

    def get(url: str, headers: dict, timeout: float) -> Response:
        try:
            r = session.get(url, headers=headers, timeout=timeout)
        except requests.RequestException as exc:
            raise TransientError(f"{type(exc).__name__}: {exc}") from None
        return Response(r.status_code, dict(r.headers), r.content)

    return get


class PoliteFetcher:
    def __init__(self, source: str, transport: Transport, *, min_interval_s: float, max_attempts: int = 5,
                 backoff_s: float = 10.0, timeout_s: float = 60.0,
                 clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep) -> None:
        self.source = source
        self.transport = transport
        self.min_interval_s = min_interval_s
        self.max_attempts = max_attempts
        self.backoff_s = backoff_s
        self.timeout_s = timeout_s
        self.clock = clock
        self.sleep = sleep
        self.requests_made = 0
        self.throttled = 0
        self.retried = 0
        self._last: float | None = None

    def _wait_turn(self) -> None:
        if self._last is not None:
            wait = self._last + self.min_interval_s - self.clock()
            if wait > 0:
                self.sleep(wait)
        self._last = self.clock()

    def get(self, url: str) -> Response:
        """The first response that is neither throttled nor a server error, after polite retries."""
        headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        problem = ""
        for attempt in range(1, self.max_attempts + 1):
            self._wait_turn()
            self.requests_made += 1
            try:
                response = self.transport(url, headers, self.timeout_s)
            except TransientError as exc:
                problem, delay = str(exc), self.backoff_s * 2 ** (attempt - 1)
            else:
                if response.status == 429:
                    self.throttled += 1
                    retry_after = response.headers.get("Retry-After") or response.headers.get("retry-after")
                    try:
                        delay = min(float(retry_after), MAX_RETRY_AFTER_S)
                    except (TypeError, ValueError):
                        delay = self.backoff_s * 2 ** (attempt - 1)
                    problem = "HTTP 429 (throttled)"
                elif 500 <= response.status < 600:
                    problem, delay = f"HTTP {response.status}", self.backoff_s * 2 ** (attempt - 1)
                else:
                    return response
            if attempt < self.max_attempts:
                self.retried += 1
                self.sleep(delay)
        raise SourceError(f"{self.source}: gave up on {url} after {self.max_attempts} attempts ({problem})")
