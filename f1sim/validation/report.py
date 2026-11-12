"""Backtest tables for the terminal and for MODEL_PERFORMANCE.md."""
from __future__ import annotations

import math

from f1sim.validation.backtest import PREDICTORS, SIMULATOR, BacktestResult
from f1sim.validation.baselines import BASELINES
from f1sim.validation.metrics import LOWER_IS_BETTER, METRICS, Interval

LABELS = {
    "position_mae": "position error", "spearman": "Spearman", "kendall": "Kendall",
    "brier_win": "Brier win", "brier_podium": "Brier podium", "brier_points": "Brier points",
    "brier_retire": "Brier not classified", "logloss_win": "log loss win", "logloss_podium": "log loss podium",
    "logloss_points": "log loss points", "rps": "RPS",
}
PREDICTOR_LABELS = {SIMULATOR: "simulator v0", "grid": "grid order", "qualifying_pace": "qualifying pace",
                    "long_run_pace": "long-run pace"}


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


def verdict(iv: Interval, metric: str) -> str:
    """For baseline - simulator: which is better, if the interval excludes zero."""
    if math.isnan(iv.low) or iv.low <= 0 <= iv.high:
        return "no clear difference"
    simulator_better = (iv.value > 0) == LOWER_IS_BETTER[metric]
    return "simulator better" if simulator_better else "baseline better"


def render_summary(result: BacktestResult) -> str:
    m = result.manifest
    conf = int(round(m["confidence"] * 100))
    lines = [
        f"backtest {result.backtest_id}",
        f"model {m['model_version']} (engine {m['engine_version']}) · code {m['code_version'] or '?'}"
        f"{' (uncommitted changes)' if m['code_dirty'] else ''} · snapshot {m['snapshot_id']}",
        f"{len(m['events'])} races · {m['n_simulations']} simulations each · seed {m['master_seed']} · "
        f"holdout excluded: {', '.join(m['holdout_excluded'])}",
        f"mean over races, {conf}% bootstrap interval over races ({m['bootstrap_replicates']} replicates); "
        "position error and rank correlations over classified finishers",
        "",
    ]
    width, label = 26, 30
    lines.append(f"{'metric (better)':<{label}}" + "".join(f"{PREDICTOR_LABELS[p]:<{width}}" for p in PREDICTORS))
    for metric in METRICS:
        better = "lower" if LOWER_IS_BETTER[metric] else "higher"
        lines.append(f"{LABELS[metric] + ' (' + better + ')':<{label}}"
                     + "".join(f"{fmt(result.summary[p][metric], metric):<{width}}" for p in PREDICTORS))
    lines += ["", f"paired difference, baseline minus simulator ({conf}% interval)"]
    lines.append(f"{'metric':<{label}}" + "".join(f"{PREDICTOR_LABELS[b]:<{width + 10}}" for b in BASELINES))
    for metric in METRICS:
        cells = []
        for b in BASELINES:
            iv = result.paired[b][metric]
            cells.append(f"{fmt(iv, metric, signed=True)} {_short(verdict(iv, metric))}".ljust(width + 10))
        lines.append(f"{LABELS[metric]:<{label}}" + "".join(cells))
    lines += ["", "(S) simulator better, (B) baseline better, interval excludes zero; blank: no clear difference.",
              "With this few races the intervals are wide; differences inside them are not findings."]
    if result.path:
        lines.append(f"stored in {result.path}")
    return "\n".join(lines)


def _short(text: str) -> str:
    return {"simulator better": "(S)", "baseline better": "(B)"}.get(text, "")


def render_markdown(result: BacktestResult) -> str:
    """The two MODEL_PERFORMANCE.md tables for this backtest."""
    m = result.manifest
    cols = ["position_mae", "spearman", "kendall", "brier_win", "brier_podium", "brier_points", "brier_retire",
            "logloss_win", "rps"]
    head = "| Predictor | " + " | ".join(LABELS[c] for c in cols) + " |"
    out = [head, "|" + "---|" * (len(cols) + 1)]
    for p in PREDICTORS:
        out.append(f"| {PREDICTOR_LABELS[p]} | " + " | ".join(fmt(result.summary[p][c], c) for c in cols) + " |")
    out += ["", "| Baseline minus simulator | " + " | ".join(LABELS[c] for c in cols) + " |",
            "|" + "---|" * (len(cols) + 1)]
    for b in BASELINES:
        cells = []
        for c in cols:
            iv = result.paired[b][c]
            cells.append(f"{fmt(iv, c, signed=True)} {_short(verdict(iv, c))}".strip())
        out.append(f"| {PREDICTOR_LABELS[b]} | " + " | ".join(cells) + " |")
    out += ["", f"Backtest `{result.backtest_id}`: snapshot `{m['snapshot_id']}`, code `{m['code_version']}`"
                f"{' (uncommitted)' if m['code_dirty'] else ''}, seed {m['master_seed']}, "
                f"{m['n_simulations']} simulations per race, {len(m['events'])} races."]
    return "\n".join(out)
