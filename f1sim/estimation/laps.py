"""Representative laps (MATHS.md 1.3; DECISIONS.md D-043).

A lap is representative if it passes every filter below. Each filter is named, and the number of laps
it removes is reported. A lap removed by several filters is counted under the first one that removes it.

| filter          | removes                                                                               |
|-----------------|---------------------------------------------------------------------------------------|
| no_time         | laps without a lap time, a start time or a stint                                      |
| pit             | in-laps and out-laps                                                                  |
| first_lap       | lap 1 of a race or sprint                                                             |
| neutralised     | laps overlapping a Safety Car, VSC or red-flag period, or the lap after one ends      |
| yellow          | laps overlapping a yellow or double-yellow period (by time; marshal sectors cannot be |
|                 | placed without location data)                                                         |
| low_grip        | laps during Low Grip Conditions                                                       |
| not_dry         | laps not on a dry compound (C1 to C5)                                                 |
| slow            | laps more than `slow_margin` above the median of the driver's stint                   |
| short_stint     | laps of stints with fewer than `min_stint_laps` laps left                             |

The table has the race laps joined with the stint's C-number (`compound`) and `tyre_age`: laps on the set
at the start of the lap.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

DRY = ("C1", "C2", "C3", "C4", "C5")
FILTERS = ("no_time", "pit", "first_lap", "neutralised", "yellow", "low_grip", "not_dry", "slow", "short_stint")


@dataclass(frozen=True)
class LapFilterSettings:
    slow_margin: float = 0.05          # fraction above the stint median
    min_stint_laps: int = 5
    neutral_extra_s: float = 120.0     # time after an SC or VSC ends (about one lap) still counted as neutralised
    red_flag_window_s: float = 600.0   # a red flag neutralises at least this long after it is shown
    use_yellow: bool = True


@dataclass(frozen=True)
class RepresentativeLaps:
    session_id: str
    laps: pd.DataFrame                 # representative laps only
    removed: dict[str, int] = field(default_factory=dict)
    total: int = 0


def _periods(rc: pd.DataFrame, start_kinds: tuple[str, ...], end_kinds: tuple[str, ...],
             extra_s: float, default_s: float) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """Time intervals from each start message to the next end message (or start + default)."""
    rc = rc.sort_values("time")
    out = []
    starts = rc[rc["kind"].isin(start_kinds)]["time"].tolist()
    ends = rc[rc["kind"].isin(end_kinds)]["time"].tolist()
    for s in starts:
        later = [e for e in ends if e >= s]
        e = later[0] if later else s + pd.Timedelta(seconds=default_s)
        out.append((s, e + pd.Timedelta(seconds=extra_s)))
    return out


def _yellow_periods(rc: pd.DataFrame) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    rc = rc.sort_values("time")
    out = []
    flags = rc[rc["flag"].isin(["YELLOW", "DOUBLE YELLOW"]) & rc["sector"].notna()]
    clears = rc[(rc["flag"] == "CLEAR") & rc["sector"].notna()]
    for r in flags.itertuples(index=False):
        later = clears[(clears["sector"] == r.sector) & (clears["time"] >= r.time)]["time"]
        end = later.iloc[0] if len(later) else r.time + pd.Timedelta(seconds=120)
        out.append((r.time, end))
    track = rc[rc["flag"].isin(["YELLOW", "DOUBLE YELLOW"]) & (rc["scope"] == "Track")]
    for r in track.itertuples(index=False):
        out.append((r.time, r.time + pd.Timedelta(seconds=120)))
    return out


def _overlaps(start: pd.Series, end: pd.Series, periods: list[tuple[pd.Timestamp, pd.Timestamp]]) -> pd.Series:
    hit = pd.Series(False, index=start.index)
    for a, b in periods:
        hit |= (start < b) & (end > a)
    return hit


def representative_laps(session_id: str, laps: pd.DataFrame, stints: pd.DataFrame, race_control: pd.DataFrame,
                        *, race: bool, settings: LapFilterSettings = LapFilterSettings()) -> RepresentativeLaps:
    """Filter one session's laps. `race` turns on the first-lap filter (races and sprints)."""
    total = len(laps)
    removed = {f: 0 for f in FILTERS}
    if not total:
        return RepresentativeLaps(session_id, laps.assign(compound=pd.Series(dtype="string"),
                                                          tyre_age=pd.Series(dtype=float)), removed, 0)
    st = stints[["driver_id", "stint_number", "compound", "tyre_age_at_start_laps", "lap_start"]].rename(
        columns={"lap_start": "stint_first_lap"})
    df = laps.merge(st, on=["driver_id", "stint_number"], how="left")
    df = df.assign(tyre_age=(df["tyre_age_at_start_laps"].astype("Float64").fillna(0)
                             + df["lap_number"].astype("Float64") - df["stint_first_lap"].astype("Float64")).astype(float))
    keep = pd.Series(True, index=df.index)

    def drop(name: str, mask: pd.Series) -> None:
        mask = mask.fillna(False).astype(bool) & keep
        removed[name] += int(mask.sum())
        keep.loc[mask] = False

    drop("no_time", df["lap_time_s"].isna() | df["lap_start"].isna() | df["stint_number"].isna())
    drop("pit", df["is_pit_in"].fillna(False).astype(bool) | df["is_pit_out"].fillna(False).astype(bool))
    if race:
        drop("first_lap", df["lap_number"] == 1)
    start = df["lap_start"]
    end = start + pd.to_timedelta(df["lap_time_s"].astype(float).fillna(0), unit="s")
    rc = race_control
    neutral = (_periods(rc, ("SC_DEPLOYED",), ("SC_IN",), settings.neutral_extra_s, 1800.0)
               + _periods(rc, ("VSC_DEPLOYED",), ("VSC_ENDING",), settings.neutral_extra_s, 600.0)
               + _periods(rc, ("RED_FLAG",), (), 0.0, settings.red_flag_window_s))
    drop("neutralised", _overlaps(start, end, neutral))
    if settings.use_yellow:
        drop("yellow", _overlaps(start, end, _yellow_periods(rc)))
    drop("low_grip", _overlaps(start, end, _periods(rc, ("LOW_GRIP_ON",), ("LOW_GRIP_OFF",), 0.0, 7200.0)))
    drop("not_dry", ~df["compound"].isin(DRY))
    kept = df[keep]
    med = kept.groupby(["driver_id", "stint_number"])["lap_time_s"].transform("median")
    drop("slow", (kept["lap_time_s"] > med * (1 + settings.slow_margin)).reindex(df.index, fill_value=False))
    kept = df[keep]
    size = kept.groupby(["driver_id", "stint_number"])["lap_time_s"].transform("size")
    drop("short_stint", (size < settings.min_stint_laps).reindex(df.index, fill_value=False))
    out = df[keep].copy()
    out["lap_time_s"] = out["lap_time_s"].astype(float)
    out["lap_number"] = out["lap_number"].astype(int)
    return RepresentativeLaps(session_id, out.reset_index(drop=True), removed, total)
