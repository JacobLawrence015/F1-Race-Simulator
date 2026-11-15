"""Circuit segmentation from telemetry (MATHS.md 2; DECISIONS.md D-047).

1. **Reference trace.** Each usable fast qualifying lap is resampled on a 5 m grid. The median across
   laps is taken for speed and throttle, and the share of laps braking for brake.
2. **Labels**, per grid point, in this order of precedence:
   - **corner:** within `corner_band` (10%, plus 2 m/s) of a real speed minimum, and inside its own valley:
     walking out from the minimum, speed may not fall again. Deeper corners are placed first. A minimum is
     real if its speed is at most `corner_drop` (92%) of the highest speed in the 300 m before it. This is the low-speed zone
     around an apex, and it takes in the end of braking and the first metres of traction. Flat-out kinks
     with no real speed drop stay straights.
   - **braking:** brake on in at least half the laps.
   - **straight:** throttle at least 95%.
   - The rest is partial throttle. With speed rising it is **traction**. With speed falling it is
     **braking** (lifting before a corner), or **straight** above 90% of the lap's top speed (lift and
     coast on a straight, common with 2026 energy management).
   The speed slope is taken over +-15 m. A first version labelled corners as "partial throttle, speed
   falling" only. At 4 Hz with on/off brake data, that left a sliver before each apex, which the minimum
   length then removed: 4 corners at Hungary.
3. **Tidy.** Runs of one label become segments. Segments shorter than `min_segment_m` are split between
   their two neighbours, shortest first, until none remain. Segments are then cut at the FIA sector ends,
   so no segment crosses a sector line.
4. **Main straights** are straights of at least `main_straight_m`.

Overtaking zones, Straight Mode zones and blocks (MATHS.md 2.4 and 2.5) come with Stage 5.

The result is a versioned, editable YAML file (`config/circuits/<season>/<circuit_id>.yaml`). `validate`
checks that segments are contiguous, cover the lap exactly, and each has a type and a sector.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import yaml

from f1sim.errors import ConfigError, MissingDataError
from f1sim.estimation.traces import LapTrace

KINDS = ("straight", "braking", "corner", "traction")
CIRCUITS_DIR = Path(__file__).resolve().parent.parent / "config" / "circuits"
METHOD_VERSION = 1


@dataclass(frozen=True)
class SegmentSettings:
    grid_m: float = 5.0
    full_throttle: float = 95.0
    brake_share: float = 0.5
    slope_window_m: float = 15.0
    min_segment_m: float = 40.0
    main_straight_m: float = 400.0
    corner_band: float = 0.10
    corner_band_abs_mps: float = 2.0   # added to the band, so a slow hairpin's zone is not too short to keep
    corner_drop: float = 0.92
    corner_lookback_m: float = 300.0
    lift_share_of_top: float = 0.90


@dataclass(frozen=True)
class Segment:
    index: int
    start_m: float
    end_m: float
    kind: str
    sector: int
    v_min_mps: float
    v_max_mps: float

    @property
    def length_m(self) -> float:
        return self.end_m - self.start_m


@dataclass(frozen=True)
class Segmentation:
    circuit_id: str
    event_id: str
    session_id: str
    lap_length_m: float
    sector_ends_m: tuple[float, float, float]
    segments: tuple[Segment, ...]
    laps_used: int
    settings: SegmentSettings = field(default_factory=SegmentSettings)
    version: int = 1
    method_version: int = METHOD_VERSION

    @property
    def boundaries_m(self) -> np.ndarray:
        return np.array([s.start_m for s in self.segments] + [self.segments[-1].end_m])

    def main_straights(self) -> list[Segment]:
        return [s for s in self.segments if s.kind == "straight" and s.length_m >= self.settings.main_straight_m]

    def validate(self) -> None:
        segs = self.segments
        if not segs:
            raise ConfigError(f"{self.circuit_id}: no segments")
        problems = []
        if abs(segs[0].start_m) > 1e-6 or abs(segs[-1].end_m - self.lap_length_m) > 1e-6:
            problems.append("segments do not cover the lap from 0 to its length")
        for a, b in zip(segs, segs[1:]):
            if abs(a.end_m - b.start_m) > 1e-6:
                problems.append(f"gap or overlap between segments {a.index} and {b.index}")
        for s in segs:
            if s.kind not in KINDS:
                problems.append(f"segment {s.index}: unknown type {s.kind!r}")
            if s.sector not in (1, 2, 3):
                problems.append(f"segment {s.index}: no sector")
            if s.length_m <= 0:
                problems.append(f"segment {s.index}: length {s.length_m}")
        ends = (0.0,) + tuple(self.sector_ends_m)
        tol = 0.06                       # the file stores distances to 0.1 m
        for s in segs:
            lo, hi = ends[s.sector - 1], ends[s.sector]
            if s.start_m < lo - tol or s.end_m > hi + tol:
                problems.append(f"segment {s.index} crosses a sector line")
        if [s.index for s in segs] != list(range(len(segs))):
            problems.append("segment indices are not 0..n-1 in order")
        if problems:
            raise ConfigError(f"{self.circuit_id} segmentation is invalid: " + "; ".join(problems[:5]))

    def to_dict(self) -> dict:
        s = self.settings
        return {
            "circuit_id": self.circuit_id, "version": self.version, "method_version": self.method_version,
            "built_from": {"event_id": self.event_id, "session_id": self.session_id, "laps": self.laps_used},
            "lap_length_m": self.lap_length_m, "sector_ends_m": [round(x, 1) for x in self.sector_ends_m],
            "settings": vars(s),
            "segments": [{"index": g.index, "start_m": round(g.start_m, 1), "end_m": round(g.end_m, 1), "kind": g.kind,
                          "sector": g.sector, "v_min_kph": round(g.v_min_mps * 3.6, 1),
                          "v_max_kph": round(g.v_max_mps * 3.6, 1)} for g in self.segments],
        }

    @classmethod
    def from_dict(cls, d: dict) -> Segmentation:
        segs = tuple(Segment(int(g["index"]), float(g["start_m"]), float(g["end_m"]), str(g["kind"]), int(g["sector"]),
                             float(g["v_min_kph"]) / 3.6, float(g["v_max_kph"]) / 3.6) for g in d["segments"])
        out = cls(str(d["circuit_id"]), str(d["built_from"]["event_id"]), str(d["built_from"]["session_id"]),
                  float(d["lap_length_m"]), tuple(float(x) for x in d["sector_ends_m"]), segs,
                  int(d["built_from"]["laps"]), SegmentSettings(**d["settings"]), int(d["version"]),
                  int(d["method_version"]))
        out.validate()
        return out


def sector_ends_from_timing(traces: list[LapTrace], sector_times: dict[tuple[str, int], tuple[float, float]],
                            lap_length_m: float) -> tuple[float, float, float] | None:
    """Sector ends when the FIA map gives no sector lengths: the median distance at which fast laps reached
    their timed sector 1 and sector 2 times (`sector_times[(driver, lap)] = (s1_s, s2_s)`)."""
    s1, s2 = [], []
    for tr in traces:
        st = sector_times.get((tr.driver_id, tr.lap_number))
        if st is None or not all(np.isfinite(st)):
            continue
        d1, d2 = np.interp([st[0], st[0] + st[1]], tr.t, tr.d)
        s1.append(d1)
        s2.append(d2)
    if len(s1) < 3:
        return None
    return round(float(np.median(s1)), 1), round(float(np.median(s2)), 1), float(lap_length_m)


def circuit_path(season: int, circuit_id: str, root: Path | None = None) -> Path:
    return Path(root or CIRCUITS_DIR) / str(season) / f"{circuit_id}.yaml"


def save(seg: Segmentation, season: int, root: Path | None = None) -> Path:
    seg.validate()
    path = circuit_path(season, seg.circuit_id, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    header = (f"# Circuit segments for {seg.circuit_id} ({season}). Generated by `f1sim segments build` from the\n"
              f"# telemetry of {seg.session_id} ({seg.laps_used} fast laps), method version {seg.method_version}.\n"
              "# Editable: change kinds or boundaries by hand, raise `version`, keep segments contiguous and inside\n"
              "# their sector. `f1sim segments build --check` validates the file.\n")
    path.write_text(header + yaml.safe_dump(seg.to_dict(), sort_keys=False, width=120), encoding="utf-8", newline="\n")
    return path


def load(season: int, circuit_id: str, root: Path | None = None) -> Segmentation:
    path = circuit_path(season, circuit_id, root)
    if not path.exists():
        raise MissingDataError(f"no segment file {path}; run `f1sim segments build <event_id>`")
    return Segmentation.from_dict(yaml.safe_load(path.read_text(encoding="utf-8")))


def reference_trace(traces: list[LapTrace], lap_length_m: float, grid_m: float = 5.0) -> dict[str, np.ndarray]:
    if not traces:
        raise MissingDataError("no usable laps for a reference trace")
    grid = np.arange(0.0, lap_length_m + 1e-9, grid_m)
    if grid[-1] < lap_length_m:
        grid = np.append(grid, lap_length_m)
    stack = [tr.on_grid(grid) for tr in traces]
    return {"grid": grid,
            "v": np.median([s["v"] for s in stack], axis=0),
            "throttle": np.median([s["throttle"] for s in stack], axis=0),
            "brake": np.mean([s["brake"] > 0.5 for s in stack], axis=0)}


def corner_zones(v: np.ndarray, settings: SegmentSettings = SegmentSettings()) -> np.ndarray:
    """Zone id per grid point: k > 0 within `corner_band` of the k-th real local speed minimum, else 0.

    Each corner keeps its own id, so two apexes close together stay two corners."""
    n = v.size
    look = max(1, int(round(settings.corner_lookback_m / settings.grid_m)))
    zone = np.zeros(n, dtype=np.int64)
    loop = np.concatenate([v[-look:], v, v[:look]])            # the lap is a loop
    minima = []
    for i in range(n):
        j = i + look
        if loop[j] <= loop[j - 1] and loop[j] < loop[j + 1] and loop[j] <= settings.corner_drop * loop[j - look:j].max():
            minima.append(i)
    noise = 0.5                                                 # m/s allowed against monotonicity
    # deepest corners first; each zone stays in its own valley: walking out from the minimum, speed may not
    # fall again (beyond noise), so a fast corner's band cannot spill into a slower neighbour
    for k, i in enumerate(sorted(minima, key=lambda m: v[m]), start=1):
        if zone[i]:
            continue
        limit = v[i] * (1 + settings.corner_band) + settings.corner_band_abs_mps
        a = i
        while a > 0 and v[a - 1] <= limit and zone[a - 1] == 0 and v[a - 1] >= v[a] - noise:
            a -= 1
        b = i
        while b < n - 1 and v[b + 1] <= limit and zone[b + 1] == 0 and v[b + 1] >= v[b] - noise:
            b += 1
        zone[a:b + 1] = k
    return zone


def label(ref: dict[str, np.ndarray], settings: SegmentSettings = SegmentSettings()) -> np.ndarray:
    v, thr, brk = ref["v"], ref["throttle"], ref["brake"]
    k = max(1, int(round(settings.slope_window_m / settings.grid_m)))
    padded = np.concatenate([v[-k:], v, v[:k]])                # the lap is a loop
    slope = (padded[2 * k:] - padded[:-2 * k]) / (2 * k * settings.grid_m)
    falling = np.where(v >= settings.lift_share_of_top * v.max(), "straight", "braking")
    zones = corner_zones(v, settings)
    kinds = np.where(zones > 0, "corner",
                     np.where(brk >= settings.brake_share, "braking",
                              np.where(thr >= settings.full_throttle, "straight",
                                       np.where(slope > 0, "traction", falling)))).astype(object)
    # tag each corner with its zone, so neighbouring corners are never joined ("corner#3")
    for i in np.flatnonzero(zones > 0):
        kinds[i] = f"corner#{zones[i]}"
    return kinds


def _runs(kinds: np.ndarray, grid: np.ndarray) -> list[list]:
    """[kind, start_m, end_m] runs; a grid point covers up to the next grid point."""
    edges = np.append(grid, grid[-1])
    runs, start = [], 0
    for i in range(1, len(kinds) + 1):
        if i == len(kinds) or kinds[i] != kinds[start]:
            runs.append([kinds[start], float(grid[start]), float(edges[i]) if i < len(kinds) else float(grid[-1])])
            start = i
    return [r for r in runs if r[2] > r[1]]


def _merge_short(runs: list[list], min_m: float, grid_m: float = 5.0) -> list[list]:
    """Remove runs shorter than `min_m`, shortest first, by splitting each between its two neighbours at
    the nearest grid point to its midpoint. Giving the whole run to the longer neighbour instead lets one
    growing segment swallow a whole sequence of short ones (an "esses" becomes one 500 m corner)."""
    runs = [list(r) for r in runs]
    while len(runs) > 1:
        lengths = [r[2] - r[1] for r in runs]
        i = int(np.argmin(lengths))
        if lengths[i] >= min_m:
            break
        if i == 0:
            runs[1][1] = runs[0][1]
        elif i == len(runs) - 1:
            runs[i - 1][2] = runs[i][2]
        else:
            a, b = runs[i][1], runs[i][2]
            mid = a + round((b - a) / 2 / grid_m) * grid_m
            runs[i - 1][2] = mid
            runs[i + 1][1] = mid
        del runs[i]
        merged = [runs[0]]                                       # join neighbours that now share a kind
        for r in runs[1:]:
            if r[0] == merged[-1][0]:
                merged[-1][2] = r[2]
            else:
                merged.append(r)
        runs = merged
    return runs


def segment_circuit(traces: list[LapTrace], *, circuit_id: str, event_id: str, session_id: str,
                    lap_length_m: float, sector_ends_m: tuple[float, float, float],
                    settings: SegmentSettings = SegmentSettings()) -> Segmentation:
    ref = reference_trace(traces, lap_length_m, settings.grid_m)
    runs = _merge_short(_runs(label(ref, settings), ref["grid"]), settings.min_segment_m, settings.grid_m)
    cuts = [float(x) for x in sector_ends_m[:2]]
    pieces = []
    for kind, a, b in runs:
        edges = [a] + [c for c in cuts if a < c < b] + [b]
        pieces += [(kind, lo, hi) for lo, hi in zip(edges, edges[1:])]
    ends = (0.0,) + tuple(float(x) for x in sector_ends_m)
    segs = []
    pieces = [(kind.split("#")[0], a, b) for kind, a, b in pieces]
    for i, (kind, a, b) in enumerate(pieces):
        mid = 0.5 * (a + b)
        sector = 1 if mid < ends[1] else 2 if mid < ends[2] else 3
        mask = (ref["grid"] >= a) & (ref["grid"] <= b)
        vv = ref["v"][mask] if mask.any() else ref["v"][[int(np.argmin(np.abs(ref["grid"] - mid)))]]
        segs.append(Segment(i, a, b, kind, sector, float(vv.min()), float(vv.max())))
    out = Segmentation(circuit_id, event_id, session_id, float(lap_length_m), tuple(float(x) for x in sector_ends_m),
                       tuple(segs), len(traces), settings)
    out.validate()
    return out
