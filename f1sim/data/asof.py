"""`DataView(as_of)`: the single read path to processed data (brief 7.3; CONTRACTS.md 3.2).

- `table(name)` returns only rows whose `available_from` is not later than `as_of`.
- Naming a session whose rows exist but are not yet available raises `LeakageError`. In a backtest
  `as_of` is the race start, so asking for that race's laps, stints, pit stops, results, positions,
  intervals or overtakes raises.
- Race control and weather are filtered by each row's own time, so notices published before the start
  (the FIA's rain-risk message, for example) stay readable (P-007); `pre_start_notices` returns them.
- Derived fields that would reveal a later outcome are masked: a session's actual start and end and
  `has_data`, and an event's `completed`, read as missing until the session has ended by `as_of`.
- The bookkeeping tables (crosswalk, discrepancies, issues) are not served here: they can quote race
  data. Use `Snapshot.audit()` for them, never in estimation or backtests.
- `exclude_events` hides whole events (Stage 3: the frozen holdout, D-037). Their rows are dropped from
  every table except `events` and `sessions`. The schedule stays visible, so the calendar is complete,
  but the masked fields stay masked. Asking for an excluded event or one of its sessions by id raises
  `LeakageError`.
"""
from __future__ import annotations

from datetime import datetime
from typing import Iterable

import pandas as pd

from f1sim.data import schema
from f1sim.data.snapshot import Snapshot
from f1sim.errors import ConfigError, LeakageError

SCHEDULE_TABLES = ("events", "sessions")


def _event_of(frame: pd.DataFrame) -> pd.Series | None:
    if "event_id" in frame.columns:
        return frame["event_id"]
    if "session_id" in frame.columns:
        return frame["session_id"].str.rsplit(":", n=1).str[0]
    return None


class DataView:
    def __init__(self, snapshot: Snapshot, as_of: datetime, *, exclude_events: Iterable[str] = ()) -> None:
        if not isinstance(as_of, datetime) or as_of.tzinfo is None:
            raise ConfigError("as_of must be a time-zone aware datetime (UTC)")
        self.snapshot = snapshot
        self._as_of = pd.Timestamp(as_of).tz_convert("UTC")
        self.exclude_events = frozenset(exclude_events)

    def _refuse_excluded(self, event_id: str | None, session_id: str | None) -> None:
        named = event_id if event_id is not None else (session_id.rsplit(":", 1)[0] if session_id else None)
        if named is not None and named in self.exclude_events:
            raise LeakageError(f"{named} is excluded from this view (frozen holdout, DECISIONS.md D-037); "
                               "its data may not be read here")

    @property
    def as_of(self) -> datetime:
        return self._as_of.to_pydatetime()

    @property
    def snapshot_id(self) -> str:
        return self.snapshot.snapshot_id

    def _sessions_raw(self) -> pd.DataFrame:
        return self.snapshot._load("sessions")

    def table(self, name: str, *, event_id: str | None = None, session_id: str | None = None) -> pd.DataFrame:
        if name in schema.META_TABLES:
            raise ConfigError(f"{name!r} is an audit table; it is not served through DataView (use Snapshot.audit)")
        if name not in schema.TABLES:
            raise ConfigError(f"unknown table {name!r}")
        self._refuse_excluded(event_id, session_id)
        frame = self.snapshot._load(name)
        if self.exclude_events and name not in SCHEDULE_TABLES:
            events = _event_of(frame)
            if events is not None:
                frame = frame[~events.isin(self.exclude_events)]
        if session_id is not None:
            if "session_id" not in frame.columns:
                raise ConfigError(f"table {name} has no session_id")
            frame = frame[frame["session_id"] == session_id]
            if len(frame) and not (frame["available_from"] <= self._as_of).any():
                first = frame["available_from"].min()
                raise LeakageError(f"{name} for {session_id} becomes available at {first.isoformat()}; "
                                   f"as_of is {self._as_of.isoformat()}")
        if event_id is not None:
            if "event_id" in frame.columns:
                frame = frame[frame["event_id"] == event_id]
            elif "session_id" in frame.columns:
                frame = frame[frame["session_id"].str.startswith(f"{event_id}:")]
            else:
                raise ConfigError(f"table {name} cannot be filtered by event")
        out = frame[frame["available_from"] <= self._as_of].reset_index(drop=True).copy()
        return self._mask(name, out)

    def _mask(self, name: str, frame: pd.DataFrame) -> pd.DataFrame:
        if name not in ("sessions", "events") or not len(frame):
            return frame
        sessions = self._sessions_raw()
        ended = sessions["actual_end"].notna() & (sessions["actual_end"] <= self._as_of)
        if name == "sessions":
            done = frame["session_id"].map(dict(zip(sessions["session_id"], ended))).fillna(False).astype(bool)
            for col in ("actual_start", "actual_end", "has_data"):
                frame[col] = frame[col].where(done)
            return frame
        race_done = {sid.rsplit(":", 1)[0]: bool(e) for sid, e in zip(sessions["session_id"], ended) if sid.endswith(":R")}
        known = frame["event_id"].map(race_done).fillna(False).astype(bool)
        frame["completed"] = frame["completed"].where(known)
        return frame

    def pre_start_notices(self, event_id: str) -> pd.DataFrame:
        """Race-control messages of the race session dated before the scheduled race start (P-007)."""
        self._refuse_excluded(event_id, None)
        events = self.table("events", event_id=event_id)
        if not len(events):
            raise ConfigError(f"unknown event {event_id!r} (or its schedule is not public by {self._as_of})")
        start = events["race_start"].iloc[0]
        rc = self.table("race_control", event_id=event_id)
        rc = rc[(rc["session_id"] == f"{event_id}:R") & (rc["time"] < start)]
        return rc.reset_index(drop=True)
