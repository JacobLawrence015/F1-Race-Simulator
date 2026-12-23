"""Backtest tables for the terminal and for MODEL_PERFORMANCE.md."""
from __future__ import annotations

import math

import pandas as pd

from f1sim.validation.backtest import BacktestResult, simulator_name
from f1sim.validation.components import COMPONENT_METRICS
from f1sim.validation.metrics import LOWER_IS_BETTER, METRICS, Interval

LABELS = {
    "position_mae": "position error", "spearman": "Spearman", "kendall": "Kendall",
    "brier_win": "Brier win", "brier_podium": "Brier podium", "brier_points": "Brier points",
    "brier_retire": "Brier not classified", "logloss_win": "log loss win", "logloss_podium": "log loss podium",
    "logloss_points": "log loss points", "rps": "RPS",
}
COMPONENT_LABELS = {
    "lap_mae": "lap error", "lap_rmse": "lap RMSE", "lap_bias": "lap bias", "lap_mae_debiased": "lap error, debiased",
    "stint_mae": "stint pace error", "team_pace_mae": "team pace error", "deg_slope_mae": "degradation slope error",
}
BASE_LABELS = {"grid": "grid order", "qualifying_pace": "qualifying pace", "long_run_pace": "long-run pace"}


def label(predictor: str) -> str:
    if predictor.startswith("simulator_"):
        return f"simulator {predictor.removeprefix('simulator_')}"
    return BASE_LABELS.get(predictor, predictor)


def _digits(metric: str) -> int:
    return 2 if metric == "position_mae" else 3


def fmt(iv: Interval, metric: str, *, signed: bool = False) -> str:
    d = _digits(metric)
    if math.isnan(iv.value):
        return "n/a"
    v = f"{iv.value:+.{d}f}" if signed else f"{iv.value:.{d}f}"
    if math.isnan(iv.low):
        return v
    return f"{v} [{iv.low:.{d}f}, {iv.high:.{d}f}]"


def verdict(iv: Interval, metric: str, lower_is_better: bool | None = None) -> str:
    """For other - primary: which is better, if the interval excludes zero."""
    lower = LOWER_IS_BETTER[metric] if lower_is_better is None else lower_is_better
    if math.isnan(iv.low) or iv.low <= 0 <= iv.high:
        return "no clear difference"
    primary_better = (iv.value > 0) == lower
    return "primary better" if primary_better else "other better"


def _short(text: str) -> str:
    return {"primary better": "(P)", "other better": "(O)"}.get(text, "")


def render_summary(result: BacktestResult) -> str:
    m = result.manifest
    conf = int(round(m["confidence"] * 100))
    primary = result.primary
    lines = [
        f"backtest {result.backtest_id}",
        f"models {', '.join(m['models'])} (engine {m['engine_version']}) · code {m['code_version'] or '?'}"
        f"{' (uncommitted changes)' if m['code_dirty'] else ''} · snapshot {m['snapshot_id']}",
        f"{len(m['events'])} races · {m['n_simulations']} simulations each · seed {m['master_seed']} · "
        + ("the holdout races" if m.get("holdout_evaluated") else f"holdout excluded: {', '.join(m['holdout_excluded'])}"),
        f"mean over races, {conf}% bootstrap interval over races ({m['bootstrap_replicates']} replicates); "
        "position error and rank correlations over classified finishers",
        "",
    ]
    width, lab = 24, 30
    preds = result.predictors
    lines.append(f"{'metric (better)':<{lab}}" + "".join(f"{label(p):<{width}}" for p in preds))
    for metric in METRICS:
        better = "lower" if LOWER_IS_BETTER[metric] else "higher"
        lines.append(f"{LABELS[metric] + ' (' + better + ')':<{lab}}"
                     + "".join(f"{fmt(result.summary[p][metric], metric):<{width}}" for p in preds))
    others = [p for p in preds if p != primary]
    lines += ["", f"paired difference, other minus {label(primary)} ({conf}% interval)"]
    lines.append(f"{'metric':<{lab}}" + "".join(f"{label(p):<{width + 6}}" for p in others))
    for metric in METRICS:
        cells = []
        for p in others:
            iv = result.paired[p][metric]
            cells.append(f"{fmt(iv, metric, signed=True)} {_short(verdict(iv, metric))}".ljust(width + 6))
        lines.append(f"{LABELS[metric]:<{lab}}" + "".join(cells))
    if result.component_summary:
        lines += ["", "component metrics, seconds (lower is better; bias: mean predicted minus actual)"]
        lines.append(f"{'metric':<{lab}}" + "".join(f"{label(simulator_name(md)):<{width}}" for md in result.models)
                     + "".join(f"{md + ' minus ' + result.models[-1]:<{width + 6}}" for md in result.models[:-1]))
        for c in COMPONENT_METRICS:
            row = f"{COMPONENT_LABELS[c]:<{lab}}" + "".join(
                f"{fmt(result.component_summary[md][c], c):<{width}}" for md in result.models)
            for md in result.models[:-1]:
                iv = result.component_paired[md][c]
                v = "" if c == "lap_bias" else _short(verdict(iv, c, lower_is_better=True))
                row += f"{fmt(iv, c, signed=True)} {v}".ljust(width + 6)
            lines.append(row)
    lines += ["", f"(P) {label(primary)} better, (O) the other better, interval excludes zero; blank: no clear difference.",
              "With this few races the intervals are wide; differences inside them are not findings."]
    if result.path:
        lines.append(f"stored in {result.path}")
    return "\n".join(lines)


def render_markdown(result: BacktestResult) -> str:
    """The MODEL_PERFORMANCE.md tables for this backtest."""
    m = result.manifest
    primary = result.primary
    cols = ["position_mae", "spearman", "kendall", "brier_win", "brier_podium", "brier_points", "brier_retire",
            "logloss_win", "rps"]
    out = ["| Predictor | " + " | ".join(LABELS[c] for c in cols) + " |", "|" + "---|" * (len(cols) + 1)]
    for p in result.predictors:
        out.append(f"| {label(p)} | " + " | ".join(fmt(result.summary[p][c], c) for c in cols) + " |")
    out += ["", f"| Other minus {label(primary)} | " + " | ".join(LABELS[c] for c in cols) + " |",
            "|" + "---|" * (len(cols) + 1)]
    for p in result.predictors:
        if p == primary:
            continue
        cells = []
        for c in cols:
            iv = result.paired[p][c]
            cells.append(f"{fmt(iv, c, signed=True)} {_short(verdict(iv, c))}".strip())
        out.append(f"| {label(p)} | " + " | ".join(cells) + " |")
    if result.component_summary:
        out += ["", "| Component (s) | " + " | ".join(label(simulator_name(md)) for md in result.models)
                + "".join(f" | {md} minus {result.models[-1]}" for md in result.models[:-1]) + " |",
                "|" + "---|" * (1 + len(result.models) + len(result.models) - 1)]
        for c in COMPONENT_METRICS:
            cells = [fmt(result.component_summary[md][c], c) for md in result.models]
            for md in result.models[:-1]:
                iv = result.component_paired[md][c]
                v = "" if c == "lap_bias" else _short(verdict(iv, c, lower_is_better=True))
                cells.append(f"{fmt(iv, c, signed=True)} {v}".strip())
            out.append(f"| {COMPONENT_LABELS[c]} | " + " | ".join(cells) + " |")
    out += ["", f"Backtest `{result.backtest_id}`: snapshot `{m['snapshot_id']}`, code `{m['code_version']}`"
                f"{' (uncommitted)' if m['code_dirty'] else ''}, seed {m['master_seed']}, "
                f"{m['n_simulations']} simulations per race, {len(m['events'])} races, models {', '.join(m['models'])}."]
    return "\n".join(out)


def render_holdout(result: BacktestResult, reference: pd.DataFrame, protocol) -> str:
    """The holdout's means against the range six more races like the scored ones would give (D-065)."""
    from f1sim.validation.holdout import against_reference

    conf = result.manifest["confidence"]
    own = pd.DataFrame([{"event_id": r.event_id, "predictor": p, "metric": m, "value": v} for r in result.races for p, d in r.metrics.items() for m, v in d.items()])
    t = against_reference(own, reference, result.primary, list(METRICS), protocol, conf)
    lines = [f"| {label(result.primary)[0].upper() + label(result.primary)[1:]} | Scored races | Holdout ({len(result.races)}) | {conf:.0%} range for {len(result.races)} such races | Inside |", "|---|---|---|---|---|"]
    for r in t.itertuples():
        d = 2 if r.metric == "position_mae" else 3
        lines.append(f"| {LABELS[r.metric]} | {r.scored:.{d}f} | {r.holdout:.{d}f} | {r.low:.{d}f} to {r.high:.{d}f} | {'yes' if r.inside else 'no'} |")
    return "\n".join(lines)
