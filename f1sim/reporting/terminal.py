"""Terminal summary of an experiment (brief section 14); `f1sim report` gives the full report.

The header always shows: event, data snapshot, regulation versions, seed, scenario, simulation count,
the share of parameters that are estimated or assumed, and the synthetic-data banner when it applies.
"""
from __future__ import annotations

import math

from f1sim.demo import BANNER
from f1sim.experiments.experiment import ExperimentResult
from f1sim.models.template import RaceTemplate
from f1sim.reporting.aggregate import models_incidents
from f1sim.reporting.stats import DriverStats, Estimate, driver_stats, team_stats

NOT_MODELLED = "not modelled here"


def _pct(e: Estimate) -> str:
    return f"{100 * e.value:5.1f}% [{100 * e.low:.1f}, {100 * e.high:.1f}]"


def _num(e: Estimate, digits: int = 2) -> str:
    if math.isnan(e.value):
        return "n/a"
    if math.isnan(e.low):
        return f"{e.value:.{digits}f}"
    return f"{e.value:.{digits}f} [{e.low:.{digits}f}, {e.high:.{digits}f}]"


def _pos(x: float) -> str:
    return "n/a" if math.isnan(x) else f"{x:.0f}"


def render_summary(result: ExperimentResult, template: RaceTemplate, confidence: float) -> str:
    m, frames = result.manifest, result.frames
    entries = frames["entries"]
    classification = frames["classification"]
    drivers = driver_stats(classification, entries, confidence)
    team = team_stats(classification, entries, template.primary_team_id, confidence)
    by_driver = {d.driver_id: d for d in drivers}
    primary = [by_driver[d] for d in template.primary_driver_ids]
    incidents = models_incidents(frames["params"]["name"])
    counts = m["param_status_counts"]
    n_params = m["n_params"]
    shares = ", ".join(f"{k} {v} ({100 * v / n_params:.0f}%)" for k, v in counts.items() if v)
    regs = ", ".join(f"{s} Iss {i:02d}" for s, i in sorted(m["regulation_versions"].items()))
    t = m["timings_s"]
    per_race_ms = 1000 * t["simulate"] / m["n_simulations"]
    integ = m["integrity"]
    width = 100
    lines: list[str] = []
    if m["synthetic"]:
        lines += ["=" * width, f"  {BANNER}", "=" * width]
    lines += [
        f"Event        {m['event_id']}  {m['event_name']}  ({template.n_laps} laps)",
        f"Data         {m['data_snapshot_id']}   grid: {m['grid_kind']}",
        f"Regulations  {regs}  (in force {template.race_start:%Y-%m-%d})",
        f"Seed         {m['master_seed']}   simulations: {m['n_simulations']}   "
        f"parameter uncertainty sampled: {'yes' if m['sample_parameter_uncertainty'] else 'no'}",
        f"Scenario     {m['scenario']}",
        f"Parameters   {n_params}: {shares}",
        f"             estimated or assumed: {100 * m['share_params_estimated_or_assumed']:.0f}%",
        f"Integrity    {integ['races'] - integ['races_with_failures']}/{integ['races']} races passed every check"
        + (f"  ({integ['failed_checks']} failed checks)" if integ["failed_checks"] else ""),
        f"Run time     simulate {t['simulate']:.2f} s ({per_race_ms:.2f} ms per race, {m['workers']} worker(s))"
        + f" · tabulate {t['tabulate']:.2f} s" + (f" · store {t['store']:.2f} s" if "store" in t else ""),
        f"Experiment   {m['experiment_id']}" + (f"\n             saved to {result.path}" if result.path else "  (not stored)"),
        f"Code         {m['code_version']}" + (" (uncommitted changes)" if m["code_dirty"] else ""),
        "",
        f"Primary team: {template.primary_team_id}   ({int(100 * confidence)}% intervals in brackets)",
    ]
    label_w = 28
    col_w = 26
    names = [f"{d.driver_code} {d.driver_id}" for d in primary] + [f"{template.primary_team_id} combined"]
    lines.append(" " * label_w + "".join(f"{n:<{col_w}}" for n in names))

    def row(label: str, cells: list[str]) -> None:
        lines.append(f"{label:<{label_w}}" + "".join(f"{c:<{col_w}}" for c in cells))

    row("Mean finishing position", [_num(d.mean_position) for d in primary] + [""])
    row("Median / best / worst", [f"{_pos(d.median_position.value)} / {_pos(d.best_position)} / {_pos(d.worst_position)}" for d in primary] + [""])
    row("Win probability", [_pct(d.p_win) for d in primary] + [_pct(team.p_win)])
    row("Podium probability", [_pct(d.p_podium) for d in primary] + [_pct(team.p_any_podium) + " any"])
    row("Points probability", [_pct(d.p_points) for d in primary] + [_pct(team.p_both_points) + " both"])
    row("Expected points", [_num(d.expected_points) for d in primary] + [_num(team.constructors_points)])
    row("10th-percentile points", [f"{d.points_p10.value:.0f}" for d in primary] + [f"{team.points_p10.value:.0f}"])
    row("Race time, lead lap (s)", [_num(d.race_time_s, 1) for d in primary] + [""])
    row("Not classified", [_pct(d.p_not_classified) for d in primary] + [_pct(team.p_both_classified) + " both in"])
    row("Retired or did not start", [_pct(d.p_retired) if incidents else NOT_MODELLED for d in primary]
        + [_pct(team.p_any_retired) + " any" if incidents else NOT_MODELLED])

    lines += ["", "Full grid, by mean finishing position",
              f"{'':3} {'Driver':<5} {'Team':<13} {'Grid':>4} {'Mean pos':>9} {'Win %':>7} {'Podium %':>9} "
              f"{'Points %':>9} {'E[points]':>10}"]
    grid = dict(zip(entries["car_index"].tolist(), entries["grid_position"].tolist()))
    ranked: list[DriverStats] = sorted(drivers, key=lambda d: (d.mean_position.value, d.car_id))
    for k, d in enumerate(ranked, start=1):
        mark = "*" if d.driver_id in template.primary_driver_ids else " "
        lines.append(f"{k:>2}{mark} {d.driver_code:<5} {d.team_id:<13} {grid[d.car_index]:>4} {d.mean_position.value:>9.2f} "
                     f"{100 * d.p_win.value:>7.1f} {100 * d.p_podium.value:>9.1f} {100 * d.p_points.value:>9.1f} "
                     f"{d.expected_points.value:>10.2f}")
    if m["synthetic"]:
        lines += ["", f"{BANNER}: every number above comes from the synthetic demo dataset."]
    return "\n".join(lines)
