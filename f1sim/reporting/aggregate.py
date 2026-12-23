"""The aggregate report of an experiment: `f1sim report` (brief 14; DECISIONS.md D-058).

Everything comes from the stored tables, so an experiment made by an older engine can still be reported. Every
estimate has its interval (reporting.stats). Best and worst outcomes are given with how often they came.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from f1sim.config.layers import LayeredParameters
from f1sim.experiments import storage
from f1sim.reporting.header import experiment_header, num, pct, race_clock, table
from f1sim.reporting.race import CAUSES, causes_of
from f1sim.reporting.stats import DriverStats, Estimate, driver_stats, mean_interval, team_stats, team_table, wilson

TABLES = ("classification", "entries", "events", "stints", "attribution")   # the lap table is not needed
_KINDS = (("SC_START", "Safety Car"), ("VSC_START", "Virtual Safety Car"), ("RED_FLAG", "Red flag"), ("RAIN_START", "Rain starting"),
          ("LOW_GRIP_ON", "Low Grip Conditions"))


def load(folder: Path) -> tuple[dict[str, Any], dict[str, pd.DataFrame]]:
    m = storage.read_manifest(folder)
    return m, {t: storage.read_table(folder, t) for t in TABLES if t in m["tables"]}


def models_incidents(names) -> bool:
    return any(str(n).startswith("incident.") for n in names)


def _clock(e: Estimate) -> str:
    if math.isnan(e.value):
        return "–"
    return race_clock(e.value) + ("" if math.isnan(e.low) else f" [{race_clock(e.low)}, {race_clock(e.high)}]")


def _share_of(value: float, values: np.ndarray, confidence: float, unit: str) -> str:
    if math.isnan(value):
        return "–"
    return f"{unit}{value:g} ({pct(wilson(int((values == value).sum()), values.size, confidence))} of simulations)"


def _outcomes(frames, primary: list[DriverStats], team_id: str, confidence: float, incidents: bool) -> list[str]:
    c, entries = frames["classification"], frames["entries"]
    t, per_sim = team_stats(c, entries, team_id, confidence), team_table(c, entries, team_id)
    pts = per_sim["points"].to_numpy(dtype=float)
    pos = {d.car_index: c.loc[c["car_index"] == d.car_index, "position"].astype("Float64").to_numpy(dtype=float, na_value=np.nan) for d in primary}
    rows = [
        ["Average finishing position"] + [num(d.mean_position) for d in primary] + [""],
        ["Median finishing position"] + [num(d.median_position, 0) for d in primary] + [""],
        ["Best finish"] + [_share_of(d.best_position, pos[d.car_index], confidence, "P") for d in primary] + [""],
        ["Worst classified finish"] + [_share_of(d.worst_position, pos[d.car_index], confidence, "P") for d in primary] + [""],
        ["Win"] + [pct(d.p_win) for d in primary] + [pct(t.p_win) + " either car"],
        ["Podium"] + [pct(d.p_podium) for d in primary] + [pct(t.p_any_podium) + " either car"],
        ["Points"] + [pct(d.p_points) for d in primary] + [pct(t.p_both_points) + " both cars"],
        ["Retired or did not start"] + ([pct(d.p_retired) for d in primary] + [pct(t.p_any_retired) + " either car"] if incidents
                                        else ["not modelled" for _ in primary] + ["not modelled"]),
        ["Classified"] + [pct(wilson(d.n_classified, d.n, confidence)) for d in primary] + [pct(t.p_both_classified) + " both cars"],
        ["Expected points"] + [num(d.expected_points) for d in primary] + [num(t.constructors_points)],
        ["Points, 10th percentile"] + [num(d.points_p10, 0) for d in primary] + [num(t.points_p10, 0)],
        ["Points, median and 90th percentile"] + ["" for _ in primary] + [f"{num(t.median_points, 0)} and {num(t.points_p90, 0)}"],
        ["Best and worst points"] + ["" for _ in primary] + [f"{_share_of(t.best_points, pts, confidence, '')}; "
                                                            f"{_share_of(t.worst_points, pts, confidence, '')}"],
        ["Race time, on the lead lap"] + [f"{_clock(d.race_time_s)}, n = {d.race_time_s.n:,}" for d in primary] + [""],
    ]
    heads = ["Outcome"] + [f"{d.driver_code} ({d.driver_id})" for d in primary] + [f"{team_id} together"]
    return ["## Outcomes", ""] + table(heads, rows) + [
        "Positions are averaged over the races in which the car was classified.", ""]


def _positions(frames, primary: list[DriverStats], confidence: float) -> list[str]:
    c = frames["classification"]
    n = primary[0].n
    pos = {d.car_index: c.loc[c["car_index"] == d.car_index, "position"] for d in primary}
    last = int(max(p.max() for p in pos.values() if p.notna().any())) if any(p.notna().any() for p in pos.values()) else 0
    rows = [[f"P{k}"] + [pct(wilson(int((pos[d.car_index] == k).sum()), n, confidence)) for d in primary] for k in range(1, last + 1)]
    rows.append(["Not classified"] + [pct(d.p_not_classified) for d in primary])
    return ["## Finishing positions", ""] + table(["Position"] + [d.driver_code for d in primary], rows)


def _races(frames, n: int, confidence: float, incidents: bool) -> list[str]:
    ev, c = frames.get("events"), frames["classification"]
    lines = ["## The races", ""]
    if ev is None:
        return lines + ["No event table was stored.", ""]
    rows = []
    for kind, label in _KINDS:
        sims = ev.loc[ev["kind"] == kind, "sim"]
        if len(sims):
            rows.append([label, pct(wilson(int(sims.nunique()), n, confidence)), f"{len(sims) / n:.2f}"])
    if incidents:
        out = c["finish_status"].isin(["RETIRED", "DNS"]).groupby(c["sim"]).sum().to_numpy(dtype=float)
        rows.append(["A car retiring or not starting", pct(wilson(int((out > 0).sum()), n, confidence)), num(mean_interval(out, confidence))])
    passes = ev[ev["kind"] == "OVERTAKE"].groupby("sim").size().reindex(range(n), fill_value=0).to_numpy(dtype=float)
    rows.append(["Passes on track", "", num(mean_interval(passes, confidence), 1)])
    lines += table(["Event", "Share of races", "Per race"], rows)
    return lines if incidents else lines + ["Retirements and Safety Cars are not modelled in this experiment.", ""]


def _strategies(frames, primary: list[DriverStats], confidence: float) -> list[str]:
    st, ev = frames.get("stints"), frames.get("events")
    if st is None or ev is None:
        return []
    c = frames["classification"]
    changes = ev[ev["kind"].isin(["PIT_STOP", "TYRE_CHANGE"])]
    rows = []
    for d in primary:
        ran = set(c.loc[(c["car_index"] == d.car_index) & c["finish_status"].isin(["FINISHED", "LAPPED"]), "sim"])
        if not ran:
            continue
        first = st[(st["car_index"] == d.car_index) & (st["stint_number"] == 1) & st["sim"].isin(ran)]
        seq = dict(zip(first["sim"], first["compound"]))
        laps: dict[int, list[int]] = {s: [] for s in seq}
        for e in changes[(changes["car_index"] == d.car_index).fillna(False) & changes["sim"].isin(ran)].sort_values(["sim", "sequence"]).itertuples():
            after = str(e.detail).split("->")[1].split(" ")[0]             # MEDIUM->HARD, or HARD->HARD under the red flag
            seq[e.sim] += f" to {after}" if e.kind == "PIT_STOP" else f", {after} at a red flag"
            if e.kind == "PIT_STOP":
                laps[e.sim].append(int(e.lap))
        for plan, count in pd.Series(seq).value_counts().head(5).items():
            at = np.array([laps[s] for s in seq if seq[s] == plan], dtype=float)
            stops = [f"lap {mid:.0f} ({lo:.0f}–{hi:.0f})" for lo, mid, hi in np.quantile(at, [0.1, 0.5, 0.9], axis=0).T] if at.size else []
            rows.append([d.driver_code, plan, pct(wilson(int(count), len(ran), confidence)), ", ".join(stops) or "–"])
    return ["## Strategies as run", ""] + table(["Driver", "Tyres", "Share of races finished", "Stops: median lap (10th to 90th percentile)"], rows) + [
        "Races the car finished, the five commonest sequences.", ""]


def _time(frames, primary: list[DriverStats], confidence: float) -> list[str]:
    a = frames.get("attribution")
    if a is None or not len(a):
        return []
    c = frames["classification"]
    done = c[c["finish_status"].isin(["FINISHED", "LAPPED"])][["sim", "car_index"]]
    a = a.merge(done, on=["sim", "car_index"])
    per = causes_of(a).groupby([a["car_index"], a["sim"]]).sum()
    rows = []
    for cause in per.columns:
        x = [per.loc[d.car_index, cause].to_numpy(dtype=float) if d.car_index in per.index else np.zeros(0) for d in primary]
        if any(np.any(v != 0) for v in x):
            rows.append([CAUSES[cause][0]] + [num(mean_interval(v, confidence), 1) for v in x])
    return ["## Where the time goes", "", "Seconds per race against the circuit's reference lap, averaged over the races each car finished."
            " Positive is time lost.", ""] + table(["Cause"] + [d.driver_code for d in primary], rows)


def _grid(frames, drivers: list[DriverStats], primary_ids) -> list[str]:
    grid = dict(zip(frames["entries"]["car_index"].tolist(), frames["entries"]["grid_position"].tolist()))
    ranked = sorted(drivers, key=lambda d: (-d.expected_points.value, d.mean_position.value, d.car_id))
    rows = []
    for d in ranked:
        name = f"**{d.driver_code}**" if d.driver_id in primary_ids else d.driver_code
        rows.append([name, d.team_id, grid[d.car_index], num(d.mean_position), pct(d.p_win), pct(d.p_podium), pct(d.p_points),
                     pct(d.p_not_classified), num(d.expected_points)])
    return ["## Full grid, by expected points", ""] + table(
        ["Driver", "Team", "Grid", "Average position", "Win", "Podium", "Points", "Not classified", "Expected points"], rows)


def value_text(value: object, limit: int = 60) -> str:
    text = "[" + ", ".join(value_text(v) for v in value) + "]" if isinstance(value, tuple) else f"{value:g}" if isinstance(value, float) else str(value)
    return text if len(text) <= limit else text[:limit - 1] + "…"


def _overrides(folder: Path) -> list[str]:
    layers = LayeredParameters.from_dict(storage.read_inputs(folder)["layers"])
    diffs = layers.resolve().diff(layers.baseline())
    lines = ["## What was changed from the model's values", ""]
    if not diffs:
        return lines + ["Nothing.", ""]
    rows = [[f"`{d.name}`", value_text(d.baseline.value) if d.baseline else "–", value_text(d.current.value) if d.current else "–",
             d.current.source if d.current else "–"] for d in diffs]
    return lines + table(["Parameter", "Model", "This experiment", "Source"], rows[:40]) + (
        [f"{len(rows) - 40} more are in the experiment's `params` table.", ""] if len(rows) > 40 else [])


def render_aggregate(folder: Path, confidence: float) -> str:
    m, frames = load(folder)
    names = storage.read_table(folder, "params")["name"]
    incidents = models_incidents(names)
    drivers = driver_stats(frames["classification"], frames["entries"], confidence)
    by_id = {d.driver_id: d for d in drivers}
    primary = [by_id[d] for d in m["primary"]["driver_ids"]]
    lines = [f"# Race report: {m['event_name']}", "", *experiment_header(m), ""]
    lines += [f"Brackets are {confidence:.0%} intervals for the number of simulations: how far a figure could move with other random "
              "numbers. They do not cover what the model leaves out or gets wrong; `docs/MODEL_PERFORMANCE.md` shows how it does on "
              "real races.", ""]
    lines += _outcomes(frames, primary, m["primary"]["team_id"], confidence, incidents) + _positions(frames, primary, confidence)
    lines += _races(frames, m["n_simulations"], confidence, incidents) + _strategies(frames, primary, confidence)
    lines += _time(frames, primary, confidence) + _grid(frames, drivers, m["primary"]["driver_ids"]) + _overrides(folder)
    return "\n".join(lines)
