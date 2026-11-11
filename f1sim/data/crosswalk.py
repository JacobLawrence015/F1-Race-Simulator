"""Identifier crosswalk (D-002): Jolpica's ids are canonical; OpenF1 keys and car numbers map onto them.

- Events: each Jolpica round is matched to the one OpenF1 meeting whose dates contain the race date.
  The race start comes from OpenF1; if Jolpica differs, the earlier time is used and the difference is
  logged (D-026).
- Drivers: by that weekend's car numbers in Jolpica's results and qualifying; then by permanent number
  (with a family-name check); then by a unique family-name match against Jolpica's season driver list,
  which includes practice-only drivers. Anything still unresolved raises CrosswalkError: no row is
  silently skipped.
- Teams: OpenF1 team names map to Jolpica constructor ids through the drivers matched by car number.
"""
from __future__ import annotations

import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from f1sim.data.sources import jolpica as jol
from f1sim.data.sources import openf1
from f1sim.errors import CrosswalkError
from f1sim.models.params import parse_utc

SESSION_CODES = {"Practice 1": "FP1", "Practice 2": "FP2", "Practice 3": "FP3", "Sprint Qualifying": "SQ",
                 "Sprint": "S", "Qualifying": "Q", "Race": "R"}
START_TOLERANCE_S = 60.0


@dataclass
class EventMatch:
    event_id: str
    round: int
    race: dict                         # Jolpica race record
    meeting: dict                      # OpenF1 meeting record
    sessions: list[dict]               # OpenF1 session records, by start time
    race_start: datetime
    race_start_jolpica: datetime
    discrepancies: list[dict] = field(default_factory=list)


def norm_name(text: str) -> str:
    plain = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode()
    return "".join(ch for ch in plain.lower() if ch.isalpha())


def match_events(meetings: list[dict], sessions: list[dict], races: list[dict]) -> list[EventMatch]:
    live = [m for m in meetings if not m["is_cancelled"] and not openf1.is_testing(m)]
    by_meeting = defaultdict(list)
    for s in sessions:
        by_meeting[s["meeting_key"]].append(s)
    out, used = [], set()
    for race in races:
        day = datetime.fromisoformat(race["date"]).date()
        hits = [m for m in live
                if parse_utc(m["date_start"]).date() - timedelta(days=1) <= day <= parse_utc(m["date_end"]).date() + timedelta(days=1)]
        if len(hits) != 1:
            raise CrosswalkError(f"Jolpica round {race['round']} ({race['raceName']}, {race['date']}) matches "
                                 f"{len(hits)} OpenF1 meetings")
        meeting = hits[0]
        used.add(meeting["meeting_key"])
        own = sorted((s for s in by_meeting[meeting["meeting_key"]] if not s["is_cancelled"]), key=lambda s: s["date_start"])
        for s in own:
            if s["session_name"] not in SESSION_CODES:
                raise CrosswalkError(f"unknown OpenF1 session name {s['session_name']!r} (session {s['session_key']})")
        races_o = [s for s in own if s["session_name"] == "Race"]
        if len(races_o) != 1:
            raise CrosswalkError(f"OpenF1 meeting {meeting['meeting_key']} has {len(races_o)} Race sessions")
        start_o, start_j = parse_utc(races_o[0]["date_start"]), jol.race_start(race)
        event_id = f"{race['season']}-{int(race['round']):02d}-{race['Circuit']['circuitId']}"
        match = EventMatch(event_id, int(race["round"]), race, meeting, own, min(start_o, start_j), start_j)
        if abs((start_o - start_j).total_seconds()) > START_TOLERANCE_S:
            match.discrepancies.append({
                "table": "events", "key": event_id, "field": "race_start",
                "source_a": "openf1:sessions", "value_a": start_o.isoformat(),
                "source_b": "jolpica:calendar", "value_b": start_j.isoformat(),
                "chosen": "earlier of the two (D-026)", "note": "race start times disagree",
            })
        out.append(match)
    unmatched = [m["meeting_name"] for m in live if m["meeting_key"] not in used]
    if unmatched:
        raise CrosswalkError(f"OpenF1 meetings with no Jolpica round: {', '.join(unmatched)}")
    return out


class DriverMap:
    def __init__(self, season_drivers: list[dict]) -> None:
        self.family: dict[str, list[str]] = defaultdict(list)
        self.permanent: dict[int, tuple[str, str]] = {}
        for d in season_drivers:
            self.family[norm_name(d["familyName"])].append(d["driverId"])
            if d.get("permanentNumber"):
                self.permanent[int(d["permanentNumber"])] = (d["driverId"], norm_name(d["familyName"]))
        self.codes = {d["driverId"]: d.get("code") for d in season_drivers}

    def resolve(self, number: int, last_name: str, weekend: dict[int, str], where: str) -> tuple[str, str]:
        if number in weekend:
            return weekend[number], "weekend_number"
        family = norm_name(last_name)
        if number in self.permanent and self.permanent[number][1] == family:
            return self.permanent[number][0], "permanent_number"
        hits = self.family.get(family, [])
        if len(hits) == 1:
            return hits[0], "family_name"
        raise CrosswalkError(f"{where}: cannot map car {number} ({last_name}) to a Jolpica driver "
                             f"({len(hits)} family-name matches)")


def team_map(votes: list[tuple[str, str]]) -> dict[str, str]:
    """OpenF1 team name -> constructor id, from (team_name, constructor_id) pairs of number-matched drivers."""
    counts: dict[str, Counter] = defaultdict(Counter)
    for name, constructor in votes:
        counts[name][constructor] += 1
    out = {}
    for name, c in counts.items():
        if len(c) > 1:
            raise CrosswalkError(f"OpenF1 team name {name!r} maps to several constructors: {dict(c)}")
        out[name] = next(iter(c))
    # Two OpenF1 names for one constructor (a mid-season rename) is allowed; the crosswalk table lists both.
    return out
