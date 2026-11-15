"""Segment-type car profiles, the clipping index, and a team's segment gain-and-loss explanation
(MATHS.md 1.4, 5 and 7; DECISIONS.md D-047). Reads only through a DataView.

**Laps used:**
- **Qualifying:** each driver's laps within 101% of their best, up to the three fastest, excluding
  out-laps and in-laps.
- **Race:** the representative laps of `estimation.laps`.

**Segment times.** Each lap's time through each segment comes from its trace (`estimation.traces`).
- A driver's time for a segment is the mean over their laps.
- A team's is the mean over its drivers.
- The field reference is the median over teams.
- Gaps are team minus field, in seconds per lap. By type they are sums over the segments of that type,
  and as a fraction they are divided by the field's time in that type.
- The types add up to the team's lap gap, up to the difference between the median of sums and the sum
  of medians.

**Clipping index,** per lap and main straight: (peak speed - speed at the last point of the straight
still at full throttle with no braking) / peak speed. A car that runs out of deployable energy before the braking point loses speed at full throttle
(the 2026 "clipping"). This is evidence about behaviour, not a measurement of state of charge (MATHS.md
5). The driver value is the median over laps, the team value the mean over its drivers.
`time_loss_s` is the time lost after the peak against holding the peak speed, the sum over 5 m steps of
(1/v - 1/v_peak) x 5 m: a lap-time cost of running out of energy on that straight.

**What it cannot separate.** Car and driver: a team's profile is its two drivers'. Line, wind and
traffic: race laps keep traffic laps that the filters do not remove. 4 Hz sampling: at 300 km/h one
sample is about 20 m, so short segments are only meaningful as averages over many laps.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from f1sim.data.asof import DataView
from f1sim.errors import MissingDataError
from f1sim.estimation.laps import representative_laps
from f1sim.estimation.segments import KINDS, Segmentation
from f1sim.estimation.traces import LapTrace, lap_traces, reference_speed

QUALI_WITHIN = 1.01
QUALI_LAPS = 3


def fast_laps(laps: pd.DataFrame, within: float = QUALI_WITHIN, per_driver: int = QUALI_LAPS) -> pd.DataFrame:
    ok = laps[laps["lap_time_s"].notna() & laps["lap_start"].notna()
              & ~laps["is_pit_out"].fillna(False).astype(bool) & ~laps["is_pit_in"].fillna(False).astype(bool)]
    ok = ok.assign(lap_time_s=ok["lap_time_s"].astype(float))
    best = ok.groupby("driver_id")["lap_time_s"].transform("min")
    ok = ok[ok["lap_time_s"] <= within * best]
    return ok.sort_values(["driver_id", "lap_time_s"]).groupby("driver_id").head(per_driver)


def session_traces(view: DataView, session_id: str, laps: pd.DataFrame, lap_length_m: float, *,
                   reference: tuple[np.ndarray, np.ndarray] | None = None) -> dict[str, list[LapTrace]]:
    out = {}
    for drv, g in laps.groupby("driver_id"):
        try:
            car = view.telemetry(session_id, str(drv))
        except MissingDataError:
            continue
        traces = lap_traces(car, g, str(drv), lap_length_m, reference=reference)
        if traces:
            out[str(drv)] = traces
    return out


@dataclass(frozen=True)
class EventTraces:
    quali: dict[str, list[LapTrace]]
    race: dict[str, list[LapTrace]]
    reference: tuple[np.ndarray, np.ndarray]
    candidates: dict[str, int]          # session -> laps offered (before telemetry checks)


def event_traces(view: DataView, event_id: str, lap_length_m: float, *, race: bool = True) -> EventTraces:
    """Aligned traces of an event's fast qualifying laps and representative race laps (D-047).

    The reference speed trace is the median of the unaligned fast qualifying laps, whose reported starts
    agree with their telemetry. Every lap, qualifying and race, is then aligned to it."""
    qid = f"{event_id}:Q"
    fast = fast_laps(view.table("laps", session_id=qid))
    first = [tr for trs in session_traces(view, qid, fast, lap_length_m).values() for tr in trs]
    if len(first) < 5:
        raise MissingDataError(f"{event_id}: fewer than 5 usable qualifying laps in the telemetry")
    ref = reference_speed(first, lap_length_m)
    quali = session_traces(view, qid, fast, lap_length_m, reference=ref)
    out_race, offered = {}, {"Q": int(len(fast)), "R": 0}
    if race:
        rid = f"{event_id}:R"
        rep = representative_laps(rid, view.table("laps", session_id=rid), view.table("stints", session_id=rid),
                                  view.table("race_control", session_id=rid), race=True)
        offered["R"] = int(len(rep.laps))
        out_race = session_traces(view, rid, rep.laps, lap_length_m, reference=ref)
    return EventTraces(quali, out_race, ref, offered)


def segment_table(traces: dict[str, list[LapTrace]], seg: Segmentation, driver_team: dict[str, str]) -> pd.DataFrame:
    rows = []
    b = seg.boundaries_m
    for drv, trs in traces.items():
        for tr in trs:
            times = tr.segment_times(b)
            for s, t in zip(seg.segments, times):
                rows.append({"driver_id": drv, "team_id": driver_team.get(drv), "lap_number": tr.lap_number,
                             "segment": s.index, "kind": s.kind, "sector": s.sector, "time_s": float(t),
                             "lap_time_s": tr.lap_time_s})
    return pd.DataFrame(rows)


@dataclass(frozen=True)
class Profile:
    per_segment: pd.DataFrame       # rows team, columns segment index: mean time (s)
    field: pd.Series                # segment -> field median time
    by_kind: pd.DataFrame           # team x kind: gap to the field (s per lap)
    by_kind_frac: pd.DataFrame      # team x kind: gap / field time in that kind
    by_sector: pd.DataFrame         # team x sector: gap (s)
    lap_gap: pd.Series              # team -> sum of segment gaps (s)
    laps: pd.Series                 # team -> laps used


def team_profile(table: pd.DataFrame, seg: Segmentation) -> Profile:
    if not len(table):
        raise MissingDataError("no segment times")
    drv = table.groupby(["team_id", "driver_id", "segment"])["time_s"].mean().reset_index()
    team = drv.groupby(["team_id", "segment"])["time_s"].mean().unstack("segment")
    field = team.median(axis=0)
    gap = team - field
    kinds = pd.Series({s.index: s.kind for s in seg.segments})
    sectors = pd.Series({s.index: s.sector for s in seg.segments})
    by_kind = pd.DataFrame({k: gap.loc[:, kinds[kinds == k].index].sum(axis=1) for k in KINDS if (kinds == k).any()})
    field_kind = pd.Series({k: field[kinds[kinds == k].index].sum() for k in by_kind.columns})
    by_sector = pd.DataFrame({sct: gap.loc[:, sectors[sectors == sct].index].sum(axis=1) for sct in (1, 2, 3)})
    laps = table.drop_duplicates(["driver_id", "lap_number"]).groupby("team_id").size()
    return Profile(team, field, by_kind, by_kind / field_kind, by_sector, gap.sum(axis=1), laps)


def clipping(traces: dict[str, list[LapTrace]], seg: Segmentation, driver_team: dict[str, str]) -> pd.DataFrame:
    rows = []
    for st in seg.main_straights():
        grid = np.arange(st.start_m, st.end_m - 5.0 + 1e-9, 5.0)
        if grid.size < 4:
            continue
        for drv, trs in traces.items():
            clips, peaks, ends, losses = [], [], [], []
            for tr in trs:
                v = np.interp(grid, tr.d, tr.v)
                thr = np.interp(grid, tr.d, tr.throttle)
                brk = np.interp(grid, tr.d, tr.brake.astype(float))
                if np.median(thr) < 90:                     # not a full-throttle pass of this straight
                    continue
                # end speed: the last point still at full throttle with no braking. Reading it at the segment
                # end would mix in the start of braking, since samples are about 20 m apart at speed.
                ok = np.flatnonzero((thr >= 95) & (brk < 0.01))
                if ok.size == 0:
                    continue
                last = ok[-1]
                k = int(np.argmax(v[: last + 1]))
                peak, end = float(v[k]), float(v[last])
                clips.append(max(0.0, (peak - end) / peak))
                peaks.append(peak)
                ends.append(end)
                # time lost after the peak, against holding the peak speed to the end of full throttle
                seg_v = v[k:last + 1]
                losses.append(float(np.sum(np.maximum(0.0, 1.0 / seg_v - 1.0 / peak)) * 5.0) if seg_v.size > 1 else 0.0)
            if clips:
                rows.append({"straight": st.index, "start_m": st.start_m, "length_m": st.length_m, "driver_id": drv,
                             "team_id": driver_team.get(drv), "clip": float(np.median(clips)),
                             "v_peak_kph": float(np.median(peaks)) * 3.6, "v_end_kph": float(np.median(ends)) * 3.6,
                             "time_loss_s": float(np.median(losses)), "laps": len(clips)})
    df = pd.DataFrame(rows)
    if not len(df):
        return df
    return df.groupby(["team_id", "straight", "start_m", "length_m"], as_index=False).agg(
        clip=("clip", "mean"), v_peak_kph=("v_peak_kph", "mean"), v_end_kph=("v_end_kph", "mean"),
        time_loss_s=("time_loss_s", "mean"), laps=("laps", "sum"))


def lap_sum_check(table: pd.DataFrame) -> float:
    """Median |sum of segment times - lap time| / lap time over laps (a data-quality check)."""
    if not len(table):
        return float("nan")
    per = table.groupby(["driver_id", "lap_number"]).agg(s=("time_s", "sum"), lap=("lap_time_s", "first"))
    return float(np.median(np.abs(per["s"] - per["lap"]) / per["lap"]))
