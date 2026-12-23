"""Where a team gained and lost time at one event, segment by segment (SPEC 9.3, 9.6; DECISIONS.md D-047).

The comparison is with the field median and with the three fastest other teams of each session, in
qualifying (fast laps) and in the race (representative laps). It is broken down by segment type, by
sector and by single segment, with straight-line speeds, minimum corner speeds and the clipping index.
The text findings are generated from the numbers; nothing is written by hand.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from f1sim.data.asof import DataView
from f1sim.errors import MissingDataError
from f1sim.estimation.profiles import EventTraces, Profile, clipping, segment_table, team_profile
from f1sim.estimation.segments import KINDS, Segmentation
from f1sim.estimation.traces import LapTrace

SLOW_CORNERS = 5
TOP_SEGMENTS = 5
BOOTSTRAP = 500


@dataclass(frozen=True)
class SessionView:
    name: str                       # "qualifying" or "race"
    profile: Profile
    rivals: tuple[str, ...]
    speeds: pd.DataFrame            # team x columns (straight tops, slow-corner minima), km/h
    clipping: pd.DataFrame
    laps_used: dict[str, int]       # team -> laps
    scale_error: float              # median |distance rescaling - 1| over laps
    intervals: dict[str, dict[str, tuple[float, float]]]   # rival -> kind (or "whole lap") -> 95% interval


def _resampled(table: pd.DataFrame, n_seg: int, teams: tuple[str, ...], replicates: int, seed: int):
    """Yields each team's mean time per segment from laps resampled with replacement within each driver, so a driver
    with few laps (qualifying) gives wide intervals."""
    per_driver = {}
    for (t, d), g in table.groupby(["team_id", "driver_id"]):
        arr = g.pivot_table(index="lap_number", columns="segment", values="time_s").reindex(columns=range(n_seg))
        per_driver[(t, d)] = arr.to_numpy(dtype=float)
    rng = np.random.Generator(np.random.PCG64(np.random.SeedSequence(seed, spawn_key=(0x5E6,))))
    for _ in range(replicates):
        means = {}
        for t in teams:
            drivers = [a for (tt, _d), a in per_driver.items() if tt == t]
            means[t] = np.mean([a[rng.integers(0, a.shape[0], a.shape[0])].mean(axis=0) for a in drivers], axis=0)
        yield means


def bootstrap_gaps(table: pd.DataFrame, seg: Segmentation, team: str, rivals: tuple[str, ...], *,
                   replicates: int = BOOTSTRAP, seed: int = 0) -> dict[str, dict[str, tuple[float, float]]]:
    """95% percentile intervals of (team - rival) by segment type and over the lap."""
    kinds = np.array([s.kind for s in seg.segments])
    keys = ["whole lap"] + [k for k in KINDS if (kinds == k).any()]
    samples = {r: {k: [] for k in keys} for r in rivals}
    for means in _resampled(table, len(seg.segments), (team,) + rivals, replicates, seed):
        for r in rivals:
            diff = means[team] - means[r]
            samples[r]["whole lap"].append(float(np.nansum(diff)))
            for k in keys[1:]:
                samples[r][k].append(float(np.nansum(diff[kinds == k])))
    return {r: {k: (float(np.quantile(v, 0.025)), float(np.quantile(v, 0.975))) for k, v in d.items()}
            for r, d in samples.items()}


@dataclass(frozen=True)
class Gap:
    value: float
    low: float
    high: float


@dataclass(frozen=True)
class SegmentComparison:
    """Two teams along the lap, for the segment map. Differences are team minus rival, in seconds per lap."""
    team: str
    rival: str
    session: str                    # "qualifying" or "race"
    segmentation: Segmentation
    difference: np.ndarray          # per segment, with 95% bootstrap intervals
    low: np.ndarray
    high: np.ndarray
    total: Gap                      # over the lap
    laps: tuple[int, int]
    speed: tuple[np.ndarray, np.ndarray, np.ndarray]     # distance (m), then each team's speed (km/h)

    def table(self) -> pd.DataFrame:
        s = self.segmentation.segments
        return pd.DataFrame({"segment": [x.index for x in s], "kind": [x.kind for x in s], "sector": [x.sector for x in s],
                             "start_m": [x.start_m for x in s], "end_m": [x.end_m for x in s], "difference_s": self.difference,
                             "low_s": self.low, "high_s": self.high})


def compare_segments(session: str, traces: dict[str, list[LapTrace]], seg: Segmentation, driver_team: dict[str, str], team: str,
                     rival: str | None = None) -> SegmentComparison:
    """`team` against `rival`, or by default against the fastest other team of the session. A team is the mean of its
    drivers; a driver's speed at a point is the median of their laps."""
    times = segment_table(traces, seg, driver_team)
    prof = team_profile(times, seg)
    for t in (team, *([rival] if rival else [])):
        if t not in prof.lap_gap.index:
            raise MissingDataError(f"{t} has no usable {session} laps; there are laps of {', '.join(sorted(prof.lap_gap.index))}")
    if rival == team:
        raise MissingDataError("a team cannot be compared with itself")
    rival = rival or next(t for t in prof.lap_gap.sort_values().index if t != team)
    difference = (prof.per_segment.loc[team] - prof.per_segment.loc[rival]).reindex(range(len(seg.segments))).to_numpy(dtype=float)
    draws = np.array([m[team] - m[rival] for m in _resampled(times, len(seg.segments), (team, rival), BOOTSTRAP, 0)])
    low, high = np.quantile(draws, [0.025, 0.975], axis=0)
    total = Gap(float(difference.sum()), *(float(q) for q in np.quantile(draws.sum(axis=1), [0.025, 0.975])))
    grid = np.arange(0.0, seg.lap_length_m, 10.0)
    speed = lambda t: 3.6 * np.mean([np.median([np.interp(grid, tr.d, tr.v) for tr in trs], axis=0)  # noqa: E731
                                     for d, trs in traces.items() if driver_team.get(d) == t], axis=0)
    return SegmentComparison(team, rival, session, seg, difference, low, high, total, (int(prof.laps[team]), int(prof.laps[rival])),
                             (grid, speed(team), speed(rival)))


def _speeds(traces: dict[str, list[LapTrace]], seg: Segmentation, driver_team: dict[str, str]) -> pd.DataFrame:
    corners = sorted((s for s in seg.segments if s.kind == "corner"), key=lambda s: s.v_min_mps)[:SLOW_CORNERS]
    cols = {}
    for st in seg.main_straights():
        cols[f"top speed, straight at {st.start_m:.0f} m"] = ("max", st)
    for c in sorted(corners, key=lambda s: s.start_m):
        cols[f"min speed, corner at {c.start_m:.0f} m"] = ("min", c)
    rows = []
    for drv, trs in traces.items():
        row = {"team_id": driver_team.get(drv)}
        for name, (how, s) in cols.items():
            grid = np.arange(s.start_m, s.end_m + 1e-9, 5.0)
            vals = [(np.max if how == "max" else np.min)(np.interp(grid, tr.d, tr.v)) for tr in trs]
            row[name] = float(np.median(vals)) * 3.6
        rows.append(row)
    return pd.DataFrame(rows).groupby("team_id").mean()


def session_view(name: str, traces: dict[str, list[LapTrace]], seg: Segmentation, driver_team: dict[str, str],
                 team: str) -> SessionView:
    table = segment_table(traces, seg, driver_team)
    prof = team_profile(table, seg)
    if team not in prof.lap_gap.index:
        raise MissingDataError(f"{team} has no usable {name} laps")
    rivals = tuple(t for t in prof.lap_gap.sort_values().index if t != team)[:3]
    scale = float(np.median([abs(tr.scale - 1) for trs in traces.values() for tr in trs]))
    return SessionView(name, prof, rivals, _speeds(traces, seg, driver_team), clipping(traces, seg, driver_team),
                       prof.laps.to_dict(), scale, bootstrap_gaps(table, seg, team, rivals))


def _s(x: float) -> str:
    return f"{x:+.3f}"


def _kind_table(sv: SessionView, team: str, seg: Segmentation) -> list[str]:
    p = sv.profile
    cols = ["field median"] + list(sv.rivals)
    out = ["| Segment type | field time (s) | " + " | ".join(f"vs {c}" for c in cols) + " |",
           "|" + "---|" * (len(cols) + 2)]
    for k in [k for k in KINDS if k in p.by_kind.columns] + ["whole lap"]:
        if k == "whole lap":
            mine, others = p.lap_gap[team], {r: p.lap_gap[team] - p.lap_gap[r] for r in sv.rivals}
            field = float(p.field.sum())
        else:
            mine, others = p.by_kind.loc[team, k], {r: p.by_kind.loc[team, k] - p.by_kind.loc[r, k] for r in sv.rivals}
            field = float(sum(p.field[s.index] for s in seg.segments if s.kind == k))
        cells = [_s(mine)] + [f"{_s(others[r])} [{sv.intervals[r][k][0]:+.3f}, {sv.intervals[r][k][1]:+.3f}]"
                              for r in sv.rivals]
        out.append(f"| {k} | {field:.2f} | " + " | ".join(cells) + " |")
    return out


def _sector_table(sv: SessionView, team: str) -> list[str]:
    p = sv.profile
    out = ["| Sector | vs field median | " + " | ".join(f"vs {r}" for r in sv.rivals) + " |",
           "|" + "---|" * (len(sv.rivals) + 2)]
    for sct in (1, 2, 3):
        cells = [_s(p.by_sector.loc[team, sct])] + [_s(p.by_sector.loc[team, sct] - p.by_sector.loc[r, sct]) for r in sv.rivals]
        out.append(f"| {sct} | " + " | ".join(cells) + " |")
    return out


def _segment_tables(sv: SessionView, team: str, seg: Segmentation) -> list[str]:
    p = sv.profile
    rival = sv.rivals[0]
    diff = (p.per_segment.loc[team] - p.per_segment.loc[rival]).sort_values()
    out = []
    for title, idx in (("lost most", diff.index[::-1][:TOP_SEGMENTS]), ("gained most", diff.index[:TOP_SEGMENTS])):
        out += ["", f"Segments where {team} {title} against {rival} (difference = {team} minus {rival}, s per lap):", "",
                "| Segment | type | sector | from - to (m) | speed range (km/h) | difference |", "|---|---|---|---|---|---|"]
        for i in idx:
            s = seg.segments[int(i)]
            out.append(f"| {s.index} | {s.kind} | {s.sector} | {s.start_m:.0f} - {s.end_m:.0f} | "
                       f"{s.v_min_mps * 3.6:.0f} - {s.v_max_mps * 3.6:.0f} | {_s(diff[i])} |")
    return out


def _speed_table(sv: SessionView, team: str) -> list[str]:
    sp = sv.speeds
    teams = [team] + [r for r in sv.rivals if r in sp.index]
    out = ["| Measure | " + " | ".join(teams) + " | field median |", "|" + "---|" * (len(teams) + 2)]
    for col in sp.columns:
        out.append(f"| {col} | " + " | ".join(f"{sp.loc[t, col]:.1f}" for t in teams) + f" | {sp[col].median():.1f} |")
    return out


def _clip_table(sv: SessionView, team: str) -> list[str]:
    cl = sv.clipping
    if not len(cl):
        return ["No main straight was passed at full throttle in enough laps."]
    teams = [team] + list(sv.rivals)
    out = ["| Straight | " + " | ".join(teams) + " | field median |", "|" + "---|" * (len(teams) + 2)]
    for (st, start, length), g in cl.groupby(["straight", "start_m", "length_m"]):
        g = g.set_index("team_id")
        cells = [f"{100 * g.loc[t, 'clip']:.1f}% ({g.loc[t, 'v_peak_kph']:.0f} to {g.loc[t, 'v_end_kph']:.0f})"
                 if t in g.index else "-" for t in teams]
        out.append(f"| {start:.0f} m, {length:.0f} m long | " + " | ".join(cells) + f" | {100 * g['clip'].median():.1f}% |")
    return out


def _findings(sv: SessionView, team: str) -> list[str]:
    p = sv.profile
    r = sv.rivals[0]
    rank = list(p.lap_gap.sort_values().index).index(team) + 1
    lines = [f"- {sv.name.capitalize()}: {team} ranked {rank} of {len(p.lap_gap)} teams on summed segment times, "
             f"{_s(p.lap_gap[team])} s per lap against the field median and {_s(p.lap_gap[team] - p.lap_gap[r])} s "
             f"against {r if rank > 1 else 'the next team, ' + r}."]
    d = (p.by_kind.loc[team] - p.by_kind.loc[r]).sort_values()
    iv = sv.intervals[r]
    clear = {k: iv[k][1] < 0 or iv[k][0] > 0 for k in d.index}
    tag = lambda k: "" if clear[k] else ", interval includes zero"  # noqa: E731
    gains = [f"{k} ({_s(v)} s [{iv[k][0]:+.3f}, {iv[k][1]:+.3f}]{tag(k)})" for k, v in d.items() if v < -0.02]
    losses = [f"{k} ({_s(v)} s [{iv[k][0]:+.3f}, {iv[k][1]:+.3f}]{tag(k)})" for k, v in d[::-1].items() if v > 0.02]
    if losses:
        lines.append(f"  - Against {r}, it lost time in {'; '.join(losses)}.")
    if gains:
        lines.append(f"  - Against {r}, it gained in {'; '.join(gains)}.")
    if not gains and not losses:
        lines.append(f"  - Against {r}, no segment type differed by more than 0.02 s.")
    sec = (p.by_sector.loc[team] - p.by_sector.loc[r])
    lines.append(f"  - By sector against {r}: " + ", ".join(f"S{k} {_s(v)} s" for k, v in sec.items()) + ".")
    cl = sv.clipping
    if len(cl):
        main = cl[cl["length_m"] == cl["length_m"].max()].set_index("team_id")
        if team in main.index:
            med = main["clip"].median()
            lines.append(f"  - On the longest straight it lost {100 * main.loc[team, 'clip']:.1f}% of its peak speed before "
                         f"braking (field median {100 * med:.1f}%).")
    return lines


def explain(view: DataView, event_id: str, team: str, seg: Segmentation, traces: EventTraces) -> str:
    ev = view.table("events", event_id=event_id).iloc[0]
    sessions = []
    for name, code, trs in (("qualifying", "Q", traces.quali), ("race", "R", traces.race)):
        if not trs:
            continue
        ent = view.table("entries", session_id=f"{event_id}:{code}")
        sessions.append(session_view(name, trs, seg, dict(zip(ent["driver_id"], ent["team_id"])), team))
    if not sessions:
        raise MissingDataError(f"{event_id}: no usable telemetry")
    kinds = {k: (sum(1 for s in seg.segments if s.kind == k), sum(s.length_m for s in seg.segments if s.kind == k))
             for k in KINDS}
    nq = sum(len(v) for v in traces.quali.values())
    nr = sum(len(v) for v in traces.race.values())
    offs = [tr.offset_s for v in traces.race.values() for tr in v]
    lines = [
        f"# Where {team} gained and lost time: {ev['name']} {ev['season']}",
        "",
        f"Generated by `f1sim segments explain {event_id} --team {team}` from snapshot `{view.snapshot_id}` and the "
        f"frozen OpenF1 telemetry (DECISIONS.md D-047). Every number below comes from the data; the findings are "
        "written by the code from those numbers.",
        "",
        "## Data used",
        "",
        f"- Circuit: {seg.lap_length_m:.0f} m, {len(seg.segments)} segments "
        f"(`config/circuits/{ev['season']}/{seg.circuit_id}.yaml`), from the median trace of {seg.laps_used} fast "
        f"qualifying laps: " + ", ".join(f"{n} {k} ({m:.0f} m)" for k, (n, m) in kinds.items()) + ".",
        f"- Qualifying: {nq} of {traces.candidates['Q']} fast laps passed the telemetry checks "
        f"({len(traces.quali)} drivers). Race: {nr} of {traces.candidates['R']} representative laps "
        f"({len(traces.race)} drivers).",
    ]
    if offs:
        lines.append(f"- Race laps were aligned to the telemetry by their speed trace. The median offset from "
                     f"OpenF1's reported lap start was {np.median(offs):+.2f} s, range {min(offs):+.2f} to {max(offs):+.2f} s.")
    for sv in sessions:
        lines.append(f"- {sv.name.capitalize()}: integrated distance needed a median {100 * sv.scale_error:.2f}% "
                     f"rescaling to the official lap length. {team} used {sv.laps_used.get(team, 0)} laps.")
    lines += ["", "Times are seconds per lap, as the team's mean of its two drivers. Negative means "
              f"{team} was faster. Brackets are 95% intervals from {BOOTSTRAP} bootstrap resamples of laps within each "
              "driver. With 2 or 3 qualifying laps per driver these are rough.", "", "## Findings", ""]
    for sv in sessions:
        lines += _findings(sv, team)
    for sv in sessions:
        lines += ["", f"## {sv.name.capitalize()}", "", f"### By segment type ({team} minus the reference)", ""]
        lines += _kind_table(sv, team, seg)
        lines += ["", "### By sector", ""] + _sector_table(sv, team)
        lines += _segment_tables(sv, team, seg)
        lines += ["", "### Speeds (km/h, median over laps, team mean)", ""] + _speed_table(sv, team)
        lines += ["", "### Clipping index on the main straights",
                  "",
                  "Share of peak speed lost by the end of the straight at full throttle, with peak and end "
                  "speeds in km/h. This is evidence of energy-limited running, not a battery measurement.", ""]
        lines += _clip_table(sv, team)
    lines += [
        "", "## Limits", "",
        "- Car and driver cannot be separated: a team's profile is the mean of its two drivers.",
        "- The telemetry has about 4 samples a second, so one sample is about 20 m at 300 km/h. A short segment is "
        "meaningful only as an average over many laps; single-segment differences under about 0.02 s are within noise.",
        "- Race laps differ in fuel load, tyre age and compound, and traffic between teams; the filters remove "
        "in-laps, out-laps, neutralised laps and slow laps, not these.",
        "- Segment types come from the median qualifying trace and are a labelling choice (editable in the circuit file).",
        "- Intervals are given for the type and lap gaps against the three rivals only; single-segment differences "
        "and speeds have none yet.",
    ]
    return "\n".join(lines) + "\n"
