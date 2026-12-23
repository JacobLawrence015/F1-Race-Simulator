"""The header every report carries (brief 14): event, data snapshot, regulation versions, seed, scenario,
simulation count, the share of parameters that are estimated or assumed, and the synthetic-data banner."""
from __future__ import annotations

import math
from typing import Any, Mapping

from f1sim.demo import BANNER
from f1sim.reporting.stats import Estimate


def regulations_text(issues: Mapping[str, int]) -> str:
    return ", ".join(f"Section {s} Issue {int(i):02d}" for s, i in sorted(issues.items())) or "not recorded"


def parameters_text(counts: Mapping[str, int], n: int, share: float) -> str:
    parts = ", ".join(f"{v} {k.replace('_', ' ')}" for k, v in counts.items() if v)
    return f"{n}, of which {share:.0%} are estimated or assumed ({parts})"


def plans_text(strategies: Mapping[str, str]) -> str:
    """The strategy ids of an experiment, which name the model that set each plan."""
    groups: dict[str, list[str]] = {}
    for car, sid in strategies.items():
        groups.setdefault(sid, []).append(car.split(":")[-1])
    return "; ".join(f"{sid} ({len(cars)} cars)" if len(cars) > 3 else f"{sid} ({', '.join(cars)})" for sid, cars in groups.items())


def banner(synthetic: bool) -> list[str]:
    return [f"> **{BANNER}.** Every number here comes from invented demo data.", ""] if synthetic else []


def experiment_header(m: Mapping[str, Any]) -> list[str]:
    """Markdown lines from an experiment's manifest."""
    integ = m["integrity"]
    ok = integ["races"] - integ["races_with_failures"]
    return banner(m["synthetic"]) + [
        f"- **Event:** {m['event_name']} (`{m['event_id']}`), {m['grid_kind']} grid",
        f"- **Data snapshot:** `{m['data_snapshot_id']}`",
        *([f"- **Model:** {m['estimation_model']}"] if m.get("estimation_model") else []),       # recorded since schema 4
        f"- **Regulations in force:** {regulations_text(m['regulation_versions'])}",
        f"- **Simulations:** {m['n_simulations']:,}, master seed {m['master_seed']}, parameter uncertainty "
        f"{'sampled' if m['sample_parameter_uncertainty'] else 'not sampled'}",
        f"- **Scenario:** {m['scenario']}",
        f"- **Parameters:** {parameters_text(m['param_status_counts'], m['n_params'], m['share_params_estimated_or_assumed'])}",
        f"- **Plans:** {plans_text(m['strategies'])}",
        f"- **Integrity:** {ok:,} of {integ['races']:,} races passed every check",
        f"- **Experiment:** `{m['experiment_id']}`, engine {m['model_version']}, code {m['code_version'][:11]}"
        + (" with uncommitted changes" if m["code_dirty"] else ""),
    ]


def backtest_header(m: Mapping[str, Any]) -> list[str]:
    models = m.get("models") or [m["model_version"]]                     # the first stored backtests name one model
    return [
        f"- **Data snapshot:** `{m['snapshot_id']}`; each race is forecast from what was known before its start",
        f"- **Models:** {', '.join(models)}, engine {m['engine_version']}",
        f"- **Races:** {len(m['events'])}" + (" of the holdout, scored once (D-065)" if m.get("holdout_evaluated") else f"; the {len(m['holdout_excluded'])} holdout races are excluded"),
        f"- **Simulations:** {m['n_simulations']:,} per race, master seed {m['master_seed']}",
        "- **Scenario:** normal: each model as estimated",
        f"- **Backtest:** `{m['backtest_id']}`, code {m['code_version'][:11]}" + (" with uncommitted changes" if m["code_dirty"] else ""),
    ]


def num(e: Estimate, digits: int = 2, *, signed: bool = False) -> str:
    if math.isnan(e.value):
        return "–"
    f = f"{'+' if signed else ''}.{digits}f"
    if math.isnan(e.low) and math.isnan(e.high):
        return f"{e.value:{f}}"
    low, high = (("none" if math.isnan(x) else f"{x:{f}}") for x in (e.low, e.high))
    return f"{e.value:{f}} [{low}, {high}]"


def pct(e: Estimate, *, signed: bool = False) -> str:
    if math.isnan(e.value):
        return "–"
    f, unit = ("+.1f", " pp") if signed else (".1f", "%")
    if math.isnan(e.low):
        return f"{100 * e.value:{f}}{unit}"
    return f"{100 * e.value:{f}}{unit} [{100 * e.low:{f}}, {100 * e.high:{f}}]"


def race_clock(seconds: float) -> str:
    """5774.44 -> 1:36:14.44"""
    if math.isnan(seconds):
        return "–"
    h, rest = divmod(round(seconds, 2), 3600)
    return f"{int(h)}:{int(rest // 60):02d}:{rest % 60:05.2f}"


def lap_clock(seconds: float) -> str:
    """81.234 -> 1:21.234"""
    if math.isnan(seconds):
        return "–"
    minutes, rest = divmod(round(seconds, 3), 60)
    return f"{int(minutes)}:{rest:06.3f}"


def table(heads: list[str], rows: list[list[object]]) -> list[str]:
    return ["| " + " | ".join(heads) + " |", "|" + "---|" * len(heads)] + ["| " + " | ".join(str(c) for c in r) + " |" for r in rows] + [""]
