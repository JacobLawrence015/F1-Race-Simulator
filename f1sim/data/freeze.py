"""Freeze the raw timing data of a season (Stage 1b; P-006, risk R-01).

Online: refresh each source's calendar (kept as a dated version), plan the requests for every completed
session or round, and download whatever is not cached yet. Already-cached entries are never fetched
again, so a rerun resumes an interrupted freeze and later adds sessions that have completed since. The
season's driver, team and circuit lists are fetched again once a race has finished since the stored copy,
which is kept (D-066).

Offline: no network client is created. The newest cached calendar gives the plan, and the run reports
anything in it that is not cached. Either way an index file lists every entry with its SHA-256. A
content hash over that list identifies the frozen set: an offline rerun reproduces it exactly.
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from f1sim.data.http import PoliteFetcher, Transport, requests_transport
from f1sim.data.plan import PlannedRequest
from f1sim.data.raw_cache import CacheEntry, RawCache, utc_now
from f1sim.data.sources import fia, jolpica, openf1
from f1sim.errors import ConfigError, MissingDataError, SourceError
from f1sim.models.params import format_utc, parse_utc

SOURCES = ("openf1", "jolpica", "fia")
INTERVALS = {"openf1": openf1.MIN_INTERVAL_S, "jolpica": jolpica.MIN_INTERVAL_S, "fia": fia.MIN_INTERVAL_S}
RACE_MAX_DURATION = timedelta(hours=3)   # RACE-04: at most 3 h including suspensions


@dataclass
class SourceReport:
    source: str
    calendar: list[str] = field(default_factory=list)   # "<url> @ <retrieved_at>" of the calendar used
    planned_requests: int = 0
    entries: int = 0               # cache entries in the frozen set (each Jolpica page counts once)
    already_cached: int = 0
    downloaded: int = 0
    no_data: int = 0               # OpenF1 "no results" answers, cached as such
    not_cached: list[str] = field(default_factory=list)   # offline or dry run: planned but not in the cache
    failures: list[str] = field(default_factory=list)     # online: could not be fetched this time
    requests_made: int = 0
    throttled: int = 0
    seconds: float = 0.0
    listing: list[dict] = field(default_factory=list)


@dataclass
class FreezeReport:
    season: int
    mode: str                      # online, offline or dry-run
    started: str
    finished: str
    min_age_hours: float
    sources: dict[str, SourceReport]
    content_hash: str
    index_path: str | None = None

    @property
    def complete(self) -> bool:
        return all(not r.failures and not r.not_cached for r in self.sources.values())


class _Worker:
    def __init__(self, source: str, cache: RawCache, fetcher: PoliteFetcher | None, mode: str,
                 report: SourceReport, progress: Callable[[str], None]) -> None:
        self.source, self.cache, self.fetcher, self.mode = source, cache, fetcher, mode
        self.report, self.progress = report, progress
        self.no_data = openf1.is_no_data if source == "openf1" else (lambda status, body: False)

    def calendar(self, url: str) -> object:
        if self.fetcher is not None:
            response = self.fetcher.get(url)
            if response.status != 200:
                raise SourceError(f"{self.source}: calendar request {url} returned HTTP {response.status}")
            entry = self.cache.put(self.source, url, response, datetime.now(timezone.utc), versioned=True)
        else:
            entry = self.cache.latest(self.source, url)
            if entry is None:
                raise MissingDataError(f"{self.source}: no cached calendar for {url}; run `f1sim data freeze` online first")
        self.report.calendar.append(f"{entry.url} @ {entry.retrieved_at}")
        self.report.listing.append(self._row(entry, "calendar", "calendar"))
        return json.loads(self.cache.read_entry(entry).decode("utf-8"))

    def page(self, url: str, *, fresh_after: datetime | None = None) -> str | None:
        """An HTML page, kept as a dated version. A cached version retrieved after `fresh_after` is reused;
        otherwise (online) a new version is fetched. Returns None if it is unavailable."""
        entry = self.cache.latest(self.source, url)
        reuse = entry is not None and (fresh_after is None or parse_utc(entry.retrieved_at) >= fresh_after)
        if self.fetcher is not None and not reuse:
            try:
                response = self.fetcher.get(url)
            except SourceError as exc:
                self.report.failures.append(str(exc))
                return None
            if response.status != 200:
                self.report.failures.append(f"{url}: HTTP {response.status}")
                return None
            entry = self.cache.put(self.source, url, response, datetime.now(timezone.utc), versioned=True)
            self.report.downloaded += 1
        elif entry is None:
            self.report.not_cached.append(url)
            return None
        else:
            self.report.already_cached += 1
        self.report.listing.append(self._row(entry, url, "page"))
        return self.cache.read_entry(entry).decode("utf-8", errors="replace")

    def _row(self, entry: CacheEntry, label: str, kind: str) -> dict:
        return {"url": entry.url, "label": label, "kind": kind, "http_status": entry.http_status,
                "sha256": entry.sha256, "bytes": entry.bytes, "retrieved_at": entry.retrieved_at,
                "file": entry.path.relative_to(self.cache.root).as_posix()}

    def ensure(self, url: str, label: str, kind: str, fresh_after: datetime | None = None) -> CacheEntry | None:
        r = self.report
        if fresh_after is None:
            entry = self.cache.meta(self.source, url) if self.cache.has(self.source, url) else None
        else:
            entry = self.cache.newest(self.source, url)
        stale = entry is not None and fresh_after is not None and parse_utc(entry.retrieved_at) < fresh_after
        if entry is not None and (not stale or self.mode == "offline"):
            r.already_cached += 1
        elif self.fetcher is None:
            r.not_cached.append(url)
            return None
        else:
            try:
                response = self.fetcher.get(url)
            except SourceError as exc:
                r.failures.append(str(exc))
                return None
            if response.status != 200 and not self.no_data(response.status, response.body):
                r.failures.append(f"{url}: HTTP {response.status}")
                return None
            entry = self.cache.put(self.source, url, response, utc_now(), versioned=stale)
            r.downloaded += 1
        if entry.http_status != 200:
            r.no_data += 1
        r.entries += 1
        r.listing.append(self._row(entry, label, kind))
        return entry

    def run(self, requests: list[PlannedRequest]) -> None:
        r = self.report
        r.planned_requests = len(requests)
        for k, req in enumerate(requests, start=1):
            if not req.paged:
                self.ensure(req.url, req.label, req.kind)
            else:
                first = self.ensure(jolpica.page_url(req.url, 0), req.label, req.kind, req.fresh_after)
                if first is not None:
                    n = jolpica.total(json.loads(self.cache.read_entry(first).decode("utf-8")))
                    for offset in range(jolpica.PAGE, n, jolpica.PAGE):
                        self.ensure(jolpica.page_url(req.url, offset), req.label, req.kind, req.fresh_after)
            if k % 25 == 0 or k == len(requests):
                self.progress(f"[{self.source}] {k}/{len(requests)} planned requests: {r.downloaded} downloaded, "
                              f"{r.already_cached} already cached, {len(r.failures)} failed, {len(r.not_cached)} not cached")


def _latest_json(cache: RawCache, source: str, url: str) -> object:
    entry = cache.latest(source, url)
    if entry is None:
        raise MissingDataError(f"FIA documents need the {source} calendar first; run `f1sim data freeze` for openf1 and jolpica")
    return json.loads(cache.read_entry(entry).decode("utf-8"))


def _fia_run(worker: _Worker, season: int, now: datetime, min_age: timedelta, events: set[str] | None) -> None:
    """FIA documents: the documents index, each completed event's page, then the PDFs it needs."""
    from f1sim.data.crosswalk import match_events

    cache, r = worker.cache, worker.report
    index = worker.page(fia.index_url(), fresh_after=now - timedelta(days=1))
    if index is None:
        return
    names = fia.event_names(index)
    meetings = _latest_json(cache, "openf1", openf1.calendar_urls(season)[0])
    sessions = _latest_json(cache, "openf1", openf1.calendar_urls(season)[1])
    calendar = _latest_json(cache, "jolpica", jolpica.calendar_url(season))
    matches = [m for m in match_events(meetings, sessions, jolpica.races(calendar))
               if m.race_start + RACE_MAX_DURATION + min_age <= now and (events is None or m.event_id in events)]
    worker.progress(f"[fia] plan: documents of {len(matches)} completed events")
    for k, m in enumerate(matches, start=1):
        complete_at = m.race_start + RACE_MAX_DURATION + min_age
        docs = []
        for name in fia.candidate_names(names, m.meeting["meeting_name"], m.race["raceName"]):
            page = worker.page(fia.event_page_url(season, name), fresh_after=complete_at)
            docs = fia.parse_event_page(page, season) if page else []
            if docs:
                break
        if not docs:
            r.failures.append(f"{m.event_id}: no {season} FIA documents found under any matching event name")
            continue
        for d in docs:
            if d.kind:
                r.planned_requests += 1
                worker.ensure(d.url, f"{m.event_id} {d.title}", d.kind)
        if k % 5 == 0 or k == len(matches):
            worker.progress(f"[fia] {k}/{len(matches)} events: {r.downloaded} downloaded, {r.already_cached} cached, "
                            f"{len(r.failures)} failed")
    if events is not None:
        return   # a single-event fetch does not need the regulation issues
    # The regulation issues of Sections A, B and C in force from the first race on (Stage 2d).
    archive = worker.page(fia.REGULATIONS_URL, fresh_after=now - timedelta(days=7))
    if archive is None:
        return
    first_race = min(jolpica.race_start(race) for race in jolpica.races(calendar))
    issues = fia.issues_for_season(fia.regulation_issues(archive, season), first_race)
    if not issues:
        r.failures.append(f"no {season} regulation issues found on {fia.REGULATIONS_URL}")
    for issue in issues:
        r.planned_requests += 1
        worker.ensure(issue.url, f"{season} Section {issue.section} Issue {issue.issue:02d}", "regulation")
    worker.progress(f"[fia] regulations: {len(issues)} issues of Sections A, B and C")


def _plan(source: str, worker: _Worker, season: int, now: datetime, min_age: timedelta) -> list[PlannedRequest]:
    if source == "openf1":
        meetings, sessions = (worker.calendar(u) for u in openf1.calendar_urls(season))
        return openf1.plan(meetings, sessions, now, min_age)
    calendar = worker.calendar(jolpica.calendar_url(season))
    if jolpica.total(calendar) > jolpica.PAGE:
        raise SourceError("jolpica: the calendar needs more than one page; the freeze does not handle that yet")
    return jolpica.plan(calendar, now, min_age)


def content_hash(reports: dict[str, SourceReport]) -> str:
    lines = sorted(f"{row['url']} {row['retrieved_at'] if row['kind'] in ('calendar', 'page') else ''} {row['sha256']}"
                   for rep in reports.values() for row in rep.listing)
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def run_freeze(data_dir: Path, season: int, *, sources: tuple[str, ...] = SOURCES, offline: bool = False,
               dry_run: bool = False, min_age_hours: float = 24.0, now: datetime | None = None,
               transport_factory: Callable[[], Transport] = requests_transport,
               intervals: dict[str, float] | None = None, sleep: Callable[[float], None] = time.sleep,
               progress: Callable[[str], None] = print,
               select: Callable[[PlannedRequest], bool] | None = None,
               events: set[str] | None = None) -> FreezeReport:
    """`select` keeps only the planned OpenF1 and Jolpica requests it accepts, and `events` limits the FIA
    documents to those events (both used by `f1sim data fetch <event_id>`)."""
    unknown = [s for s in sources if s not in SOURCES]
    if unknown:
        raise ConfigError(f"unknown source(s): {', '.join(unknown)} (known: {', '.join(SOURCES)})")
    if offline and dry_run:
        raise ConfigError("--offline and --dry-run cannot be combined")
    mode = "offline" if offline else "dry-run" if dry_run else "online"
    cache = RawCache(Path(data_dir) / "raw")
    now = now or utc_now()
    min_age = timedelta(hours=min_age_hours)
    intervals = {**INTERVALS, **(intervals or {})}
    started = utc_now()
    lock = threading.Lock()

    def say(text: str) -> None:
        with lock:
            progress(text)

    reports = {s: SourceReport(s) for s in sources}

    def one(source: str) -> None:
        t0 = time.perf_counter()
        fetcher = None if offline else PoliteFetcher(source, transport_factory(), min_interval_s=intervals[source], sleep=sleep)
        worker = _Worker(source, cache, fetcher, mode, reports[source], say)
        if source == "fia":
            if dry_run:
                worker.fetcher = None
            _fia_run(worker, season, now, min_age, events)
            if fetcher is not None:
                reports[source].requests_made, reports[source].throttled = fetcher.requests_made, fetcher.throttled
            reports[source].seconds = round(time.perf_counter() - t0, 1)
            return
        requests = _plan(source, worker, season, now, min_age)
        if select is not None:
            requests = [r for r in requests if select(r)]
        say(f"[{source}] plan: {len(requests)} requests for completed sessions (ended at least {min_age_hours:g} h before {format_utc(now)})")
        if dry_run:
            worker.fetcher = None  # list what is missing without downloading it
        worker.run(requests)
        if fetcher is not None:
            reports[source].requests_made, reports[source].throttled = fetcher.requests_made, fetcher.throttled
        reports[source].seconds = round(time.perf_counter() - t0, 1)

    # FIA plans from the OpenF1 and Jolpica calendars, so it runs after them.
    parallel = [s for s in sources if s != "fia"]
    if len(parallel) > 1 and not offline:
        with ThreadPoolExecutor(max_workers=len(parallel)) as pool:
            for future in [pool.submit(one, s) for s in parallel]:
                future.result()
    else:
        for s in parallel:
            one(s)
    if "fia" in sources:
        one("fia")

    report = FreezeReport(season=season, mode=mode, started=format_utc(started), finished=format_utc(utc_now()),
                          min_age_hours=min_age_hours, sources=reports, content_hash=content_hash(reports))
    index_dir = cache.root / "freeze"
    index_dir.mkdir(parents=True, exist_ok=True)
    index = index_dir / f"{season}-{started:%Y%m%dT%H%M%SZ}-{mode}.json"
    index.write_text(json.dumps({**asdict(report), "sources": {k: asdict(v) for k, v in reports.items()}},
                                indent=1, ensure_ascii=False), encoding="utf-8")
    report.index_path = str(index)
    return report
