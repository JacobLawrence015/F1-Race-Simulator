"""Circuit history from earlier seasons (Stage 5; approved by you 2026-11-15 under D-036; DECISIONS.md D-051).

Freezes OpenF1 race-session data for 2023 to 2025: `race_control` (flags, Safety Car and VSC messages) and
`pit` (pit-lane durations), for every Grand Prix race (not sprints). It goes through the same polite
fetcher and raw cache as the season freeze. The calendars are kept as dated versions.

Use (MATHS.md 9 and 11; justified as transferable components in D-051):
- **Neutralisation rates by circuit.** Safety Car, VSC and red-flag counts per race at each circuit.
  These are mainly a property of the circuit (walls, run-off, recovery access).
- **Pit-lane times by circuit,** from pit-lane geometry, which carries over between seasons (Stage 5b).

All of it is from seasons before 2026, so it is public before every 2026 race and cannot leak race k's
data. It is read here, in the data layer, not through a 2026 snapshot.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable

import pandas as pd

from f1sim.data.freeze import SourceReport, _Worker, content_hash
from f1sim.data.http import PoliteFetcher, Transport, requests_transport
from f1sim.data.normalise import rc_kind
from f1sim.data.plan import PlannedRequest
from f1sim.data.raw_cache import RawCache, utc_now
from f1sim.data.sources import openf1
from f1sim.errors import ConfigError, MissingDataError
from f1sim.models.params import format_utc

SEASONS = (2023, 2024, 2025)
ENDPOINTS = ("race_control", "pit")


def grand_prix_races(meetings: list[dict], sessions: list[dict]) -> list[tuple[dict, dict]]:
    """(meeting, session) for every Grand Prix race that ran: not a sprint, not testing, not cancelled."""
    by_key = {m["meeting_key"]: m for m in meetings}
    out = []
    for s in sessions:
        m = by_key.get(s["meeting_key"])
        if m is None or openf1.is_testing(m) or m.get("is_cancelled") or s.get("is_cancelled"):
            continue
        if s.get("session_type") == "Race" and s.get("session_name") == "Race":
            out.append((m, s))
    return sorted(out, key=lambda pair: pair[1]["date_start"])


def plan(meetings: list[dict], sessions: list[dict]) -> list[PlannedRequest]:
    reqs = []
    for m, s in grand_prix_races(meetings, sessions):
        for ep in ENDPOINTS:
            reqs.append(PlannedRequest(openf1.SOURCE, f"{openf1.BASE}/{ep}?session_key={s['session_key']}",
                                       f"{s.get('year', '')} {m['meeting_name']} race", ep))
    return reqs


@dataclass
class HistoryReport:
    mode: str
    started: str
    finished: str
    seasons: tuple[int, ...]
    planned: int
    report: SourceReport
    served_bytes: int = 0
    stored_bytes: int = 0
    content_hash: str = ""
    index_path: str | None = None


def run_history(data_dir: Path, seasons: tuple[int, ...] = SEASONS, *, offline: bool = False, dry_run: bool = False,
                limit: int | None = None, transport_factory: Callable[[], Transport] = requests_transport,
                sleep: Callable[[float], None] = time.sleep, progress: Callable[[str], None] = print,
                now: datetime | None = None) -> HistoryReport:
    if offline and dry_run:
        raise ConfigError("--offline and --dry-run cannot be combined")
    bad = [s for s in seasons if s >= 2026 or s < 2023]
    if bad:
        raise ConfigError(f"history seasons must be 2023 to 2025 (OpenF1 starts in 2023), got {bad}")
    mode = "offline" if offline else "dry-run" if dry_run else "online"
    cache = RawCache(Path(data_dir) / "raw")
    started = now or utc_now()
    report = SourceReport(openf1.SOURCE)
    fetcher = None if offline else PoliteFetcher(openf1.SOURCE, transport_factory(),
                                                 min_interval_s=openf1.MIN_INTERVAL_S, sleep=sleep)
    worker = _Worker(openf1.SOURCE, cache, fetcher, mode, report, progress)
    requests: list[PlannedRequest] = []
    for season in seasons:
        meetings, sessions = (worker.calendar(u) for u in openf1.calendar_urls(season))
        requests += plan(meetings, sessions)
    todo = requests[:limit] if limit is not None else requests
    progress(f"[history] plan: {len(todo)} requests for {len(todo) // 2} Grand Prix races in {', '.join(map(str, seasons))}"
             + (f" (first {limit} of {len(requests)})" if limit is not None else ""))
    if dry_run:
        worker.fetcher = None
    worker.run(todo)
    if fetcher is not None:
        report.requests_made, report.throttled = fetcher.requests_made, fetcher.throttled
    rows = [r for r in report.listing if r["kind"] != "calendar"]
    out = HistoryReport(mode, format_utc(started), format_utc(utc_now()), tuple(seasons), len(todo), report,
                        sum(int(r["bytes"]) for r in rows), sum((cache.root / r["file"]).stat().st_size for r in rows),
                        content_hash({"openf1": report}))
    index_dir = cache.root / "freeze"
    index_dir.mkdir(parents=True, exist_ok=True)
    index = index_dir / f"history-{started:%Y%m%dT%H%M%SZ}-{mode}.json"
    index.write_text(json.dumps({k: v for k, v in vars(out).items() if k != "report"} | {"report": vars(report)},
                                indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    out.index_path = str(index)
    return out


# --- reading the frozen history ---------------------------------------------------------------------

def _latest_calendar(cache: RawCache, season: int) -> tuple[list[dict], list[dict]]:
    out = []
    for url in openf1.calendar_urls(season):
        entry = cache.latest(openf1.SOURCE, url)
        if entry is None:
            raise MissingDataError(f"no cached OpenF1 calendar for {season}; run `f1sim data history`")
        out.append(json.loads(cache.read_entry(entry).decode("utf-8")))
    return out[0], out[1]


def missing_history(raw_root: Path) -> str | None:
    """A warning when the 2023-2025 races are not in the raw cache. The models then use priors instead of the
    circuit's own Safety Car rates and pit-lane times, so the same snapshot gives different parameters."""
    try:
        for season in SEASONS:
            _latest_calendar(RawCache(raw_root), season)
    except MissingDataError:
        return (f"the 2023-2025 race history is not in {raw_root}, so Safety Car rates and the pit-lane time come from priors and "
                "2026 races, not from this circuit's own past (`f1sim data history` downloads it)")
    return None


def circuit_key_of(raw_root: Path, season: int, meeting_key: int) -> int | None:
    meetings, _ = _latest_calendar(RawCache(raw_root), season)
    for m in meetings:
        if m["meeting_key"] == meeting_key:
            return int(m["circuit_key"]) if m.get("circuit_key") is not None else None
    return None


def neutralisation_history(raw_root: Path, seasons: tuple[int, ...] = SEASONS) -> pd.DataFrame:
    """One row per frozen Grand Prix race: season, circuit_key, circuit_short_name, session_key, and the
    numbers of Safety Car, VSC and red-flag periods (counted by their deployment messages)."""
    cache = RawCache(raw_root)
    rows = []
    for season in seasons:
        meetings, sessions = _latest_calendar(cache, season)
        for m, s in grand_prix_races(meetings, sessions):
            url = f"{openf1.BASE}/race_control?session_key={s['session_key']}"
            if not cache.has(openf1.SOURCE, url):
                continue
            body, entry = cache.read(openf1.SOURCE, url)
            msgs = json.loads(body.decode("utf-8")) if entry.http_status == 200 else []
            kinds = [rc_kind(r.get("message"), r.get("category"), r.get("flag")) for r in msgs]
            rows.append({"season": season, "circuit_key": m.get("circuit_key"),
                         "circuit_short_name": m.get("circuit_short_name"), "meeting_name": m.get("meeting_name"),
                         "session_key": s["session_key"], "sc": kinds.count("SC_DEPLOYED"),
                         "vsc": kinds.count("VSC_DEPLOYED"), "red": kinds.count("RED_FLAG")})
    return pd.DataFrame(rows)
