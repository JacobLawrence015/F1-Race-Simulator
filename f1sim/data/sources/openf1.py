"""OpenF1 (https://openf1.org/docs/): which raw requests freeze a season's timing data (P-006).

Per completed session: drivers, laps, stints, pit, race_control, weather, session_result and position;
for Race-type sessions (Grands Prix and Sprints) also intervals and overtakes. Per Grand Prix meeting
whose qualifying is complete: starting_grid. Telemetry (car_data, location) waits for Stage 4 and team
radio is not used. A session counts as completed `min_age` after its scheduled end, so data that is
still being filled in (OpenF1 adds `stop_duration` some hours later) is not frozen too early.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from f1sim.data.plan import PlannedRequest
from f1sim.errors import ValidationError
from f1sim.models.params import parse_utc

SOURCE = "openf1"
BASE = "https://api.openf1.org/v1"
MIN_INTERVAL_S = 2.1   # about 28 a minute, under the 30 a minute in A-06
SESSION_ENDPOINTS = ("drivers", "laps", "stints", "pit", "race_control", "weather", "session_result", "position")
RACE_ENDPOINTS = ("intervals", "overtakes")
_MEETING_KEYS = ("meeting_key", "meeting_name", "date_start", "is_cancelled")
_SESSION_KEYS = ("session_key", "meeting_key", "session_type", "session_name", "date_start", "date_end", "is_cancelled")


def car_data_url(session_key: int, driver_number: int) -> str:
    """Telemetry of one driver in one session (Stage 4b; D-042)."""
    return f"{BASE}/car_data?driver_number={int(driver_number)}&session_key={int(session_key)}"


def calendar_urls(season: int) -> list[str]:
    return [f"{BASE}/meetings?year={season}", f"{BASE}/sessions?year={season}"]


def _check(records: Any, keys: tuple[str, ...], what: str) -> list[dict]:
    if not isinstance(records, list) or not records:
        raise ValidationError(f"OpenF1 {what}: expected a non-empty list")
    for i, r in enumerate(records):
        missing = [k for k in keys if not isinstance(r, dict) or k not in r]
        if missing:
            raise ValidationError(f"OpenF1 {what}: record {i} lacks {', '.join(missing)}")
    return records


def is_testing(meeting: dict) -> bool:
    return "testing" in str(meeting.get("meeting_name", "")).lower()


def completed_sessions(meetings: Any, sessions: Any, now: datetime, min_age: timedelta) -> list[tuple[dict, dict]]:
    """(meeting, session) pairs that are not cancelled and ended at least `min_age` before `now`."""
    meetings = {m["meeting_key"]: m for m in _check(meetings, _MEETING_KEYS, "meetings")}
    out = []
    for s in _check(sessions, _SESSION_KEYS, "sessions"):
        meeting = meetings.get(s["meeting_key"])
        if meeting is None:
            raise ValidationError(f"OpenF1 session {s['session_key']} names unknown meeting {s['meeting_key']}")
        if meeting["is_cancelled"] or s["is_cancelled"]:
            continue
        if parse_utc(s["date_end"]) + min_age <= now:
            out.append((meeting, s))
    return sorted(out, key=lambda pair: pair[1]["date_start"])


def plan(meetings: Any, sessions: Any, now: datetime, min_age: timedelta) -> list[PlannedRequest]:
    requests: list[PlannedRequest] = []
    qualified: dict[int, dict] = {}
    for meeting, s in completed_sessions(meetings, sessions, now, min_age):
        label = f"{meeting['meeting_name']} / {s['session_name']}"
        endpoints = SESSION_ENDPOINTS + (RACE_ENDPOINTS if s["session_type"] == "Race" else ())
        for endpoint in endpoints:
            requests.append(PlannedRequest(SOURCE, f"{BASE}/{endpoint}?session_key={s['session_key']}", label, endpoint))
        if s["session_name"] == "Qualifying" and not is_testing(meeting):
            qualified[meeting["meeting_key"]] = meeting
    for key, meeting in qualified.items():
        requests.append(PlannedRequest(SOURCE, f"{BASE}/starting_grid?meeting_key={key}",
                                       f"{meeting['meeting_name']} / starting grid", "starting_grid"))
    return requests


def is_no_data(status: int, body: bytes) -> bool:
    """OpenF1 answers a query that matches nothing with HTTP 404 and 'No results found'."""
    return status == 404 and b"no results" in body.lower()
