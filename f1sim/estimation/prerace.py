"""Pre-race facts of one event, read through a `DataView` (normally `as_of` = the race start).

These are what the model and the baselines may know before the lights go out:
- **Starters.** The official FIA starting grid. Pit-lane starters, who have no grid slot, go behind the
  grid in qualifying order, then by car number (D-038).
- **Teams and driver codes.** The race entry list, or the qualifying entry list if the race one is not
  readable.
- **Qualifying.** Each driver's best lap: the fastest of their Q1, Q2 and Q3 times.
- **Practice long runs.** These are stints in FP1 to FP3 on a dry compound (soft, medium or hard).
  - Out-laps, in-laps and untimed laps are dropped, as are laps more than 7% slower than the stint's
    median.
  - A stint with at least 6 laps left counts as a long run, and its pace is the median of those laps.
  - Each run is compared with the session's median long run on the same compound. If fewer than 3 runs
    used that compound in the session, it is compared with the session median.
  - A driver's long-run pace is the lap-weighted mean of these differences, in seconds per lap; negative
    is faster.

A value that does not exist stays missing (NaN), never 0. What to do with a missing value is each
user's own documented rule.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

import numpy as np
import pandas as pd

from f1sim.data.asof import DataView
from f1sim.errors import ConfigError, LeakageError, MissingDataError

PRACTICE = ("FP1", "FP2", "FP3")
DRY_ROLES = ("SOFT", "MEDIUM", "HARD")
LONG_RUN_MIN_LAPS = 6
LONG_RUN_SLOW_FACTOR = 1.07
COMPOUND_MIN_RUNS = 3


@dataclass(frozen=True)
class PreRace:
    event_id: str
    season: int
    round: int
    name: str
    circuit_id: str
    race_start: datetime
    n_laps: int
    lap_length_m: float
    sector_m: tuple[float, float, float] | None
    car_ids: tuple[str, ...]            # "<team>:<driver>", sorted: this is the car_index order
    team_ids: tuple[str, ...]
    driver_ids: tuple[str, ...]
    driver_codes: tuple[str, ...]
    grid_slot: np.ndarray               # (n,) 1..n
    pit_lane_start: np.ndarray          # (n,) bool
    quali_best_s: np.ndarray            # (n,) NaN = no time set
    long_run_s: np.ndarray              # (n,) relative long-run pace, NaN = no long run
    long_run_laps: np.ndarray           # (n,) laps behind long_run_s
    notes: tuple[str, ...] = field(default=())

    @property
    def n(self) -> int:
        return len(self.car_ids)


def _one_event(view: DataView, event_id: str) -> pd.Series:
    ev = view.table("events", event_id=event_id)
    if not len(ev):
        raise ConfigError(f"unknown event {event_id!r}, or its schedule is not public by {view.as_of:%Y-%m-%d %H:%M}")
    return ev.iloc[0]


def _session(view: DataView, table: str, session_id: str) -> pd.DataFrame:
    """Rows of one session, or an empty frame when the session has none (yet)."""
    try:
        return view.table(table, session_id=session_id)
    except LeakageError:
        raise
    except MissingDataError:
        return pd.DataFrame()


def best_qualifying(q: pd.DataFrame) -> dict[str, float]:
    if not len(q):
        return {}
    best = q[["q1_s", "q2_s", "q3_s"]].astype("Float64").min(axis=1, skipna=True)
    return {str(d): (float(b) if pd.notna(b) else float("nan")) for d, b in zip(q["driver_id"], best)}


def long_runs(laps: pd.DataFrame) -> pd.DataFrame:
    """One row per long run: session_id, driver_id, stint_number, compound_role, laps, pace_s, rel_s."""
    cols = ["session_id", "driver_id", "stint_number", "compound_role", "laps", "pace_s", "rel_s"]
    if not len(laps):
        return pd.DataFrame(columns=cols)
    clean = laps[laps["lap_time_s"].notna() & ~laps["is_pit_out"].fillna(False).astype(bool)
                 & ~laps["is_pit_in"].fillna(False).astype(bool) & laps["compound_role"].isin(DRY_ROLES)
                 & laps["stint_number"].notna()]
    rows = []
    for (sid, drv, stint), g in clean.groupby(["session_id", "driver_id", "stint_number"], sort=True):
        t = g["lap_time_s"].to_numpy(dtype=float)
        t = t[t <= LONG_RUN_SLOW_FACTOR * np.median(t)]
        if t.size >= LONG_RUN_MIN_LAPS:
            rows.append({"session_id": sid, "driver_id": drv, "stint_number": int(stint),
                         "compound_role": str(g["compound_role"].iloc[0]), "laps": int(t.size),
                         "pace_s": float(np.median(t))})
    runs = pd.DataFrame(rows, columns=cols[:-1])
    if not len(runs):
        return pd.DataFrame(columns=cols)
    rel = []
    for r in runs.itertuples(index=False):
        same = runs[(runs["session_id"] == r.session_id) & (runs["compound_role"] == r.compound_role)]
        ref = same if len(same) >= COMPOUND_MIN_RUNS else runs[runs["session_id"] == r.session_id]
        rel.append(r.pace_s - float(ref["pace_s"].median()))
    return runs.assign(rel_s=rel)


def read_prerace(view: DataView, event_id: str) -> PreRace:
    """Everything the predictors may know about `event_id` at `view.as_of`. Raises MissingDataError on gaps."""
    ev = _one_event(view, event_id)
    notes: list[str] = []
    if pd.isna(ev["scheduled_laps"]) or pd.isna(ev["lap_length_m"]):
        raise MissingDataError(f"{event_id}: scheduled laps or lap length unknown (FIA circuit map not read)")

    grid = view.table("grids", event_id=event_id)
    grid = grid[(grid["session_code"] == "R") & (grid["grid_kind"] == "official")]
    if not len(grid):
        raise MissingDataError(f"{event_id}: no official starting grid readable at {view.as_of:%Y-%m-%d %H:%M} UTC")

    try:
        entries = _session(view, "entries", f"{event_id}:R")
    except LeakageError:
        entries = pd.DataFrame()
    if not len(entries):
        entries = _session(view, "entries", f"{event_id}:Q")
        notes.append("race entry list not readable; teams taken from the qualifying entry list")
    team = dict(zip(entries["driver_id"], entries["team_id"]))
    code = dict(zip(entries["driver_id"], entries["driver_code"]))
    missing = sorted(set(grid["driver_id"]) - set(team))
    if missing:
        raise MissingDataError(f"{event_id}: grid driver(s) {', '.join(missing)} not in the entry list")
    left_out = sorted(set(team) - set(grid["driver_id"]))
    if left_out:
        notes.append(f"entered but not on the official grid (not starters): {', '.join(left_out)}")

    q = _session(view, "qualifying", f"{event_id}:Q")
    quali = best_qualifying(q)
    quali_pos = dict(zip(q["driver_id"], q["position"])) if len(q) else {}
    no_time = sorted(d for d in grid["driver_id"] if np.isnan(quali.get(d, float("nan"))))
    if no_time:
        notes.append(f"no qualifying time: {', '.join(no_time)}")

    slotted = grid[grid["position"].notna()].sort_values("position")
    pit_lane = grid[grid["position"].isna()].copy()
    pit_lane["_q"] = [quali_pos.get(d, pd.NA) for d in pit_lane["driver_id"]]
    pit_lane = pit_lane.sort_values(["_q", "car_number"], na_position="last")
    order = list(slotted["driver_id"]) + list(pit_lane["driver_id"])
    slot_of = {d: i + 1 for i, d in enumerate(order)}
    if len(pit_lane):
        notes.append(f"pit-lane start(s) placed behind the grid: {', '.join(pit_lane['driver_id'])}")

    sessions = view.table("sessions", event_id=event_id)
    laps = []
    for sid in sessions.loc[sessions["session_code"].isin(PRACTICE), "session_id"]:
        part = _session(view, "laps", sid)
        if len(part):
            laps.append(part)
    runs = long_runs(pd.concat(laps, ignore_index=True) if laps else pd.DataFrame())
    lr, lr_laps = {}, {}
    for drv, g in runs.groupby("driver_id"):
        w = g["laps"].to_numpy(dtype=float)
        lr[drv] = float(np.average(g["rel_s"].to_numpy(dtype=float), weights=w))
        lr_laps[drv] = int(w.sum())
    no_run = sorted(d for d in order if d not in lr)
    if no_run:
        notes.append(f"no practice long run: {', '.join(no_run)}")

    drivers = sorted(order, key=lambda d: f"{team[d]}:{d}")
    circuits = view.table("circuits", event_id=event_id)
    sectors = None
    if len(circuits) and circuits[["sector1_m", "sector2_m", "sector3_m"]].notna().all(axis=None):
        c = circuits.iloc[0]
        sectors = (float(c["sector1_m"]), float(c["sector2_m"]), float(c["sector3_m"]))
    return PreRace(
        event_id=event_id, season=int(ev["season"]), round=int(ev["round"]), name=str(ev["name"]),
        circuit_id=str(ev["circuit_id"]), race_start=ev["race_start"].to_pydatetime(),
        n_laps=int(ev["scheduled_laps"]), lap_length_m=float(ev["lap_length_m"]), sector_m=sectors,
        car_ids=tuple(f"{team[d]}:{d}" for d in drivers), team_ids=tuple(str(team[d]) for d in drivers),
        driver_ids=tuple(drivers), driver_codes=tuple(str(code.get(d, d[:3].upper())) for d in drivers),
        grid_slot=np.array([slot_of[d] for d in drivers], dtype=np.int64),
        pit_lane_start=np.array([d in set(pit_lane["driver_id"]) for d in drivers], dtype=bool),
        quali_best_s=np.array([quali.get(d, float("nan")) for d in drivers], dtype=float),
        long_run_s=np.array([lr.get(d, float("nan")) for d in drivers], dtype=float),
        long_run_laps=np.array([lr_laps.get(d, 0) for d in drivers], dtype=np.int64),
        notes=tuple(notes),
    )
