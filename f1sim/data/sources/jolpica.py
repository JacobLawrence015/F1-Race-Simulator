"""Jolpica F1 (https://github.com/jolpica/jolpica-f1): which raw requests freeze a season (P-006).

Season level: the calendar, drivers, constructors and circuits. Per completed round: results,
qualifying, pit stops and lap times, plus sprint results on sprint weekends. Every request is paged
(`limit=100&offset=…`, the largest page Jolpica serves); the first page's `MRData.total` says how many
pages follow. The project's rate limits (500 an hour) set the spacing.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from f1sim.data.plan import PlannedRequest
from f1sim.errors import ValidationError
from f1sim.models.params import parse_utc

SOURCE = "jolpica"
BASE = "https://api.jolpi.ca/ergast/f1"
PAGE = 100
MIN_INTERVAL_S = 7.5   # 480 an hour, under Jolpica's 500 an hour
ROUND_PATHS = ("results.json", "qualifying.json", "pitstops.json", "laps.json")


def page_url(path_url: str, offset: int) -> str:
    return f"{path_url}?limit={PAGE}&offset={offset}"


def calendar_url(season: int) -> str:
    return page_url(f"{BASE}/{season}.json", 0)


def races(calendar: Any) -> list[dict]:
    try:
        table = calendar["MRData"]["RaceTable"]["Races"]
    except (KeyError, TypeError):
        raise ValidationError("Jolpica calendar: no MRData.RaceTable.Races") from None
    if not isinstance(table, list) or not table:
        raise ValidationError("Jolpica calendar: no races")
    for r in table:
        if not all(k in r for k in ("round", "raceName", "date")):
            raise ValidationError(f"Jolpica calendar: a race lacks round, raceName or date: {r}")
    return table


def race_start(race: dict) -> datetime:
    time = race.get("time") or "23:59:59Z"   # no published time: treat the race as ending that day
    return parse_utc(f"{race['date']}T{time}")


def completed_rounds(calendar: Any, now: datetime, min_age: timedelta) -> list[dict]:
    # A Grand Prix runs for at most 3 hours including suspensions (RACE-04); count from then.
    return [r for r in races(calendar) if race_start(r) + timedelta(hours=3) + min_age <= now]


def plan(calendar: Any, now: datetime, min_age: timedelta) -> list[PlannedRequest]:
    season = races(calendar)[0]["season"]
    done = completed_rounds(calendar, now, min_age)
    # These lists grow during a season (a practice stand-in joins the drivers), so a copy older than the last race is stale.
    last = max((race_start(r) + timedelta(hours=3) for r in done), default=None)
    out = [PlannedRequest(SOURCE, f"{BASE}/{season}/{what}.json", f"{season} {what}", what, paged=True, fresh_after=last)
           for what in ("drivers", "constructors", "circuits")]
    for r in done:
        paths = ROUND_PATHS + (("sprint.json",) if "Sprint" in r else ())
        for path in paths:
            out.append(PlannedRequest(SOURCE, f"{BASE}/{season}/{r['round']}/{path}",
                                      f"round {r['round']} {r['raceName']}", path.removesuffix(".json"), paged=True))
    return out


def total(page: Any) -> int:
    try:
        return int(page["MRData"]["total"])
    except (KeyError, TypeError, ValueError):
        raise ValidationError("Jolpica page: MRData.total missing or not a number") from None
