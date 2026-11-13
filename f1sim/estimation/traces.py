"""Lap traces from telemetry (MATHS.md 1.4 and 2; DECISIONS.md D-047). numpy and pandas only.

**From samples to a lap.** A driver's car data, about one sample every 0.24 s, is integrated over time
(trapezoid rule) to give cumulative distance for the whole session. A lap is the stretch of samples
between its start and start + `lap_time_s`. Its distance is rescaled so the lap equals the official
length from the FIA circuit map. Integrated distance runs about 0.3% to 1% short, from the speed sensor
and the line driven.

**Alignment.** OpenF1's lap start times (`laps.lap_start`) drift against its own car-data clock during a
race. At Hungary, Leclerc's windows were off by more than a lap by lap 19, while the start times stayed
consistent with the lap times. So each lap is placed by its shape:
- offsets around the reported start are searched, starting from the previous lap's offset, because the
  drift is slow;
- each candidate window is mapped to distance and its speed compared with a reference speed trace (the
  median of fast qualifying laps);
- the best Pearson correlation wins, coarse steps first and then fine ones;
- a lap below `min_correlation` is dropped.

Qualifying laps align with offsets near 0; they are aligned the same way for consistency.

**Stale telemetry.** Sometimes the feed holds old values: samples keep arriving but the speed repeats. In
the 2026 Hungary race this happened for every driver from about lap 7, with 80% of samples repeated and
64 of 70 laps affected. Normal laps repeat 5% to 25% of values, at constant speed. A lap with more than
`max_repeat_share` repeated speed values is not usable.

**Unusable laps.** A lap is also not usable if its rescaling is off by more than `max_scale_error`, or if
a gap between samples exceeds `max_gap_s`. OpenF1 drops samples now and then: at Hungary the median lap's
largest gap is 1.06 s, and 99% are under 1.6 s. At 80 m/s a 2 s gap is 160 m of linear interpolation,
acceptable for segment times averaged over laps but not for a single lap.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class TraceSettings:
    max_scale_error: float = 0.03
    max_gap_s: float = 2.0
    max_repeat_share: float = 0.40
    min_correlation: float = 0.90
    search_s: float = 5.0            # +- around the previous lap's offset; in clean sessions offsets move < 1.5 s
    first_search_s: float = 25.0     # +- for the first lap; wider would risk locking onto a neighbouring lap
    coarse_step_s: float = 0.5
    fine_step_s: float = 0.04
    grid_m: float = 10.0             # alignment grid


@dataclass(frozen=True)
class LapTrace:
    driver_id: str
    lap_number: int
    lap_time_s: float
    t: np.ndarray          # s from the (aligned) lap start, 0 .. lap_time_s
    d: np.ndarray          # m, scaled so that d[-1] = lap length
    v: np.ndarray          # m/s
    throttle: np.ndarray   # 0 - 100
    brake: np.ndarray      # bool
    scale: float           # official length / integrated length
    offset_s: float = 0.0  # alignment offset added to the reported lap start
    correlation: float = float("nan")

    def time_at(self, distance_m: np.ndarray) -> np.ndarray:
        """Time from the lap start at which the car passed each distance (monotone interpolation)."""
        return np.interp(np.asarray(distance_m, dtype=float), self.d, self.t)

    def segment_times(self, boundaries_m: np.ndarray) -> np.ndarray:
        """Times between consecutive boundaries (the first 0, the last the lap length)."""
        return np.diff(self.time_at(boundaries_m))

    def on_grid(self, grid_m: np.ndarray) -> dict[str, np.ndarray]:
        return {"v": np.interp(grid_m, self.d, self.v), "throttle": np.interp(grid_m, self.d, self.throttle),
                "brake": np.interp(grid_m, self.d, self.brake.astype(float))}


@dataclass(frozen=True)
class DriverTelemetry:
    """One driver's session telemetry as arrays, times in seconds from the first sample."""

    t0: pd.Timestamp
    t: np.ndarray
    v: np.ndarray
    throttle: np.ndarray
    brake: np.ndarray
    cum: np.ndarray        # cumulative integrated distance, m

    @classmethod
    def from_frame(cls, car: pd.DataFrame) -> DriverTelemetry:
        t0 = car["time"].iloc[0]
        t = (car["time"] - t0).dt.total_seconds().to_numpy(dtype=float)
        v = car["speed_mps"].to_numpy(dtype=float)
        cum = np.concatenate([[0.0], np.cumsum(0.5 * (v[1:] + v[:-1]) * np.diff(t))])
        return cls(t0, t, v, car["throttle"].to_numpy(dtype=float), car["brake"].to_numpy(dtype=bool), cum)

    def seconds(self, moment: pd.Timestamp) -> float:
        return float((moment - self.t0).total_seconds())


def speed_profile(tel: DriverTelemetry, start_s: float, lap_time_s: float, grid_m: np.ndarray,
                  lap_length_m: float) -> np.ndarray | None:
    """Speed on a distance grid for the window [start, start + lap time], distance rescaled to the lap."""
    if start_s < tel.t[0] or start_s + lap_time_s > tel.t[-1]:
        return None
    c0, c1 = np.interp([start_s, start_s + lap_time_s], tel.t, tel.cum)
    if c1 <= c0:
        return None
    k = (c1 - c0) / lap_length_m
    times = np.interp(c0 + grid_m * k, tel.cum, tel.t)
    return np.interp(times, tel.t, tel.v)


def _corr(a: np.ndarray, b: np.ndarray) -> float:
    a, b = a - a.mean(), b - b.mean()
    den = float(np.sqrt((a * a).sum() * (b * b).sum()))
    return float((a * b).sum() / den) if den > 0 else float("nan")


def align(tel: DriverTelemetry, start_s: float, lap_time_s: float, ref_grid: np.ndarray, ref_v: np.ndarray,
          lap_length_m: float, *, guess: float, search: float, settings: TraceSettings) -> tuple[float, float]:
    """(offset in s, correlation) that best matches the window's speed trace to the reference."""
    def score(off: float) -> float:
        prof = speed_profile(tel, start_s + off, lap_time_s, ref_grid, lap_length_m)
        return -2.0 if prof is None else _corr(prof, ref_v)

    coarse = np.arange(guess - search, guess + search + 1e-9, settings.coarse_step_s)
    scores = np.array([score(o) for o in coarse])
    if not np.isfinite(scores).any():
        return guess, float("nan")
    best = float(coarse[int(np.nanargmax(scores))])
    fine = np.arange(best - settings.coarse_step_s, best + settings.coarse_step_s + 1e-9, settings.fine_step_s)
    fs = np.array([score(o) for o in fine])
    i = int(np.nanargmax(fs))
    return float(fine[i]), float(fs[i])


def lap_trace(tel: DriverTelemetry, driver_id: str, lap_number: int, start_s: float, lap_time_s: float,
              lap_length_m: float, settings: TraceSettings = TraceSettings(), *, offset_s: float = 0.0,
              correlation: float = float("nan")) -> LapTrace | None:
    """One lap from the window [start, start + lap time] of a driver's telemetry. None if unusable."""
    if not np.isfinite(lap_time_s) or lap_time_s <= 0 or start_s < tel.t[0] or start_s + lap_time_s > tel.t[-1]:
        return None
    end_s = start_s + lap_time_s
    inside = (tel.t > start_s) & (tel.t < end_s)
    if inside.sum() < 10:
        return None
    ts = tel.t[inside]
    t = np.concatenate([[0.0], ts - start_s, [lap_time_s]])
    if np.max(np.diff(t)) > settings.max_gap_s:
        return None
    if float(np.mean(np.diff(tel.v[inside]) == 0)) > settings.max_repeat_share:
        return None
    v = np.concatenate([[np.interp(start_s, tel.t, tel.v)], tel.v[inside], [np.interp(end_s, tel.t, tel.v)]])
    th = np.concatenate([[np.interp(start_s, tel.t, tel.throttle)], tel.throttle[inside],
                         [np.interp(end_s, tel.t, tel.throttle)]])
    i0 = max(0, int(np.searchsorted(tel.t, start_s)) - 1)
    i1 = min(tel.t.size - 1, int(np.searchsorted(tel.t, end_s)))
    br = np.concatenate([[tel.brake[i0]], tel.brake[inside], [tel.brake[i1]]])
    d = np.concatenate([[0.0], np.cumsum(0.5 * (v[1:] + v[:-1]) * np.diff(t))])
    if d[-1] <= 0:
        return None
    scale = lap_length_m / d[-1]
    if abs(scale - 1.0) > settings.max_scale_error:
        return None
    d = np.maximum.accumulate(d * scale + np.arange(d.size) * 1e-9)   # strictly increasing for interpolation
    return LapTrace(driver_id, int(lap_number), float(lap_time_s), t, d, v, th, br, float(scale), offset_s, correlation)


def reference_speed(traces: list[LapTrace], lap_length_m: float, grid_m: float = 10.0) -> tuple[np.ndarray, np.ndarray]:
    grid = np.arange(0.0, lap_length_m, grid_m)
    return grid, np.median([np.interp(grid, tr.d, tr.v) for tr in traces], axis=0)


def lap_traces(car: pd.DataFrame, laps: pd.DataFrame, driver_id: str, lap_length_m: float,
               settings: TraceSettings = TraceSettings(), *,
               reference: tuple[np.ndarray, np.ndarray] | None = None) -> list[LapTrace]:
    """Traces of the given laps (columns lap_number, lap_start, lap_time_s) of one driver; unusable laps are
    skipped. With a `reference` (grid, speed), each lap is aligned to it first."""
    tel = DriverTelemetry.from_frame(car)
    out, guess, search = [], 0.0, settings.first_search_s
    for lap in laps.sort_values("lap_number").itertuples(index=False):
        T = float(lap.lap_time_s)
        if not np.isfinite(T) or pd.isna(lap.lap_start):
            continue
        start = tel.seconds(lap.lap_start)
        off, corr = 0.0, float("nan")
        if reference is not None:
            inside = (tel.t > start) & (tel.t < start + T)
            if inside.sum() > 10 and float(np.mean(np.diff(tel.v[inside]) == 0)) > settings.max_repeat_share:
                continue                                  # stale samples: alignment would only mislead
            off, corr = align(tel, start, T, reference[0], reference[1], lap_length_m, guess=guess, search=search,
                              settings=settings)
            if not np.isfinite(corr) or corr < settings.min_correlation:
                continue
            guess, search = off, settings.search_s
        tr = lap_trace(tel, driver_id, int(lap.lap_number), start + off, T, lap_length_m, settings,
                       offset_s=off, correlation=corr)
        if tr is not None:
            out.append(tr)
    return out
