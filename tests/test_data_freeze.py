"""Raw cache, polite fetching and the season freeze (Stage 1b, P-006).

No test touches the network: a fake transport serves synthetic responses. The calendars below are
invented test inputs, not real 2026 data.
"""
from __future__ import annotations

import gzip
import json
from datetime import datetime, timedelta, timezone

import pytest

from f1sim.cli.main import main
from f1sim.data.freeze import run_freeze
from f1sim.data.http import PoliteFetcher, TransientError
from f1sim.data.normalise import Built, Reader
from f1sim.data.raw_cache import RawCache, Response, canonical_url
from f1sim.data.sources import jolpica, openf1
from f1sim.errors import ConfigError, SourceError, ValidationError

NOW = datetime(2026, 11, 11, 12, 0, tzinfo=timezone.utc)
LONG_AGO = "2026-10-01T15:00:00+00:00"


def _iso(dt: datetime) -> str:
    return dt.isoformat()


MEETINGS = [
    {"meeting_key": 1, "meeting_name": "Pre-Season Testing", "date_start": "2026-02-20T08:00:00+00:00", "is_cancelled": False},
    {"meeting_key": 2, "meeting_name": "Alpha Grand Prix", "date_start": "2026-09-01T08:00:00+00:00", "is_cancelled": False},
    {"meeting_key": 3, "meeting_name": "Beta Grand Prix", "date_start": "2026-09-10T08:00:00+00:00", "is_cancelled": True},
    {"meeting_key": 4, "meeting_name": "Gamma Grand Prix", "date_start": "2026-11-09T08:00:00+00:00", "is_cancelled": False},
]


def _s(key, meeting, kind, name, end):
    return {"session_key": key, "meeting_key": meeting, "session_type": kind, "session_name": name,
            "date_start": end, "date_end": end, "is_cancelled": False}


SESSIONS = [
    _s(101, 1, "Practice", "Day 1", "2026-02-20T17:00:00+00:00"),
    _s(201, 2, "Practice", "Practice 1", LONG_AGO),
    _s(202, 2, "Qualifying", "Qualifying", LONG_AGO),
    _s(203, 2, "Race", "Race", LONG_AGO),
    _s(301, 3, "Race", "Race", LONG_AGO),                                   # cancelled meeting
    _s(401, 4, "Race", "Sprint", _iso(NOW - timedelta(hours=30))),
    _s(402, 4, "Qualifying", "Qualifying", _iso(NOW - timedelta(hours=2))),  # too recent
    _s(403, 4, "Race", "Race", _iso(NOW + timedelta(days=1))),               # not run yet
]

JOLPICA_CALENDAR = {"MRData": {"total": "3", "RaceTable": {"Races": [
    {"season": "2026", "round": "1", "raceName": "Alpha Grand Prix", "date": "2026-10-01", "time": "13:00:00Z"},
    {"season": "2026", "round": "2", "raceName": "Gamma Grand Prix", "date": "2026-11-09", "time": "06:00:00Z",
     "Sprint": {"date": "2026-11-08"}},
    {"season": "2026", "round": "3", "raceName": "Delta Grand Prix", "date": "2026-11-20", "time": "14:00:00Z"},
]}}}


class FakeServer:
    """Serves synthetic JSON for the two sources and counts calls."""

    def __init__(self, fail: set[str] = frozenset()) -> None:
        self.calls: list[str] = []
        self.fail = set(fail)

    def transport(self, url: str, headers: dict, timeout: float) -> Response:
        assert "User-Agent" in headers and "f1sim" in headers["User-Agent"]
        self.calls.append(url)
        if url in self.fail:
            return Response(503, {}, b"down")
        if url == f"{openf1.BASE}/meetings?year=2026":
            return Response(200, {}, json.dumps(MEETINGS).encode())
        if url == f"{openf1.BASE}/sessions?year=2026":
            return Response(200, {}, json.dumps(SESSIONS).encode())
        if url.startswith(openf1.BASE):
            if "overtakes" in url and "session_key=401" in url:
                return Response(404, {}, b'{"detail":"No results found."}')
            return Response(200, {}, json.dumps([{"url": url}]).encode())
        if url == jolpica.calendar_url(2026):
            return Response(200, {}, json.dumps(JOLPICA_CALENDAR).encode())
        if url.startswith(jolpica.BASE):
            total = 250 if "/laps.json" in url else 22
            return Response(200, {}, json.dumps({"MRData": {"total": str(total), "url": url}}).encode())
        return Response(404, {}, b"unknown")


def freeze(tmp_path, server=None, **kw):
    kw.setdefault("now", NOW)
    kw.setdefault("sources", ("openf1", "jolpica"))
    factory = (lambda: server.transport) if server is not None else _forbidden
    return run_freeze(tmp_path, 2026, transport_factory=factory, intervals={"openf1": 0.0, "jolpica": 0.0},
                      sleep=lambda s: None, progress=lambda line: None, **kw)


def _forbidden():
    raise AssertionError("offline work must never create a network transport")


# --- raw cache ---------------------------------------------------------------------------------

def test_cache_keeps_the_exact_bytes_and_detects_tampering(tmp_path):
    cache = RawCache(tmp_path)
    url = f"{openf1.BASE}/laps?session_key=11412"
    body = b'[{"lap_number": 1, "lap_duration": null}]'
    entry = cache.put("openf1", url, Response(200, {"Content-Type": "application/json"}, body), NOW)
    assert cache.read("openf1", url)[0] == body
    assert entry.path.name == "session_key=11412.json.gz" and gzip.decompress(entry.path.read_bytes()) == body
    with pytest.raises(ConfigError, match="never overwritten"):
        cache.put("openf1", url, Response(200, {}, b"[]"), NOW)
    entry.path.write_bytes(gzip.compress(b'[{"lap_number": 2}]'))
    with pytest.raises(ValidationError, match="hash"):
        cache.read("openf1", url)
    checked, problems = cache.verify()
    assert checked == 1 and len(problems) == 1


def test_cache_paths_are_windows_safe_and_distinct(tmp_path):
    cache = RawCache(tmp_path)
    urls = [f"{openf1.BASE}/car_data?session_key=1&date>=2026-11-08T17:10:00",
            f"{openf1.BASE}/car_data?session_key=1&date<2026-11-08T17:10:00",
            f"{openf1.BASE}/car_data?date>=2026-11-08T17:10:00&session_key=1"]
    paths = [cache.path_for("openf1", u) for u in urls]
    for p in paths:
        assert not set(p.relative_to(tmp_path).as_posix()) & set('<>:"\\|?*')
    assert paths[0] != paths[1] and paths[0] == paths[2]  # query order does not matter
    assert canonical_url(urls[2]) == canonical_url(urls[0])


def test_versioned_entries_keep_every_retrieval(tmp_path):
    cache = RawCache(tmp_path)
    url = f"{openf1.BASE}/sessions?year=2026"
    cache.put("openf1", url, Response(200, {}, b"[1]"), NOW, versioned=True)
    cache.put("openf1", url, Response(200, {}, b"[1, 2]"), NOW + timedelta(seconds=1), versioned=True)
    latest = cache.latest("openf1", url)
    assert cache.read_entry(latest) == b"[1, 2]"
    assert len(list(cache.entries("openf1"))) == 2


# --- polite fetching ---------------------------------------------------------------------------

class Clock:
    def __init__(self):
        self.t = 0.0
        self.sleeps: list[float] = []

    def now(self):
        return self.t

    def sleep(self, s):
        self.sleeps.append(round(s, 6))
        self.t += s


def test_fetcher_spaces_requests_and_honours_retry_after():
    clock = Clock()
    answers = iter([Response(429, {"Retry-After": "3"}, b""), Response(200, {}, b"ok"), Response(200, {}, b"ok2")])
    f = PoliteFetcher("x", lambda u, h, t: next(answers), min_interval_s=2.0, clock=clock.now, sleep=clock.sleep)
    assert f.get("u1").body == b"ok"
    assert f.get("u2").body == b"ok2"
    assert clock.sleeps == [3.0, 2.0]   # 3 s as the server asked (> 2 s spacing), then the normal spacing
    assert f.throttled == 1 and f.requests_made == 3


def test_fetcher_retries_server_and_network_errors_then_gives_up():
    clock = Clock()
    seq = iter([Response(503, {}, b""), TransientError("reset"), Response(200, {}, b"fine")])

    def flaky(url, headers, timeout):
        item = next(seq)
        if isinstance(item, Exception):
            raise item
        return item

    f = PoliteFetcher("x", flaky, min_interval_s=0.0, backoff_s=1.0, clock=clock.now, sleep=clock.sleep)
    assert f.get("u").body == b"fine" and clock.sleeps == [1.0, 2.0]
    always_down = PoliteFetcher("x", lambda u, h, t: Response(500, {}, b""), min_interval_s=0.0, max_attempts=3,
                                backoff_s=0.0, clock=clock.now, sleep=clock.sleep)
    with pytest.raises(SourceError, match="after 3 attempts"):
        always_down.get("u")


# --- plans -------------------------------------------------------------------------------------

def test_openf1_plan_covers_completed_sessions_only():
    reqs = openf1.plan(MEETINGS, SESSIONS, NOW, timedelta(hours=24))
    by_session = {}
    for r in reqs:
        by_session.setdefault(r.url.split("=")[-1], []).append(r.kind)
    assert set(by_session) == {"101", "201", "202", "203", "401", "2"}   # "2": the starting grid of meeting 2
    assert len(by_session["201"]) == 8 and len(by_session["203"]) == 10 and len(by_session["401"]) == 10
    assert "intervals" not in by_session["202"] and "car_data" not in {r.kind for r in reqs}
    assert by_session["2"] == ["starting_grid"]   # Gamma's qualifying is too recent; testing has no grid
    assert len(reqs) == 8 + 8 + 8 + 10 + 10 + 1


def test_openf1_plan_refuses_a_malformed_calendar():
    with pytest.raises(ValidationError, match="lacks"):
        openf1.plan(MEETINGS, [{"session_key": 1}], NOW, timedelta(hours=24))


def test_jolpica_plan_includes_sprints_and_skips_future_rounds():
    reqs = jolpica.plan(JOLPICA_CALENDAR, NOW, timedelta(hours=24))
    kinds = [(r.label.split()[1] if r.label.startswith("round") else "season", r.kind) for r in reqs]
    assert kinds.count(("season", "drivers")) == 1 and len([k for k in kinds if k[0] == "season"]) == 3
    assert [k for r, k in kinds if r == "1"] == ["results", "qualifying", "pitstops", "laps"]
    assert [k for r, k in kinds if r == "2"] == ["results", "qualifying", "pitstops", "laps", "sprint"]
    assert not any(r == "3" for r, _ in kinds)
    assert all(r.paged for r in reqs)


# --- the freeze --------------------------------------------------------------------------------

def test_freeze_downloads_resumes_and_reruns_offline(tmp_path):
    server = FakeServer()
    first = freeze(tmp_path, server)
    o, j = first.sources["openf1"], first.sources["jolpica"]
    assert first.complete and first.mode == "online"
    assert o.planned_requests == 45 and o.downloaded == 45 and o.no_data == 1   # Sprint overtakes: "no results"
    assert j.planned_requests == 12 and j.entries == 12 + 2 * 2                # two laps tables of 3 pages each
    calls_first = len(server.calls)

    second = freeze(tmp_path, server)
    assert second.sources["openf1"].downloaded == 0 and second.sources["jolpica"].downloaded == 0
    assert len(server.calls) - calls_first == 3   # only the three calendars are refreshed

    offline = freeze(tmp_path, None, offline=True)
    assert offline.complete and offline.content_hash == second.content_hash
    assert offline.sources["openf1"].requests_made == 0
    assert (tmp_path / "raw" / "freeze").is_dir() and offline.index_path.endswith("-offline.json")


def test_season_lists_are_refreshed_once_a_race_has_finished_since(tmp_path, monkeypatch):
    """D-066: the driver list stored in November lacked a stand-in who first drove in the last practice of the year."""
    clock = [NOW]
    monkeypatch.setattr("f1sim.data.freeze.utc_now", lambda: clock[0])
    server = FakeServer()
    freeze(tmp_path, server)
    lists = [jolpica.page_url(f"{jolpica.BASE}/2026/{w}.json", 0) for w in ("drivers", "constructors", "circuits")]
    clock[0], n = NOW + timedelta(days=5), len(server.calls)
    freeze(tmp_path, server, now=clock[0])                                     # no race since: only Gamma's later sessions are new
    assert not set(server.calls[n:]) & set(lists)
    clock[0], n = NOW + timedelta(days=12), len(server.calls)                  # Delta has been run
    dry = freeze(tmp_path, server, now=clock[0], dry_run=True)
    assert set(lists) <= set(dry.sources["jolpica"].not_cached) and not set(server.calls[n:]) & set(lists)
    clock[0] += timedelta(minutes=1)
    report = freeze(tmp_path, server, now=clock[0])
    assert report.complete and [server.calls[n:].count(u) for u in lists] == [1, 1, 1]
    cache = RawCache(tmp_path / "raw")
    old, new = cache.meta("jolpica", lists[0]), cache.newest("jolpica", lists[0])
    assert old.path != new.path and old.path.exists() and new.retrieved_at > old.retrieved_at        # the first copy is kept
    built = Built()
    assert Reader(cache, built).jolpica("2026/drivers.json")[1] == new.retrieved_at and any("@" in k for k in built.raw_used)
    clock[0] += timedelta(minutes=1)
    n = len(server.calls)
    freeze(tmp_path, server, now=clock[0])
    assert not set(server.calls[n:]) & set(lists)
    assert freeze(tmp_path, None, now=clock[0], offline=True).complete


def test_offline_rerun_reports_what_is_missing(tmp_path):
    freeze(tmp_path, FakeServer())
    victim = RawCache(tmp_path / "raw").path_for("openf1", f"{openf1.BASE}/laps?session_key=203")
    victim.unlink()
    report = freeze(tmp_path, None, offline=True)
    assert report.sources["openf1"].not_cached == [f"{openf1.BASE}/laps?session_key=203"]
    assert not report.complete


def test_failures_are_reported_and_a_rerun_resumes(tmp_path):
    bad = f"{openf1.BASE}/position?session_key=203"
    server = FakeServer(fail={bad})
    report = freeze(tmp_path, server, sources=("openf1",))
    assert len(report.sources["openf1"].failures) == 1 and bad in report.sources["openf1"].failures[0]
    server.fail.clear()
    again = freeze(tmp_path, server, sources=("openf1",))
    assert again.complete and again.sources["openf1"].downloaded == 1


def test_cli_offline_freeze_without_any_cache_says_what_to_do(tmp_path, capsys):
    assert main(["data", "freeze", "--offline", "--data-dir", str(tmp_path)]) == 4
    assert "run `f1sim data freeze` online first" in capsys.readouterr().err
    assert main(["data", "verify", "--data-dir", str(tmp_path)]) == 0
    assert main(["grid"]) == 1     # a command that is still planned
