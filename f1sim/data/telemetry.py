"""Freeze OpenF1 car telemetry for chosen sessions (Stage 4b; approved by you 2026-11-12, rules in D-036).

Requests: `car_data?session_key=<k>&driver_number=<n>`, one per driver per session. That is speed,
throttle, brake, rpm and gear, about four samples a second. They are planned from a snapshot:
- sessions of the chosen codes (default qualifying and race);
- completed, non-holdout events only (holdout telemetry is not downloaded, D-037);
- the drivers on each session's entry list.

The downloads go through the same polite fetcher and raw cache as the season freeze (D-025), so
they resume, never fetch an entry twice, and keep OpenF1's rate. The body is stored gzip-compressed
and is only ever parsed as data. An index of every entry is written to `raw/freeze/`.
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

import pandas as pd

from f1sim.data.asof import DataView
from f1sim.data.freeze import SourceReport, _Worker, content_hash
from f1sim.data.http import PoliteFetcher, Transport, requests_transport
from f1sim.data.plan import PlannedRequest
from f1sim.data.raw_cache import RawCache, utc_now
from f1sim.data.sources import openf1
from f1sim.errors import ConfigError
from f1sim.models.params import format_utc

DEFAULT_SESSIONS = ("Q", "R")


def car_data_url(session_key: int, driver_number: int) -> str:
    return f"{openf1.BASE}/car_data?driver_number={int(driver_number)}&session_key={int(session_key)}"


def plan_from_frames(events: pd.DataFrame, sessions: pd.DataFrame, entries: pd.DataFrame, *,
                     session_codes: tuple[str, ...], exclude: set[str]) -> list[PlannedRequest]:
    """Requests for the chosen sessions of completed, non-excluded events, in round and session order."""
    done = events[events["completed"].fillna(False).astype(bool) & ~events["event_id"].isin(exclude)]
    rounds = dict(zip(done["event_id"], done["round"]))
    chosen = sessions[sessions["event_id"].isin(rounds) & sessions["session_code"].isin(session_codes)
                      & sessions["openf1_session_key"].notna()].copy()
    chosen["_order"] = [(rounds[e], session_codes.index(c)) for e, c in zip(chosen["event_id"], chosen["session_code"])]
    out: list[PlannedRequest] = []
    for s in chosen.sort_values("_order").itertuples(index=False):
        drivers = entries[(entries["session_id"] == s.session_id) & entries["car_number"].notna()]
        for d in drivers.sort_values("car_number").itertuples(index=False):
            out.append(PlannedRequest(openf1.SOURCE, car_data_url(s.openf1_session_key, d.car_number),
                                      f"{s.session_id} {d.driver_id}", "car_data"))
    return out


def plan(view: DataView, session_codes: tuple[str, ...] = DEFAULT_SESSIONS) -> list[PlannedRequest]:
    unknown = [c for c in session_codes if c not in ("FP1", "FP2", "FP3", "SQ", "S", "Q", "R")]
    if unknown:
        raise ConfigError(f"unknown session code(s): {', '.join(unknown)}")
    return plan_from_frames(view.table("events"), view.table("sessions"), view.table("entries"),
                            session_codes=tuple(session_codes), exclude=set(view.exclude_events))


@dataclass
class TelemetryReport:
    mode: str
    started: str
    finished: str
    planned: int
    report: SourceReport
    served_bytes: int = 0      # uncompressed bodies of the entries in this run's set
    stored_bytes: int = 0      # their gzip files on disk
    content_hash: str = ""
    index_path: str | None = None
    first_entry: dict = field(default_factory=dict)


def run_telemetry(data_dir: Path, requests: list[PlannedRequest], *, offline: bool = False, dry_run: bool = False,
                  limit: int | None = None, transport_factory: Callable[[], Transport] = requests_transport,
                  min_interval_s: float = openf1.MIN_INTERVAL_S, sleep: Callable[[float], None] = time.sleep,
                  progress: Callable[[str], None] = print, now: datetime | None = None) -> TelemetryReport:
    if offline and dry_run:
        raise ConfigError("--offline and --dry-run cannot be combined")
    mode = "offline" if offline else "dry-run" if dry_run else "online"
    cache = RawCache(Path(data_dir) / "raw")
    started = now or utc_now()
    todo = requests[:limit] if limit is not None else requests
    report = SourceReport(openf1.SOURCE)
    fetcher = None if (offline or dry_run) else PoliteFetcher(openf1.SOURCE, transport_factory(),
                                                               min_interval_s=min_interval_s, sleep=sleep)
    worker = _Worker(openf1.SOURCE, cache, fetcher, mode, report, progress)
    progress(f"[telemetry] plan: {len(todo)} car_data requests"
             + (f" (first {limit} of {len(requests)})" if limit is not None else ""))
    t0 = time.perf_counter()
    worker.run(todo)
    report.seconds = round(time.perf_counter() - t0, 1)
    if fetcher is not None:
        report.requests_made, report.throttled = fetcher.requests_made, fetcher.throttled
    served = sum(int(row["bytes"]) for row in report.listing)
    stored = sum((cache.root / row["file"]).stat().st_size for row in report.listing)
    out = TelemetryReport(mode, format_utc(started), format_utc(utc_now()), len(todo), report, served, stored,
                          content_hash({"openf1": report}), first_entry=report.listing[0] if report.listing else {})
    index_dir = cache.root / "freeze"
    index_dir.mkdir(parents=True, exist_ok=True)
    index = index_dir / f"telemetry-{started:%Y%m%dT%H%M%SZ}-{mode}.json"
    payload = {**{k: v for k, v in asdict(out).items() if k != "report"}, "report": asdict(report)}
    index.write_text(json.dumps(payload, indent=1, ensure_ascii=False), encoding="utf-8")
    out.index_path = str(index)
    return out
