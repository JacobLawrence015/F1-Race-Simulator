"""The final evaluation on the holdout races (brief 15; DECISIONS.md P-005, D-037, D-065).

It is run once. `check` first builds every race and runs a few simulations, so that a missing file is found
beforehand; it returns counts, never a forecast, a result or a score. `evaluate` then scores all of them together and
refuses if a holdout evaluation is already stored or the code is not committed.

Each race is forecast from the earlier non-holdout races, as in every backtest: the holdout races stay hidden from each
other. The results are set against the 17 scored races: if the holdout were six more races like those, the mean of a
metric would fall inside `expected_range` 95% of the time.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd

from f1sim.config.layers import Settings, read_yaml
from f1sim.data.asof import DataView
from f1sim.data.snapshot import Snapshot
from f1sim.errors import ConfigError
from f1sim.estimation.models import ModelBuilder, holdout_event_ids, race_seed
from f1sim.experiments.storage import read_table
from f1sim.models.params import parse_utc
from f1sim.paths import code_version
from f1sim.validation.backtest import BacktestResult, outcome_of, run_backtest, simulator_forecast

PROTOCOL_PATH = Path(__file__).resolve().parent.parent / "config" / "holdout_protocol.yaml"


@dataclass(frozen=True)
class Protocol:
    models: tuple[str, ...]
    seed: int
    simulations: int
    reference: str
    bootstrap: int


def load_protocol(path: Path | None = None) -> Protocol:
    path = Path(path or PROTOCOL_PATH)
    raw = read_yaml(path)
    try:
        return Protocol(tuple(raw["models"]), int(raw["seed"]), int(raw["simulations"]), str(raw["reference"]), int(raw["bootstrap"]))
    except (KeyError, TypeError, ValueError) as exc:
        raise ConfigError(f"{path.name}: malformed ({exc})") from None


def holdout_races(snapshot: Snapshot) -> tuple[list[str], list[str]]:
    """The completed holdout races, and those still without data, in round order."""
    at = parse_utc(snapshot.manifest["created"])
    held = holdout_event_ids(snapshot, at)
    ev = DataView(snapshot, at, exclude_events=held).table("events").sort_values("round")        # the schedule only
    ev = ev[ev["event_id"].isin(held)]
    done = ev["completed"].fillna(False).astype(bool)
    return list(ev.loc[done, "event_id"]), list(ev.loc[~done, "event_id"])


def check(snapshot: Snapshot, settings: Settings, protocol: Protocol, races: list[str], *, workers: int, simulations: int = 20,
          progress: Callable[[str], None] = lambda line: None) -> None:
    """Build and run every race with every model, and find its result. Says only that each worked."""
    builder = ModelBuilder(snapshot, settings, master_seed=protocol.seed, workers=workers, reveal=tuple(races))
    builder.prefetch(races[-1], workers)
    for e in races:
        pre = builder.prerace(e)
        for m in protocol.models:
            simulator_forecast(m, pre, builder.build(m, e), simulations, race_seed(protocol.seed, pre.round), 1)
        outcome_of(DataView(snapshot, builder.scoring_at, exclude_events=builder.holdout - {e}), pre)       # raises if a starter has no result
        progress(f"round {pre.round:>2} {e:<22} ready: {pre.n} starters, {len(builder.earlier(e))} earlier races, {' and '.join(protocol.models)} run")


def stored_evaluations(store_root: Path) -> list[str]:
    out = []
    for p in sorted(Path(store_root).glob("*/manifest.json")):
        if json.loads(p.read_text(encoding="utf-8")).get("holdout_evaluated"):
            out.append(p.parent.name)
    return out


def evaluate(snapshot: Snapshot, settings: Settings, protocol: Protocol, *, store_root: Path, workers: int,
             progress: Callable[[str], None] = lambda line: None) -> BacktestResult:
    races, missing = holdout_races(snapshot)
    if missing or not races:
        raise ConfigError(f"the holdout is scored once and complete; no data yet for {', '.join(missing) or 'any race'}")
    if done := stored_evaluations(store_root):
        raise ConfigError(f"the holdout has been scored already: {', '.join(done)} (D-065: once)")
    commit, dirty = code_version()
    if commit is None or dirty:
        raise ConfigError("commit the code first: the evaluation must name the exact code it was run with (D-065)")
    if not (Path(store_root) / protocol.reference / "manifest.json").is_file():
        raise ConfigError(f"the reference backtest {protocol.reference} is not stored")
    return run_backtest(snapshot, settings, n_simulations=protocol.simulations, master_seed=protocol.seed, workers=workers,
                        models=protocol.models, bootstrap=2000, confidence=settings.confidence_level, store_root=store_root,
                        progress=progress, reveal=tuple(races))


def expected_range(values: np.ndarray, races: int, replicates: int, seed: int, confidence: float) -> tuple[float, float]:
    """Where the mean of `races` new races would fall if they were like the scored ones: the scored mean is itself uncertain,
    so each replicate resamples the scored races first and then draws the new ones from that sample."""
    x, rng = np.asarray(values, dtype=float), np.random.default_rng(seed)
    x = x[np.isfinite(x)]
    first = x[rng.integers(0, x.size, (replicates, x.size))]
    means = np.take_along_axis(first, rng.integers(0, x.size, (replicates, races)), axis=1).mean(axis=1)
    tail = (1 - confidence) / 2
    return float(np.quantile(means, tail)), float(np.quantile(means, 1 - tail))


def against_reference(holdout: pd.DataFrame, reference: pd.DataFrame, predictor: str, metrics: list[str], protocol: Protocol,
                      confidence: float) -> pd.DataFrame:
    """Per metric: the scored races' mean, the holdout's mean, and the range expected for that many races. Both frames are
    a stored backtest's `metrics` table."""
    rows = []
    for metric in metrics:
        old, new = (f.loc[(f["predictor"] == predictor) & (f["metric"] == metric), "value"].to_numpy(float) for f in (reference, holdout))
        new = new[np.isfinite(new)]
        low, high = expected_range(old, new.size, protocol.bootstrap, protocol.seed, confidence)
        value = float(new.mean())
        rows.append({"metric": metric, "scored": float(np.nanmean(old)), "holdout": value, "low": low, "high": high, "inside": low <= value <= high})
    return pd.DataFrame(rows)


def reference_metrics(store_root: Path, protocol: Protocol) -> pd.DataFrame:
    return read_table(Path(store_root) / protocol.reference, "metrics")
