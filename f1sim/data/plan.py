"""A planned raw request: what to fetch and a human-readable label."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PlannedRequest:
    source: str
    url: str          # for a paged request: the URL without limit/offset
    label: str        # e.g. "São Paulo Grand Prix / Race"
    kind: str         # endpoint, e.g. "laps"
    paged: bool = False
