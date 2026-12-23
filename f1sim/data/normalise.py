"""Raw cache -> processed tables for one season (Stage 2a). Reads only the raw cache; never the network.

Units are converted once, here (CONTRACTS.md 1.1): km/h -> m/s, % -> fraction, mbar -> Pa, lap-time
text -> seconds. Missing values stay missing. Source conventions are handled explicitly and recorded:

- Jolpica writes grid position 0 for a pit-lane start: stored as `pit_lane_start = True`, position NA.
- OpenF1 writes 0.0 for some missing weather readings: temperatures, humidity and pressure of exactly
  0 are stored as NA, and each case is listed in `issues`.
- OpenF1 gaps of "+N LAP(S)" are stored as laps behind, with the gap in seconds NA.

`available_from` (CONTRACTS.md 3.1): per-session timing tables use the session's actual end (the latest
timestamp seen in its laps, pit stops, race control, positions and intervals, and never earlier than
the scheduled end) plus a publishing lag; race control and weather use each row's own time; entries
use the session's scheduled start; the schedule (events, sessions) is taken as public 7 days before an
event's first session (assumption A-08).
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

import pandas as pd

from f1sim.config.regulations_loader import load_regulations, scheduled_laps
from f1sim.data import crosswalk as cw
from f1sim.data.grid import computed_grid
from f1sim.data.raw_cache import RawCache
from f1sim.data.sources import fia
from f1sim.data.sources import jolpica as jol
from f1sim.data.sources import openf1
from f1sim.errors import CrosswalkError, MissingDataError, ValidationError
from f1sim.models.params import parse_utc

KMH = 1 / 3.6
SCHEDULE_NOTICE = timedelta(days=7)        # A-08
LAP_TIME_TOLERANCE_S = 0.002
SECTOR_SUM_TOLERANCE_S = 0.05


@dataclass
class Built:
    tables: dict[str, list[pd.DataFrame]] = field(default_factory=lambda: defaultdict(list))
    issues: list[dict] = field(default_factory=list)
    discrepancies: list[dict] = field(default_factory=list)
    crosswalk: list[dict] = field(default_factory=list)
    raw_used: dict[str, str] = field(default_factory=dict)   # "<source> <url>" -> sha256

    def add(self, name: str, rows: list[dict] | pd.DataFrame) -> None:
        frame = rows if isinstance(rows, pd.DataFrame) else pd.DataFrame(rows)
        if len(frame):
            self.tables[name].append(frame)

    def issue(self, table: str, key: str, column: str, value: Any, problem: str, action: str) -> None:
        self.issues.append({"table": table, "key": key, "column": column, "value": None if value is None else str(value),
                            "problem": problem, "action": action})


class Reader:
    """Reads raw entries and remembers which ones were used (for the snapshot manifest)."""

    def __init__(self, cache: RawCache, built: Built) -> None:
        self.cache, self.built = cache, built

    def _get(self, source: str, url: str, *, newest: bool = False) -> tuple[Any, str] | None:
        """`newest`: prefer a later dated version (the season lists, D-066)."""
        entry = self.cache.latest(source, url) if newest else None
        if entry is not None:
            self.built.raw_used[f"{source} {entry.url}@{entry.retrieved_at}"] = entry.sha256
        elif self.cache.has(source, url):
            entry = self.cache.meta(source, url)
            self.built.raw_used[f"{source} {entry.url}"] = entry.sha256
        else:
            return None
        body = self.cache.read_entry(entry)
        if entry.http_status != 200:
            return [], entry.retrieved_at          # cached "no results" answer
        return json.loads(body.decode("utf-8")), entry.retrieved_at

    def latest(self, source: str, url: str) -> tuple[Any, str]:
        entry = self.cache.latest(source, url)
        if entry is None:
            raise MissingDataError(f"no cached calendar {url}; run `f1sim data freeze` first")
        self.built.raw_used[f"{source} {entry.url}@{entry.retrieved_at}"] = entry.sha256
        return json.loads(self.cache.read_entry(entry).decode("utf-8")), entry.retrieved_at

    def page(self, source: str, url: str) -> str | None:
        """The newest cached version of an HTML page, or None."""
        entry = self.cache.latest(source, url)
        if entry is None:
            return None
        self.built.raw_used[f"{source} {entry.url}@{entry.retrieved_at}"] = entry.sha256
        return self.cache.read_entry(entry).decode("utf-8", errors="replace")

    def raw_bytes(self, source: str, url: str) -> tuple[bytes, str] | None:
        if not self.cache.has(source, url):
            return None
        body, entry = self.cache.read(source, url)
        self.built.raw_used[f"{source} {entry.url}"] = entry.sha256
        return body, entry.retrieved_at

    def pdf_text(self, source: str, url: str) -> tuple[str, str] | None:
        """Text of a cached PDF (through the shared text cache, `fia.cached_pdf_text`) and its retrieval time."""
        if not self.cache.has(source, url):
            return None
        entry = self.cache.meta(source, url)
        self.built.raw_used[f"{source} {entry.url}"] = entry.sha256
        return fia.cached_pdf_text(self.cache, source, url), entry.retrieved_at

    def openf1(self, endpoint: str, **params: Any) -> tuple[list, str] | None:
        query = "&".join(f"{k}={v}" for k, v in params.items())
        return self._get("openf1", f"{openf1.BASE}/{endpoint}?{query}")

    def jolpica(self, path: str) -> tuple[list[dict], str] | None:
        """All pages of a Jolpica path (for example '2026/20/laps.json'), or None if not cached."""
        first = self._get("jolpica", jol.page_url(f"{jol.BASE}/{path}", 0), newest=True)
        if first is None:
            return None
        pages, retrieved = [first[0]["MRData"]], first[1]
        for offset in range(jol.PAGE, jol.total(first[0]), jol.PAGE):
            nxt = self._get("jolpica", jol.page_url(f"{jol.BASE}/{path}", offset), newest=True)
            if nxt is None:
                raise MissingDataError(f"Jolpica {path}: page at offset {offset} is not cached")
            pages.append(nxt[0]["MRData"])
        return pages, retrieved


# ------------------------------------------------------------------------------------------------
# Parsing helpers

def lap_time_s(text: Any) -> float | None:
    """'1:31.953' -> 91.953, '24.394' -> 24.394, '' or None -> None."""
    if text is None or str(text).strip() == "":
        return None
    parts = str(text).strip().split(":")
    try:
        seconds = float(parts[-1])
        for i, p in enumerate(reversed(parts[:-1]), start=1):
            seconds += int(p) * 60 ** i
    except ValueError:
        raise ValidationError(f"cannot read the time {text!r}") from None
    return seconds


_LAPS = re.compile(r"^\+?(\d+)\s*LAPS?$", re.IGNORECASE)


def gap(value: Any) -> tuple[float | None, int | None]:
    """OpenF1 gap: a number of seconds, '+N LAP(S)', or missing."""
    if value is None:
        return None, None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value), 0
    m = _LAPS.match(str(value).strip())
    if m:
        return None, int(m.group(1))
    try:
        return float(str(value).strip().lstrip("+")), 0
    except ValueError:
        raise ValidationError(f"cannot read the gap {value!r}") from None


def rc_kind(message: str, category: str | None, flag: str | None) -> str:
    m = (message or "").upper()
    if m.startswith("VSC DEPLOYED") or "VIRTUAL SAFETY CAR DEPLOYED" in m:
        return "VSC_DEPLOYED"
    if m.startswith("VSC ENDING") or "VIRTUAL SAFETY CAR ENDING" in m:
        return "VSC_ENDING"
    if "SAFETY CAR DEPLOYED" in m:
        return "SC_DEPLOYED"
    if "SAFETY CAR IN THIS LAP" in m:
        return "SC_IN"
    if flag == "RED" or m.startswith("RED FLAG"):
        return "RED_FLAG"
    if flag == "CHEQUERED":
        return "CHEQUERED"
    if m.startswith("LOW GRIP CONDITIONS"):
        return "LOW_GRIP_ON"
    if m.startswith("NORMAL GRIP CONDITIONS"):
        return "LOW_GRIP_OFF"
    if m.startswith("OVERTAKE ENABLED"):
        return "OVERTAKE_ENABLED"
    if m.startswith("OVERTAKE DISABLED"):
        return "OVERTAKE_DISABLED"
    if "PENALTY" in m and "STEWARDS" in m and "NO FURTHER" not in m:
        return "PENALTY"
    if m.startswith("RISK OF RAIN"):
        return "RAIN_RISK"
    return "OTHER"


def finish_status(position_text: str, status: str) -> tuple[bool, str]:
    """Jolpica positionText and status -> (classified, FINISHED / LAPPED / RETIRED / DNS / DSQ / NOT_CLASSIFIED)."""
    text, st = str(position_text).strip().upper(), str(status).strip()
    if text.isdigit():
        if st == "Finished":
            return True, "FINISHED"
        if st == "Lapped" or st.startswith("+"):
            return True, "LAPPED"
        return True, "RETIRED"      # retired but covered enough distance to be classified
    return False, {"R": "RETIRED", "D": "DSQ", "E": "DSQ", "W": "DNS", "F": "DNS", "N": "NOT_CLASSIFIED"}.get(text, "NOT_CLASSIFIED")


def _none_if_zero(value: Any, built: Built, table: str, key: str, column: str) -> Any:
    if value is not None and float(value) == 0.0:
        built.issue(table, key, column, value, "exactly 0, which OpenF1 uses for a missing reading", "stored as missing")
        return None
    return value


# ------------------------------------------------------------------------------------------------
# The build

def build_tables(cache: RawCache, season: int, holdout_rounds: set[int], *, lag_hours: float = 0.0) -> Built:
    built = Built()
    rd = Reader(cache, built)
    meetings, _ = rd.latest("openf1", openf1.calendar_urls(season)[0])
    sessions, _ = rd.latest("openf1", openf1.calendar_urls(season)[1])
    calendar, cal_retrieved = rd.latest("jolpica", jol.calendar_url(season))
    events = cw.match_events(meetings, sessions, jol.races(calendar))
    drivers_pages = rd.jolpica(f"{season}/drivers.json")
    if drivers_pages is None:
        raise MissingDataError(f"Jolpica {season} driver list is not cached")
    dmap = cw.DriverMap([d for page in drivers_pages[0] for d in page["DriverTable"]["Drivers"]])
    lag = timedelta(hours=lag_hours)

    # Pass 1: each weekend's car numbers, and OpenF1 team names -> constructors.
    weekend: dict[str, dict[int, tuple[str, str]]] = {}
    for ev in events:
        nums: dict[int, tuple[str, str]] = {}
        for path, key in (("results.json", "Results"), ("sprint.json", "SprintResults"), ("qualifying.json", "QualifyingResults")):
            got = rd.jolpica(f"{season}/{ev.round}/{path}")
            for page in (got[0] if got else []):
                for race in page["RaceTable"]["Races"]:
                    for row in race.get(key, []):
                        nums[int(row["number"])] = (row["Driver"]["driverId"], row["Constructor"]["constructorId"])
        weekend[ev.event_id] = nums
    votes = []
    season_numbers: dict[int, set[str]] = defaultdict(set)   # car number -> drivers using it this season
    for ev in events:
        ids = {n: d for n, (d, _) in weekend[ev.event_id].items()}
        for s in ev.sessions:
            got = rd.openf1("drivers", session_key=s["session_key"])
            for d in (got[0] if got else []):
                if d["driver_number"] in weekend[ev.event_id]:
                    votes.append((d["team_name"], weekend[ev.event_id][d["driver_number"]][1]))
                driver_id, _ = dmap.resolve(d["driver_number"], d["last_name"], ids, f"{ev.event_id} {s['session_name']}")
                season_numbers[d["driver_number"]].add(driver_id)
    teams = cw.team_map(votes)
    unique_numbers = {n: next(iter(ds)) for n, ds in season_numbers.items() if len(ds) == 1}
    for name, constructor in sorted(teams.items()):
        built.crosswalk.append({"kind": "team", "canonical_id": constructor, "source": "openf1", "source_id": name,
                                "valid_for": str(season), "method": "car_numbers"})

    for ev in events:
        _event(rd, built, ev, season, holdout_rounds, weekend[ev.event_id], dmap, teams, lag, cal_retrieved, unique_numbers)
    _fia_documents(rd, built, events, season)
    cross_check(built)
    return built


def _fia_documents(rd: Reader, built: Built, events: list, season: int) -> None:
    """Circuit maps, final starting grids and their penalty notes, and the computed grid (Stage 2c)."""
    index = rd.page("fia", fia.index_url())
    if index is None:
        built.issue("grids", str(season), "", None, "no FIA documents in the raw cache",
                    "grids, penalties and circuit lengths left out; run `f1sim data freeze`")
        return
    names = fia.event_names(index)
    entries = pd.concat(built.tables["entries"]) if built.tables.get("entries") else pd.DataFrame(columns=["session_id", "car_number", "driver_id"])
    quali = pd.concat(built.tables["qualifying"]) if built.tables.get("qualifying") else pd.DataFrame(columns=["session_id", "driver_id", "position"])
    results = pd.concat(built.tables["results"]) if built.tables.get("results") else pd.DataFrame(columns=["session_id", "position", "laps_completed"])
    for ev in events:
        docs = []
        for name in fia.candidate_names(names, ev.meeting["meeting_name"], ev.race["raceName"]):
            page = rd.page("fia", fia.event_page_url(season, name))
            docs = fia.parse_event_page(page, season) if page else []
            if docs:
                break
        if not docs:
            continue
        regs = load_regulations(season, ev.race_start.date(), ev.event_id).params
        _nominations(rd, built, ev, docs)
        _circuit(rd, built, ev, docs, regs, results)
        for kind, code in (("final_grid", "R"), ("final_sprint_grid", "S")):
            _grid(rd, built, ev, docs, kind, code, entries, quali, regs)


def _latest(docs: list, kind: str):
    found = sorted((d for d in docs if d.kind == kind), key=lambda d: d.published)
    return found


def _nominations(rd: Reader, built: Built, ev, docs: list) -> None:
    """Compound nominations from the FIA 'Pirelli Preview'; they also give each stint its C-number.

    Later versions (V2, V3) revise pressures, not compounds. If every version names the same three, the
    nomination is public from the first one; if they differ, the latest is used and the change logged."""
    readings = []
    for d in _latest(docs, "pirelli_preview"):
        got = rd.pdf_text("fia", d.url)
        if got is None:
            continue
        try:
            readings.append((d, got[1], fia.parse_pirelli_preview(got[0])))
        except ValidationError as exc:
            built.issue("compound_nominations", ev.event_id, "document", d.title, str(exc), "this preview was not used")
    if not readings:
        return
    if len({r[2] for r in readings}) == 1:
        d, retrieved, (hard, medium, soft) = readings[0]
        title = d.title + (f" (same in {len(readings) - 1} later version(s))" if len(readings) > 1 else "")
    else:
        d, retrieved, (hard, medium, soft) = readings[-1]
        title = d.title
        built.discrepancies.append({"table": "compound_nominations", "key": ev.event_id, "field": "compounds",
                                    "source_a": readings[0][0].title, "value_a": "/".join(readings[0][2]),
                                    "source_b": d.title, "value_b": "/".join(readings[-1][2]),
                                    "chosen": "latest version", "note": "the preview versions name different compounds"})
    built.add("compound_nominations", _prov(pd.DataFrame([{"event_id": ev.event_id, "hard": hard, "medium": medium,
                                                          "soft": soft, "document": title}]),
                                            "fia:pirelli_preview", retrieved, d.published))
    roles = {"HARD": hard, "MEDIUM": medium, "SOFT": soft, "INTERMEDIATE": "INTERMEDIATE", "WET": "WET"}
    for frame in built.tables.get("stints", []):
        if len(frame) and frame["session_id"].iloc[0].startswith(f"{ev.event_id}:"):
            frame["compound"] = frame["compound_role"].map(roles)


def _circuit(rd: Reader, built: Built, ev, docs: list, regs: dict, results: pd.DataFrame) -> None:
    for d in reversed(_latest(docs, "circuit_map")):
        got = rd.pdf_text("fia", d.url)
        if got is None:
            continue
        try:
            data = fia.parse_circuit_map(got[0])
        except ValidationError as exc:
            built.issue("circuits", ev.event_id, "document", d.title, str(exc), "this circuit map was not used")
            continue
        s = data.sector_m or (None, None, None)
        if data.sector_m is None:
            built.issue("circuits", ev.event_id, "sector_m", d.title, "sector lengths missing or not adding up to the lap",
                        "sector lengths left missing")
        built.add("circuits", _prov(pd.DataFrame([{"event_id": ev.event_id, "lap_length_m": data.lap_length_m,
                                                   "sector1_m": s[0], "sector2_m": s[1], "sector3_m": s[2],
                                                   "document": d.title}]), "fia:circuit_map", got[1], d.published))
        distance = regs["reg.race_distance_min_monaco" if ev.race["Circuit"]["circuitId"] == "monaco" else "reg.race_distance_min"].value
        laps = scheduled_laps(data.lap_length_m, distance)
        for frame in built.tables["events"]:
            if (frame["event_id"] == ev.event_id).all():
                frame["lap_length_m"], frame["scheduled_laps"] = data.lap_length_m, laps
        winner = results[(results["session_id"] == f"{ev.event_id}:R") & (results["position"] == 1)]
        if len(winner) and int(winner["laps_completed"].iloc[0]) != laps:
            built.discrepancies.append({"table": "events", "key": ev.event_id, "field": "scheduled_laps",
                                        "source_a": "fia:circuit_map + RACE-01/02", "value_a": str(laps),
                                        "source_b": "jolpica:results (winner's laps)", "value_b": str(int(winner['laps_completed'].iloc[0])),
                                        "chosen": "fia:circuit_map + RACE-01/02",
                                        "note": "the race may have been shortened"})
        return


def _grid(rd: Reader, built: Built, ev, docs: list, kind: str, code: str, entries: pd.DataFrame,
          quali: pd.DataFrame, regs: dict) -> None:
    found = _latest(docs, kind)
    if not found:
        return
    d = found[-1]
    got = rd.pdf_text("fia", d.url)
    if got is None:
        return
    rows, pens, unread = fia.parse_starting_grid(got[0])
    sid = f"{ev.event_id}:{code}"
    for line in unread:
        built.issue("penalties", sid, "note", line, "a penalty note the parser does not understand", "left out; read the document")
    if not rows:
        built.issue("grids", sid, "", d.title, "no grid rows found in the document", "official grid left out")
        return
    sess = entries[entries["session_id"] == sid]
    num2drv = {int(n): drv for n, drv in zip(sess["car_number"], sess["driver_id"])}

    def driver(number: int) -> str:
        if number not in num2drv:
            raise CrosswalkError(f"{sid}: the FIA grid names car {number}, which is not in the session's entry list")
        return num2drv[number]

    pit_cars = {c for p in pens if p.pit_lane for c in p.car_numbers}
    grid_rows = [{"event_id": ev.event_id, "session_code": code, "grid_kind": "official", "driver_id": driver(r.car_number),
                  "car_number": r.car_number, "position": None if r.car_number in pit_cars else r.position,
                  "pit_lane_start": r.car_number in pit_cars, "document": d.title} for r in rows]
    listed = {r.car_number for r in rows}
    grid_rows += [{"event_id": ev.event_id, "session_code": code, "grid_kind": "official", "driver_id": driver(c),
                   "car_number": c, "position": None, "pit_lane_start": True, "document": d.title}
                  for c in sorted(pit_cars - listed)]
    built.add("grids", _prov(pd.DataFrame(grid_rows), f"fia:{kind}", got[1], d.published))
    pen_rows = [{"event_id": ev.event_id, "session_code": code, "note_index": i, "car_number": c, "driver_id": driver(c),
                 "grid_places": p.places, "back_of_grid": p.back_of_grid, "pit_lane": p.pit_lane, "note": p.text,
                 "document": d.title} for i, p in enumerate(pens) for c in p.car_numbers]
    if pen_rows:
        built.add("penalties", _prov(pd.DataFrame(pen_rows), f"fia:{kind}", got[1], d.published))
    if code != "R":
        return   # a computed sprint grid needs the Sprint Qualifying classification (later stage)
    q = quali[quali["session_id"] == f"{ev.event_id}:Q"].sort_values("position")
    if not len(q):
        built.issue("grids", sid, "", None, "no qualifying classification", "computed grid left out")
        return
    places: dict[str, int] = defaultdict(int)
    for r in pen_rows:
        if r["grid_places"] is not None:
            places[r["driver_id"]] += r["grid_places"]
    # The computed grid is built when the official grid is published (D-031), so it uses the official grid's
    # field of cars: a driver who qualified but does not start (withdrawn, car not repaired) is left out and logged.
    on_grid = {g["driver_id"] for g in grid_rows}
    order = [x for x in q["driver_id"].tolist() if x in on_grid]
    for qualifier in q["driver_id"]:
        if qualifier not in on_grid:
            built.discrepancies.append({"table": "grids", "key": f"{sid} {qualifier}", "field": "presence",
                                        "source_a": "fia:final_grid", "value_a": "absent", "source_b": "jolpica:qualifying",
                                        "value_b": "qualified", "chosen": "fia:final_grid",
                                        "note": "qualified but not on the official grid (did not start); left out of the computed grid"})
    slots = computed_grid(order, dict(places), back_threshold=int(regs["reg.grid_penalty_back_threshold"].value),
                          back_of_grid={r["driver_id"] for r in pen_rows if r["back_of_grid"]},
                          pit_lane={r["driver_id"] for r in pen_rows if r["pit_lane"]},
                          unclassified=[g["driver_id"] for g in grid_rows if g["driver_id"] not in set(order)])
    # A driver who qualified but is not on the official grid (withdrawn, not allowed to start) keeps the
    # car number from qualifying; the computed grid cannot know of the withdrawal, and the difference is logged.
    numbers = {**{d: int(n) for d, n in zip(q["driver_id"], q["car_number"])},
               **{g["driver_id"]: g["car_number"] for g in grid_rows}}
    computed = [{"event_id": ev.event_id, "session_code": code, "grid_kind": "computed", "driver_id": s.driver_id,
                 "car_number": numbers.get(s.driver_id), "position": s.position, "pit_lane_start": s.pit_lane_start,
                 "document": f"computed from qualifying and {d.title}"} for s in slots]
    built.add("grids", _prov(pd.DataFrame(computed), "derived:grid_rules", got[1], d.published, status="derived"))
    official = {g["driver_id"]: g["position"] for g in grid_rows}
    for s in slots:
        if official.get(s.driver_id) != s.position:
            built.discrepancies.append({"table": "grids", "key": f"{sid} {s.driver_id}", "field": "position",
                                        "source_a": "fia:final_grid", "value_a": str(official.get(s.driver_id)),
                                        "source_b": "computed", "value_b": str(s.position), "chosen": "fia:final_grid",
                                        "note": "computed grid differs from the official grid"})


def _prov(frame: pd.DataFrame, source: str, retrieved: str, available: Any, status: str = "measured") -> pd.DataFrame:
    frame["source"], frame["retrieved_at"], frame["available_from"], frame["status"] = source, retrieved, available, status
    frame["snapshot_id"] = None
    return frame


def _event(rd: Reader, built: Built, ev: cw.EventMatch, season: int, holdout: set[int],
           weekend: dict[int, tuple[str, str]], dmap: cw.DriverMap, teams: dict[str, str], lag: timedelta,
           cal_retrieved: str, unique_numbers: dict[int, str]) -> None:
    first_start = parse_utc(ev.sessions[0]["date_start"])
    schedule_public = first_start - SCHEDULE_NOTICE
    built.discrepancies.extend(ev.discrepancies)
    built.crosswalk.append({"kind": "event", "canonical_id": ev.event_id, "source": "openf1",
                            "source_id": str(ev.meeting["meeting_key"]), "valid_for": str(season), "method": "race_date"})
    built.crosswalk.append({"kind": "circuit", "canonical_id": ev.race["Circuit"]["circuitId"], "source": "openf1",
                            "source_id": str(ev.meeting["circuit_key"]), "valid_for": ev.event_id, "method": "race_date"})
    weekend_ids = {n: d for n, (d, _) in weekend.items()}
    race_done = False
    session_rows = []
    for s in ev.sessions:
        code = cw.SESSION_CODES[s["session_name"]]
        sid = f"{ev.event_id}:{code}"
        built.crosswalk.append({"kind": "session", "canonical_id": sid, "source": "openf1",
                                "source_id": str(s["session_key"]), "valid_for": ev.event_id, "method": "meeting_and_name"})
        stamps, first_lap, num2drv = _openf1_session(rd, built, ev, s, sid, code, weekend_ids, dmap, teams, unique_numbers)
        sched_end = parse_utc(s["date_end"])
        has_data = bool(stamps)
        actual_start = first_lap                         # start of the first timed lap
        actual_end = max([sched_end] + stamps) if stamps else None
        available = (actual_end or sched_end) + lag
        for name in list(built.tables):
            for frame in built.tables[name]:
                if "_pending" in frame.columns and (frame["_pending"] == sid).all():
                    frame["available_from"] = frame["available_from"].where(frame["available_from"].notna(), available)
                    del frame["_pending"]
        if code == "R" and has_data:
            race_done = True
        _jolpica_session(rd, built, ev, season, sid, code, available, num2drv)
        session_rows.append({"session_id": sid, "event_id": ev.event_id, "session_code": code,
                             "session_name": s["session_name"], "openf1_session_key": s["session_key"],
                             "scheduled_start": s["date_start"], "scheduled_end": s["date_end"],
                             "actual_start": actual_start, "actual_end": actual_end, "has_data": has_data})
    built.add("sessions", _prov(pd.DataFrame(session_rows), "openf1:sessions", cal_retrieved, schedule_public))
    race = ev.race
    built.add("events", _prov(pd.DataFrame([{
        "event_id": ev.event_id, "season": season, "round": ev.round, "name": race["raceName"],
        "circuit_id": race["Circuit"]["circuitId"], "circuit_name": race["Circuit"]["circuitName"],
        "locality": race["Circuit"]["Location"]["locality"], "country": race["Circuit"]["Location"]["country"],
        "format": "sprint" if "Sprint" in race else "standard", "race_start": ev.race_start,
        "race_start_jolpica": ev.race_start_jolpica, "first_session_start": first_start, "completed": race_done,
        "holdout": ev.round in holdout, "openf1_meeting_key": ev.meeting["meeting_key"],
        "scheduled_laps": None, "lap_length_m": None,
    }]), "jolpica:calendar+openf1:meetings", cal_retrieved, schedule_public))


def _openf1_session(rd: Reader, built: Built, ev: cw.EventMatch, s: dict, sid: str, code: str,
                    weekend_ids: dict[int, str], dmap: cw.DriverMap, teams: dict[str, str],
                    unique_numbers: dict[int, str]) -> tuple[list[datetime], datetime | None, dict[int, str]]:
    """OpenF1 tables of one session. Returns the timestamps seen (for its actual end), the first lap's
    start, and car number -> driver."""
    key = s["session_key"]
    warned: set[tuple[str, int]] = set()
    stamps: list[datetime] = []
    first_lap: datetime | None = None
    num2drv: dict[int, str] = {}
    got = rd.openf1("drivers", session_key=key)
    if got is not None:
        rows = []
        for d in got[0]:
            driver_id, method = dmap.resolve(d["driver_number"], d["last_name"], weekend_ids, sid)
            if d["team_name"] not in teams:
                raise CrosswalkError(f"{sid}: OpenF1 team {d['team_name']!r} has no constructor mapping")
            team_id = teams[d["team_name"]]
            num2drv[d["driver_number"]] = driver_id
            rows.append({"session_id": sid, "car_id": f"{team_id}:{driver_id}", "driver_id": driver_id, "team_id": team_id,
                         "driver_code": d.get("name_acronym") or dmap.codes.get(driver_id), "car_number": d["driver_number"],
                         "openf1_team_name": d["team_name"], "mapping_method": method})
            built.crosswalk.append({"kind": "driver", "canonical_id": driver_id, "source": "openf1",
                                    "source_id": str(d["driver_number"]), "valid_for": sid, "method": method})
        built.add("entries", _prov(pd.DataFrame(rows), "openf1:drivers", got[1], s["date_start"]))

    def drv(number: Any, table: str) -> str | None:
        """Car number -> driver id. None for a number no F1 car can carry (logged, row left out)."""
        if number is None:
            return None
        if not 1 <= int(number) <= 99:
            if (table, number) not in warned:
                warned.add((table, number))
                built.issue(table, sid, "driver_number", number, "not a valid F1 car number (1 to 99)",
                            "rows naming it are left out of the processed table; they remain in the raw cache")
            return None
        if number in num2drv:
            return num2drv[number]
        if number in weekend_ids:
            return weekend_ids[number]
        if number in unique_numbers:
            if (table, number) not in warned:
                warned.add((table, number))
                built.issue(table, sid, "driver_number", number, "car number not in the session's entry list",
                            f"mapped to {unique_numbers[number]}, the only driver with that number this season")
            return unique_numbers[number]
        raise CrosswalkError(f"{sid}: {table} names car {number}, which is not in the session's entry list "
                             "and is not unique to one driver this season")

    def pending(frame: pd.DataFrame, source: str, retrieved: str) -> pd.DataFrame:
        frame = _prov(frame, source, retrieved, None)
        frame["_pending"] = sid               # available_from is filled in once the actual end is known
        return frame

    # Stints (needed to label laps).
    stints = rd.openf1("stints", session_key=key)
    stint_rows = []
    for r in (stints[0] if stints else []):
        if drv(r["driver_number"], "stints") is None:
            continue
        stint_rows.append({"session_id": sid, "driver_id": drv(r["driver_number"], "stints"), "stint_number": r["stint_number"],
                           "compound_role": (r.get("compound") or None), "compound": None, "lap_start": r.get("lap_start"),
                           "lap_end": r.get("lap_end"), "tyre_age_at_start_laps": r.get("tyre_age_at_start")})
    if stint_rows:
        built.add("stints", pending(pd.DataFrame(stint_rows), "openf1:stints", stints[1]))

    pit = rd.openf1("pit", session_key=key)
    pit_rows = []
    for r in (pit[0] if pit else []):
        if drv(r["driver_number"], "pit") is None:
            continue
        t = parse_utc(r["date"])
        stamps.append(t)
        pit_rows.append({"session_id": sid, "driver_id": drv(r["driver_number"], "pit"), "lap_number": r["lap_number"],
                         "time": t, "lane_time_s": r.get("lane_duration"), "stationary_time_s": r.get("stop_duration"),
                         "jolpica_lane_time_s": None})
    pit_frame = pd.DataFrame(pit_rows)
    if len(pit_frame):
        dup = pit_frame.duplicated(["driver_id", "lap_number"], keep="first")
        for _, r in pit_frame[dup].iterrows():
            built.issue("pit_stops", f"{sid} {r.driver_id} lap {r.lap_number}", "lap_number", r.lap_number,
                        "two pit-lane passes recorded on the same lap", "second pass kept only in the raw cache")
        pit_frame = pit_frame[~dup]
        built.add("pit_stops", pending(pit_frame.copy(), "openf1:pit", pit[1]))
    pit_in = {(r["driver_id"], r["lap_number"]) for r in pit_rows}
    pit_known = bool(pit_rows) or code in ("R", "S")   # races always record their stops; practice usually does not

    laps = rd.openf1("laps", session_key=key)
    if laps is not None and laps[0]:
        by_stint = defaultdict(list)
        for r in stint_rows:
            by_stint[r["driver_id"]].append(r)
        rows = []
        for r in laps[0]:
            driver_id = drv(r["driver_number"], "laps")
            if driver_id is None:
                continue
            lap = r["lap_number"]
            start = parse_utc(r["date_start"]) if r.get("date_start") else None
            dur = r.get("lap_duration")
            if start is not None:
                stamps.append(start + timedelta(seconds=dur or 0))
                first_lap = start if first_lap is None else min(first_lap, start)
            stint = next((x for x in by_stint[driver_id]
                          if x["lap_start"] is not None and x["lap_start"] <= lap <= (x["lap_end"] if x["lap_end"] is not None else lap)), None)
            age = None
            if stint is not None and stint["tyre_age_at_start_laps"] is not None:
                age = stint["tyre_age_at_start_laps"] + lap - stint["lap_start"]
            secs = [r.get(f"duration_sector_{k}") for k in (1, 2, 3)]
            if dur is not None and all(x is not None for x in secs) and abs(sum(secs) - dur) > SECTOR_SUM_TOLERANCE_S:
                built.issue("laps", f"{sid} {driver_id} lap {lap}", "lap_time_s",
                            f"lap {dur:.3f} s, sectors sum to {sum(secs):.3f} s",
                            "sector times do not add up to the lap time", "kept as measured")
            rows.append({"session_id": sid, "driver_id": driver_id, "lap_number": lap, "lap_start": start, "lap_time_s": dur,
                         "s1_s": secs[0], "s2_s": secs[1], "s3_s": secs[2],
                         "speed_i1_mps": None if r.get("i1_speed") is None else r["i1_speed"] * KMH,
                         "speed_i2_mps": None if r.get("i2_speed") is None else r["i2_speed"] * KMH,
                         "speed_trap_mps": None if r.get("st_speed") is None else r["st_speed"] * KMH,
                         "is_pit_out": r.get("is_pit_out_lap"),
                         "is_pit_in": ((driver_id, lap) in pit_in) if pit_known else None,
                         "stint_number": None if stint is None else stint["stint_number"],
                         "compound_role": None if stint is None else stint["compound_role"],
                         "tyre_age_laps": age, "position": None})
        built.add("laps", pending(pd.DataFrame(rows), "openf1:laps", laps[1]))

    rc = rd.openf1("race_control", session_key=key)
    rows = []
    for i, r in enumerate(rc[0] if rc else []):
        t = parse_utc(r["date"])
        stamps.append(t)
        driver_id = None
        if r.get("driver_number") is not None:
            driver_id = num2drv.get(r["driver_number"]) or weekend_ids.get(r["driver_number"])
            if driver_id is None:
                built.issue("race_control", f"{sid} #{i}", "driver_number", r["driver_number"],
                            "car number not in the entry list", "driver_id left missing")
        rows.append({"session_id": sid, "sequence": i, "time": t, "lap_number": r.get("lap_number"),
                     "category": r.get("category"), "flag": r.get("flag"), "scope": r.get("scope"), "sector": r.get("sector"),
                     "driver_id": driver_id, "message": r.get("message"),
                     "kind": rc_kind(r.get("message"), r.get("category"), r.get("flag"))})
    if rows:
        frame = pd.DataFrame(rows)
        built.add("race_control", _prov(frame, "openf1:race_control", rc[1], frame["time"]))

    wx = rd.openf1("weather", session_key=key)
    rows = []
    for r in (wx[0] if wx else []):
        k = f"{sid} {r['date']}"
        hum = _none_if_zero(r.get("humidity"), built, "weather", k, "humidity")
        pres = _none_if_zero(r.get("pressure"), built, "weather", k, "pressure_pa")
        rows.append({"session_id": sid, "time": parse_utc(r["date"]),
                     "air_temp_c": _none_if_zero(r.get("air_temperature"), built, "weather", k, "air_temp_c"),
                     "track_temp_c": _none_if_zero(r.get("track_temperature"), built, "weather", k, "track_temp_c"),
                     "humidity": None if hum is None else hum / 100.0, "pressure_pa": None if pres is None else pres * 100.0,
                     "rain_flag": None if r.get("rainfall") is None else bool(r["rainfall"]),
                     "wind_speed_mps": r.get("wind_speed"), "wind_direction_deg": r.get("wind_direction")})
    if rows:
        frame = pd.DataFrame(rows).drop_duplicates(subset=["time"], keep="first")
        built.add("weather", _prov(frame, "openf1:weather", wx[1], frame["time"]))

    pos = rd.openf1("position", session_key=key)
    if pos is not None and pos[0]:
        frame = pd.DataFrame(pos[0])
        frame = pd.DataFrame({"session_id": sid, "driver_id": [drv(n, "position") for n in frame["driver_number"]],
                              "time": pd.to_datetime(frame["date"], utc=True, format="ISO8601"), "position": frame["position"]})
        frame = frame[frame["driver_id"].notna()]
        stamps.extend([frame["time"].min().to_pydatetime(), frame["time"].max().to_pydatetime()])
        frame = frame.drop_duplicates(subset=["driver_id", "time"], keep="last")
        built.add("positions", pending(frame, "openf1:position", pos[1]))

    iv = rd.openf1("intervals", session_key=key)
    if iv is not None and iv[0]:
        frame = pd.DataFrame(iv[0])
        g = [gap(v) for v in frame["gap_to_leader"]]
        a = [gap(v) for v in frame["interval"]]
        frame = pd.DataFrame({"session_id": sid, "driver_id": [drv(n, "intervals") for n in frame["driver_number"]],
                              "time": pd.to_datetime(frame["date"], utc=True, format="ISO8601"),
                              "gap_to_leader_s": [x[0] for x in g], "interval_s": [x[0] for x in a],
                              "laps_behind_leader": [x[1] for x in g], "laps_behind_ahead": [x[1] for x in a]})
        frame = frame[frame["driver_id"].notna()]
        stamps.extend([frame["time"].min().to_pydatetime(), frame["time"].max().to_pydatetime()])
        frame = frame.drop_duplicates(subset=["driver_id", "time"], keep="last")
        built.add("intervals", pending(frame, "openf1:intervals", iv[1]))

    ov = rd.openf1("overtakes", session_key=key)
    if ov is not None and ov[0]:
        frame = pd.DataFrame(ov[0])
        frame = pd.DataFrame({"session_id": sid,
                              "time": pd.to_datetime(frame["date"], utc=True, format="ISO8601"),
                              "overtaking_driver_id": [drv(n, "overtakes") for n in frame["overtaking_driver_number"]],
                              "overtaken_driver_id": [drv(n, "overtakes") for n in frame["overtaken_driver_number"]],
                              "position": frame["position"]})
        frame = frame[frame["overtaking_driver_id"].notna() & frame["overtaken_driver_id"].notna()]
        frame = frame.drop_duplicates(subset=["time", "overtaking_driver_id", "overtaken_driver_id"], keep="first")
        built.add("overtakes", pending(frame, "openf1:overtakes", ov[1]))

    # OpenF1's own classification, kept for the cross-check against Jolpica (the priority source).
    sr = rd.openf1("session_result", session_key=key) if code in ("R", "S") else None
    if sr is not None and sr[0]:
        built.tables["_openf1_results"].append(pd.DataFrame(
            [{"session_id": sid, "driver_id": drv(r["driver_number"], "session_result"), "position": r.get("position"),
              "laps": r.get("number_of_laps"), "dnf": r.get("dnf"), "dns": r.get("dns"), "dsq": r.get("dsq")} for r in sr[0]]))
    return stamps, first_lap, num2drv


def _jolpica_session(rd: Reader, built: Built, ev: cw.EventMatch, season: int, sid: str, code: str,
                     available: datetime, num2drv: dict[int, str]) -> None:
    if code in ("R", "S"):
        path, key = ("results.json", "Results") if code == "R" else ("sprint.json", "SprintResults")
        got = rd.jolpica(f"{season}/{ev.round}/{path}")
        rows = []
        for page in (got[0] if got else []):
            for race in page["RaceTable"]["Races"]:
                for r in race.get(key, []):
                    classified, status = finish_status(r["positionText"], r["status"])
                    grid = int(r["grid"]) if r.get("grid") not in (None, "") else None
                    if grid == 0:
                        built.issue("results", f"{sid} {r['Driver']['driverId']}", "grid_position", 0,
                                    "Jolpica writes 0 for a pit-lane start", "pit_lane_start = True, grid position missing")
                    rows.append({"session_id": sid, "driver_id": r["Driver"]["driverId"],
                                 "team_id": r["Constructor"]["constructorId"], "car_number": int(r["number"]),
                                 "position": int(r["positionText"]) if classified else None,
                                 "position_text": r["positionText"], "classified": classified, "finish_status": status,
                                 "status_text": r["status"], "laps_completed": int(r["laps"]),
                                 "elapsed_time_s": int(r["Time"]["millis"]) / 1000 if r.get("Time", {}).get("millis") else None,
                                 "points": float(r["points"]), "grid_position": None if grid in (0, None) else grid,
                                 "pit_lane_start": grid == 0 if grid is not None else None})
        if rows:
            built.add("results", _prov(pd.DataFrame(rows), f"jolpica:{path.removesuffix('.json')}", got[1], available))
            _check_results(built, sid, pd.DataFrame(rows))
    if code == "Q":
        got = rd.jolpica(f"{season}/{ev.round}/qualifying.json")
        rows = []
        for page in (got[0] if got else []):
            for race in page["RaceTable"]["Races"]:
                for r in race.get("QualifyingResults", []):
                    rows.append({"session_id": sid, "driver_id": r["Driver"]["driverId"],
                                 "team_id": r["Constructor"]["constructorId"], "car_number": int(r["number"]),
                                 "position": int(r["position"]), "q1_s": lap_time_s(r.get("Q1")),
                                 "q2_s": lap_time_s(r.get("Q2")), "q3_s": lap_time_s(r.get("Q3"))})
        if rows:
            built.add("qualifying", _prov(pd.DataFrame(rows), "jolpica:qualifying", got[1], available))
    if code == "R":
        got = rd.jolpica(f"{season}/{ev.round}/laps.json")
        rows = []
        for page in (got[0] if got else []):
            for race in page["RaceTable"]["Races"]:
                for lap in race.get("Laps", []):
                    for t in lap["Timings"]:
                        rows.append({"session_id": sid, "driver_id": t["driverId"], "lap_number": int(lap["number"]),
                                     "lap_time_s": lap_time_s(t.get("time")), "position": int(t["position"])})
        if rows:
            frame = pd.DataFrame(rows).drop_duplicates(subset=["driver_id", "lap_number"], keep="first")
            built.add("lap_positions", _prov(frame, "jolpica:laps", got[1], available))
        got = rd.jolpica(f"{season}/{ev.round}/pitstops.json")
        rows = []
        for page in (got[0] if got else []):
            for race in page["RaceTable"]["Races"]:
                for r in race.get("PitStops", []):
                    rows.append({"driver_id": r["driverId"], "lap_number": int(r["lap"]), "duration": lap_time_s(r.get("duration"))})
        built.tables["_jolpica_pits"].append(pd.DataFrame(rows).assign(session_id=sid) if rows else pd.DataFrame())


def _check_results(built: Built, sid: str, jolpica_rows: pd.DataFrame) -> None:
    """Jolpica (priority) against OpenF1's classification for the same session."""
    frames = [f for f in built.tables.get("_openf1_results", []) if len(f) and (f["session_id"] == sid).all()]
    if not frames:
        return
    other = frames[-1].set_index("driver_id")
    for r in jolpica_rows.itertuples(index=False):
        if r.driver_id not in other.index:
            built.discrepancies.append({"table": "results", "key": f"{sid} {r.driver_id}", "field": "presence",
                                        "source_a": "jolpica:results", "value_a": "present", "source_b": "openf1:session_result",
                                        "value_b": "absent", "chosen": "jolpica", "note": ""})
            continue
        o = other.loc[r.driver_id]
        pairs = [("position", r.position, o["position"]), ("laps_completed", r.laps_completed, o["laps"])]
        for name, a, b in pairs:
            if not (pd.isna(a) and pd.isna(b)) and (pd.isna(a) or pd.isna(b) or int(a) != int(b)):
                built.discrepancies.append({"table": "results", "key": f"{sid} {r.driver_id}", "field": name,
                                            "source_a": "jolpica", "value_a": str(a), "source_b": "openf1",
                                            "value_b": str(b), "chosen": "jolpica", "note": ""})


def cross_check(built: Built) -> None:
    """After all events: pit-lane times and lap times, OpenF1 (priority) against Jolpica."""
    pits = [f for f in built.tables.pop("_jolpica_pits", []) if len(f)]
    built.tables.pop("_openf1_results", None)
    if pits and built.tables.get("pit_stops"):
        jp = pd.concat(pits).set_index(["session_id", "driver_id", "lap_number"])["duration"]
        for frame in built.tables["pit_stops"]:
            idx = pd.MultiIndex.from_frame(frame[["session_id", "driver_id", "lap_number"]])
            frame["jolpica_lane_time_s"] = jp.reindex(idx).to_numpy()
            both = frame.dropna(subset=["lane_time_s", "jolpica_lane_time_s"])
            for r in both[(both["lane_time_s"] - both["jolpica_lane_time_s"]).abs() > LAP_TIME_TOLERANCE_S].itertuples():
                built.discrepancies.append({"table": "pit_stops", "key": f"{r.session_id} {r.driver_id} lap {r.lap_number}",
                                            "field": "lane_time_s", "source_a": "openf1", "value_a": f"{r.lane_time_s:.3f}",
                                            "source_b": "jolpica", "value_b": f"{r.jolpica_lane_time_s:.3f}",
                                            "chosen": "openf1", "note": ""})
        known = set(pd.concat(built.tables["pit_stops"])[["session_id", "driver_id", "lap_number"]].itertuples(index=False, name=None))
        for key in jp.index:
            if key not in known:
                built.discrepancies.append({"table": "pit_stops", "key": f"{key[0]} {key[1]} lap {key[2]}", "field": "presence",
                                            "source_a": "jolpica", "value_a": "present", "source_b": "openf1",
                                            "value_b": "absent", "chosen": "openf1", "note": "kept only as a discrepancy"})
    if built.tables.get("lap_positions") and built.tables.get("laps"):
        lp = pd.concat(built.tables["lap_positions"]).set_index(["session_id", "driver_id", "lap_number"])
        for frame in built.tables["laps"]:
            idx = pd.MultiIndex.from_frame(frame[["session_id", "driver_id", "lap_number"]])
            match = lp.reindex(idx)
            frame["position"] = match["position"].to_numpy()
            ours = pd.to_numeric(frame["lap_time_s"], errors="coerce").to_numpy(dtype=float)
            theirs = match["lap_time_s"].to_numpy(dtype=float)
            for i in (abs(ours - theirs) > LAP_TIME_TOLERANCE_S).nonzero()[0]:
                r = frame.iloc[i]
                built.discrepancies.append({"table": "laps", "key": f"{r.session_id} {r.driver_id} lap {r.lap_number}",
                                            "field": "lap_time_s", "source_a": "openf1", "value_a": f"{ours[i]:.3f}",
                                            "source_b": "jolpica", "value_b": f"{theirs[i]:.3f}", "chosen": "openf1",
                                            "note": "lap 1 is timed differently by the two sources" if r.lap_number == 1 else ""})
