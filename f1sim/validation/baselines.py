"""Order baselines and their walk-forward conversion to probabilities (MATHS.md 17; DECISIONS.md D-040).

The baselines give an order only:
- `grid`: the official starting grid;
- `qualifying_pace`: best qualifying lap, fastest first. Starters without a time go last, in grid order;
- `long_run_pace`: practice long-run pace (`estimation.prerace`), fastest first. Starters without a long
  run are placed at the field median (0 s), with grid order breaking ties.

**From order to probabilities.** A one-parameter rank-noise model, fitted on earlier races only:
- Each starter is not classified with probability `q`, independently.
- The finishers are ordered by `rank_i + sigma * e_i`, where `e_i` is standard normal.

This is a parametric smoothing of "how often each finishing position follows each starting rank". With
at most 16 earlier races, the raw frequency table would have about 16 observations per cell.

Fitting, for race k, from the earlier non-holdout races only:
- **q.** The non-classification rate, with a Beta prior of mean `PRIOR_RETIRE` worth one race of
  starters.
- **sigma.** The value on a grid that minimises the mean ranked probability score of the finishing
  order among the classified finishers of the earlier races. It is computed from each race's own baseline
  order. It is then shrunk toward `PRIOR_SIGMA` with a weight of `PRIOR_SIGMA_RACES` races.
- **Round 1** has no earlier race, so it uses the priors alone.
- The priors are set from general knowledge of pre-2026 seasons, not from 2026 results.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from f1sim.errors import ConfigError
from f1sim.estimation.prerace import PreRace
from f1sim.validation.metrics import Forecast, category_counts, ranked_probability_score

BASELINES = ("grid", "qualifying_pace", "long_run_pace")
SIGMA_GRID = tuple(np.round(np.arange(0.25, 8.01, 0.25), 2))
PRIOR_SIGMA = 3.0             # positions; assumed
PRIOR_SIGMA_RACES = 2.0       # weight of the sigma prior, in races
PRIOR_RETIRE = 0.12           # non-classification rate; assumed
PRIOR_RETIRE_STARTERS = 22.0  # weight of that prior: one race of starters
FIT_SAMPLES = 2000
FORECAST_SAMPLES = 10000
_SEED_TAG = 0xBA5E


def _ranks(score: np.ndarray, tiebreak: np.ndarray) -> np.ndarray:
    order = np.lexsort((np.asarray(tiebreak, dtype=float), np.asarray(score, dtype=float)))
    ranks = np.empty(order.size, dtype=float)
    ranks[order] = np.arange(1, order.size + 1)
    return ranks


def baseline_ranks(name: str, pre: PreRace) -> np.ndarray:
    """1..n, best first, in the PreRace car order."""
    grid = pre.grid_slot.astype(float)
    if name == "grid":
        return _ranks(grid, grid)
    if name == "qualifying_pace":
        q = np.where(np.isnan(pre.quali_best_s), np.inf, pre.quali_best_s)
        return _ranks(q, grid)
    if name == "long_run_pace":
        lr = np.where(np.isnan(pre.long_run_s), 0.0, pre.long_run_s)
        return _ranks(lr, grid)
    raise ConfigError(f"unknown baseline {name!r} (known: {', '.join(BASELINES)})")


@dataclass(frozen=True)
class OrderModel:
    sigma: float
    p_retire: float
    sigma_fitted: float | None   # before shrinkage; None when there was no earlier race
    races: int                   # earlier races used


def _rng(master_seed: int, *key: int) -> np.random.Generator:
    return np.random.Generator(np.random.PCG64(np.random.SeedSequence(master_seed, spawn_key=(_SEED_TAG, *key))))


def sample_positions(ranks: np.ndarray, sigma: float, p_retire: float, rng: np.random.Generator,
                     samples: int) -> np.ndarray:
    """(samples, n) positions, NaN for not classified."""
    n = ranks.size
    z = ranks[None, :] + sigma * rng.standard_normal((samples, n))
    retired = rng.random((samples, n)) < p_retire
    z = np.where(retired, np.inf, z)
    pos = (np.argsort(np.argsort(z, axis=1, kind="stable"), axis=1) + 1).astype(float)
    pos[retired] = np.nan
    return pos


def finisher_rps(ranks: np.ndarray, actual_cat: np.ndarray, sigma: float, eps: np.ndarray) -> float:
    """Mean RPS of the finishing order among the actual finishers, for one sigma and fixed normal draws."""
    n = actual_cat.size
    fin = np.flatnonzero(actual_cat < n)
    if fin.size < 2:
        return float("nan")
    r = ranks[fin]
    r = np.argsort(np.argsort(r)) + 1.0            # rank among the finishers
    z = r[None, :] + sigma * eps[:, : fin.size]
    pos = np.argsort(np.argsort(z, axis=1, kind="stable"), axis=1) + 1.0
    counts = category_counts(pos)[:, :-1]           # no "not classified" category here
    actual = np.argsort(np.argsort(actual_cat[fin]))
    return float(np.mean(ranked_probability_score(counts / eps.shape[0], actual)))


@dataclass(frozen=True)
class History:
    """One earlier race, as one baseline saw it before the start, and what happened."""

    round: int
    ranks: np.ndarray
    actual_cat: np.ndarray


class SigmaCache:
    """RPS for each (earlier race, sigma), computed once per backtest."""

    def __init__(self, master_seed: int, baseline_index: int) -> None:
        self.master_seed, self.baseline_index = master_seed, baseline_index
        self._rps: dict[int, np.ndarray] = {}

    def curve(self, h: History) -> np.ndarray:
        if h.round not in self._rps:
            eps = _rng(self.master_seed, 1, self.baseline_index, h.round).standard_normal((FIT_SAMPLES, h.ranks.size))
            self._rps[h.round] = np.array([finisher_rps(h.ranks, h.actual_cat, s, eps) for s in SIGMA_GRID])
        return self._rps[h.round]


def fit_order_model(history: list[History], cache: SigmaCache) -> OrderModel:
    starters = sum(h.actual_cat.size for h in history)
    not_classified = sum(int((h.actual_cat == h.actual_cat.size).sum()) for h in history)
    q = (not_classified + PRIOR_RETIRE * PRIOR_RETIRE_STARTERS) / (starters + PRIOR_RETIRE_STARTERS)
    if not history:
        return OrderModel(PRIOR_SIGMA, q, None, 0)
    curves = np.array([cache.curve(h) for h in history])
    mean = np.nanmean(curves, axis=0)
    fitted = float(SIGMA_GRID[int(np.nanargmin(mean))])
    k = len(history)
    sigma = (k * fitted + PRIOR_SIGMA_RACES * PRIOR_SIGMA) / (k + PRIOR_SIGMA_RACES)
    return OrderModel(float(sigma), float(q), fitted, k)


def order_forecast(name: str, pre: PreRace, model: OrderModel, master_seed: int, baseline_index: int) -> Forecast:
    ranks = baseline_ranks(name, pre)
    pos = sample_positions(ranks, model.sigma, model.p_retire, _rng(master_seed, 2, baseline_index, pre.round),
                           FORECAST_SAMPLES)
    return Forecast(name, pre.driver_ids, category_counts(pos), FORECAST_SAMPLES, ranks)
