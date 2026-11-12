"""Race-level validation metrics and bootstrap intervals (MATHS.md section 17; DECISIONS.md D-039).

numpy only. Every predictor (the simulator or a baseline) gives each starter a distribution over
finishing categories. Categories 0 .. n-1 are positions 1 .. n, and category n is "not classified":
retired, did not start or disqualified. Probabilities come from sample counts.

Per race:
- **Position error, Spearman, Kendall.** Over the classified finishers only. Each finisher's predicted
  rank among the finishers (by the predictor's order score, ties broken by grid slot) is compared with
  their actual position. This keeps the rank metrics independent of how retirements are modelled.
- **Brier score** for win, podium, points (top `n_points`) and not classified. Raw frequencies, over all
  starters.
- **Log loss** for win, podium and points. Each probability is smoothed as
  `(count + 1) / (samples + 2)`, so an event never sampled is not given probability 0 (MATHS.md 17).
- **Ranked probability score** over the n + 1 ordered categories, divided by n, averaged over starters.

Across races, each metric is the mean of the per-race values (each race weighs the same). Intervals
come from a bootstrap that resamples whole races, with percentile limits. Differences between two
predictors are bootstrapped as paired per-race differences.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from f1sim.errors import ConfigError

METRICS = ("position_mae", "spearman", "kendall", "brier_win", "brier_podium", "brier_points", "brier_retire",
           "logloss_win", "logloss_podium", "logloss_points", "rps")
LOWER_IS_BETTER = {m: m not in ("spearman", "kendall") for m in METRICS}


def category_counts(positions: np.ndarray) -> np.ndarray:
    """(samples, n) finishing positions, 1-based, NaN for not classified -> (n, n + 1) counts."""
    pos = np.asarray(positions, dtype=float)
    if pos.ndim != 2:
        raise ConfigError("positions must be a (samples, cars) array")
    samples, n = pos.shape
    cat = np.where(np.isnan(pos), n, pos - 1).astype(np.int64)
    if np.any(cat < 0) or np.any(cat > n):
        raise ConfigError("positions must lie in 1..n or be NaN")
    counts = np.zeros((n, n + 1), dtype=np.int64)
    np.add.at(counts, (np.broadcast_to(np.arange(n), (samples, n)), cat), 1)
    return counts


def actual_categories(position: np.ndarray, classified: np.ndarray) -> np.ndarray:
    """Actual result -> category per starter: rank among the classified starters, or n if not classified."""
    pos = np.asarray(position, dtype=float)
    cls = np.asarray(classified, dtype=bool)
    n = pos.size
    if np.any(cls & np.isnan(pos)):
        raise ConfigError("a classified starter has no position")
    out = np.full(n, n, dtype=np.int64)
    idx = np.flatnonzero(cls)
    order = idx[np.argsort(pos[idx], kind="stable")]
    out[order] = np.arange(order.size)
    return out


def finisher_ranks(score: np.ndarray, tiebreak: np.ndarray, finishers: np.ndarray) -> np.ndarray:
    """Predicted rank (1-based) of each finisher among the finishers; lower score = better."""
    idx = np.flatnonzero(np.asarray(finishers, dtype=bool))
    s, t = np.asarray(score, dtype=float)[idx], np.asarray(tiebreak, dtype=float)[idx]
    order = np.lexsort((t, s))
    ranks = np.empty(idx.size, dtype=float)
    ranks[order] = np.arange(1, idx.size + 1)
    return ranks


def spearman(a: np.ndarray, b: np.ndarray) -> float:
    """Spearman correlation of two rankings without ties."""
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    if a.size < 2:
        return float("nan")
    ra, rb = np.argsort(np.argsort(a)), np.argsort(np.argsort(b))
    return float(np.corrcoef(ra, rb)[0, 1])


def kendall(a: np.ndarray, b: np.ndarray) -> float:
    """Kendall's tau of two rankings without ties (tau-a equals tau-b then)."""
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    m = a.size
    if m < 2:
        return float("nan")
    da = np.sign(a[:, None] - a[None, :])
    db = np.sign(b[:, None] - b[None, :])
    upper = np.triu_indices(m, 1)
    return float((da[upper] * db[upper]).sum() / (m * (m - 1) / 2))


def ranked_probability_score(prob: np.ndarray, outcome: np.ndarray) -> np.ndarray:
    """Per-starter RPS over ordered categories: sum of squared cumulative differences / (K - 1)."""
    p = np.asarray(prob, dtype=float)
    k = p.shape[1]
    obs = np.zeros_like(p)
    obs[np.arange(p.shape[0]), np.asarray(outcome, dtype=np.int64)] = 1.0
    diff = np.cumsum(p, axis=1)[:, :-1] - np.cumsum(obs, axis=1)[:, :-1]
    return (diff ** 2).sum(axis=1) / (k - 1)


@dataclass(frozen=True)
class Forecast:
    """One predictor's forecast for one race, in the template's car order."""

    predictor: str
    driver_ids: tuple[str, ...]
    counts: np.ndarray          # (n, n + 1) sample counts over finishing categories
    samples: int
    order_score: np.ndarray     # (n,) lower = expected to finish ahead (rank metrics)

    def __post_init__(self) -> None:
        n = len(self.driver_ids)
        if self.counts.shape != (n, n + 1) or self.order_score.shape != (n,):
            raise ConfigError(f"{self.predictor}: forecast arrays do not match {n} cars")
        if not np.all(self.counts.sum(axis=1) == self.samples):
            raise ConfigError(f"{self.predictor}: every car's counts must sum to the number of samples")

    @property
    def probabilities(self) -> np.ndarray:
        return self.counts / self.samples

    def event_counts(self, n_points: int) -> dict[str, np.ndarray]:
        c = self.counts
        n = c.shape[0]
        return {"win": c[:, 0], "podium": c[:, :min(3, n)].sum(axis=1), "points": c[:, :min(n_points, n)].sum(axis=1),
                "retire": c[:, n]}


@dataclass(frozen=True)
class Outcome:
    """What happened, in the same car order as the forecast."""

    driver_ids: tuple[str, ...]
    position: np.ndarray        # float, NaN when not classified
    classified: np.ndarray      # bool
    grid_slot: np.ndarray       # 1..n, used to break ties in predicted order

    @property
    def category(self) -> np.ndarray:
        return actual_categories(self.position, self.classified)


def race_metrics(forecast: Forecast, outcome: Outcome, *, n_points: int = 10) -> dict[str, float]:
    if forecast.driver_ids != outcome.driver_ids:
        raise ConfigError(f"{forecast.predictor}: forecast and outcome list different cars")
    cat = outcome.category
    n = cat.size
    finishers = cat < n
    out: dict[str, float] = {}
    pred = finisher_ranks(forecast.order_score, outcome.grid_slot, finishers)
    actual = cat[finishers].astype(float) + 1.0
    out["position_mae"] = float(np.mean(np.abs(pred - actual))) if actual.size else float("nan")
    out["spearman"] = spearman(pred, actual)
    out["kendall"] = kendall(pred, actual)
    happened = {"win": cat == 0, "podium": cat < 3, "points": cat < n_points, "retire": cat == n}
    counts = forecast.event_counts(n_points)
    for event in ("win", "podium", "points", "retire"):
        p = counts[event] / forecast.samples
        y = happened[event].astype(float)
        out[f"brier_{event}"] = float(np.mean((p - y) ** 2))
        if event != "retire":
            ps = (counts[event] + 1.0) / (forecast.samples + 2.0)
            out[f"logloss_{event}"] = float(np.mean(-np.log(np.where(y == 1.0, ps, 1.0 - ps))))
    out["rps"] = float(np.mean(ranked_probability_score(forecast.probabilities, cat)))
    return out


@dataclass(frozen=True)
class Interval:
    value: float
    low: float
    high: float
    n_races: int


def _bootstrap_indices(n: int, replicates: int, seed: int) -> np.ndarray:
    rng = np.random.Generator(np.random.PCG64(np.random.SeedSequence(seed, spawn_key=(0xB007,))))
    return rng.integers(0, n, size=(replicates, n))


def bootstrap_mean(values: np.ndarray, *, replicates: int = 2000, seed: int = 0, confidence: float = 0.95) -> Interval:
    """Mean over races with a percentile bootstrap interval (whole races resampled)."""
    v = np.asarray(values, dtype=float)
    v = v[~np.isnan(v)]
    if v.size == 0:
        return Interval(float("nan"), float("nan"), float("nan"), 0)
    if v.size == 1:
        return Interval(float(v[0]), float("nan"), float("nan"), 1)
    means = v[_bootstrap_indices(v.size, replicates, seed)].mean(axis=1)
    tail = (1.0 - confidence) / 2.0
    lo, hi = np.quantile(means, [tail, 1.0 - tail])
    return Interval(float(v.mean()), float(lo), float(hi), int(v.size))


def bootstrap_paired(a: np.ndarray, b: np.ndarray, **kwargs) -> Interval:
    """Mean of the per-race differences a - b, with a bootstrap interval. Races where either is NaN are dropped."""
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    if a.shape != b.shape:
        raise ConfigError("paired values must have the same shape")
    keep = ~(np.isnan(a) | np.isnan(b))
    return bootstrap_mean(a[keep] - b[keep], **kwargs)
