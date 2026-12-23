"""Summary statistics with confidence intervals (MATHS.md section 15).

- Probabilities: Wilson score interval.
- Means: t interval.
- Medians and percentiles: order-statistic interval. The number of values below the true q-quantile is
  Binomial(n, q), so two order statistics bracket it with at least the stated confidence, whatever the
  distribution. With too few values one end does not exist; it is then missing (NaN), not guessed.

Best and worst outcomes are the extremes of the simulations. They have no interval of their own, since more
simulations keep finding more extreme ones, so reports give them with the probability of each.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats as st

from f1sim.models.race import DNS, RETIRED


@dataclass(frozen=True)
class Estimate:
    value: float
    low: float
    high: float
    n: int


NOTHING = Estimate(math.nan, math.nan, math.nan, 0)


def wilson(k: int, n: int, confidence: float) -> Estimate:
    if n <= 0:
        return NOTHING
    z = float(st.norm.ppf(0.5 + confidence / 2))
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return Estimate(p, max(0.0, centre - half), min(1.0, centre + half), n)


def mean_interval(values: np.ndarray, confidence: float) -> Estimate:
    x = np.asarray(values, dtype=float)
    n = x.size
    if n == 0:
        return NOTHING
    m = float(x.mean())
    if n < 2:
        return Estimate(m, math.nan, math.nan, n)
    half = float(st.t.ppf(0.5 + confidence / 2, n - 1)) * float(x.std(ddof=1)) / math.sqrt(n)
    return Estimate(m, m - half, m + half, n)


def quantile_interval(values: np.ndarray, q: float, confidence: float) -> Estimate:
    """The sample q-quantile and its order-statistic interval (module docstring)."""
    if not 0 < q < 1:
        raise ValueError("q must be between 0 and 1")
    x = np.sort(np.asarray(values, dtype=float))
    n = x.size
    if n == 0:
        return NOTHING
    tail = (1 - confidence) / 2
    # x[l-1] <= quantile unless fewer than l values lie below it, and x[u-1] >= quantile unless at least u do
    l = int(st.binom.ppf(tail, n, q))
    u = int(st.binom.ppf(1 - tail, n, q)) + 1
    return Estimate(float(np.quantile(x, q)), float(x[l - 1]) if l >= 1 else math.nan,
                    float(x[u - 1]) if u <= n else math.nan, n)


@dataclass(frozen=True)
class DriverStats:
    car_index: int
    car_id: str
    team_id: str
    driver_id: str
    driver_code: str
    n: int
    n_classified: int
    mean_position: Estimate          # over classified finishes
    median_position: Estimate
    best_position: float
    worst_position: float
    p_win: Estimate
    p_podium: Estimate
    p_points: Estimate
    p_not_classified: Estimate
    p_retired: Estimate              # retired, or did not start
    expected_points: Estimate
    points_p10: Estimate
    race_time_s: Estimate            # over finishes on the lead lap


@dataclass(frozen=True)
class TeamStats:
    team_id: str
    constructors_points: Estimate
    median_points: Estimate
    points_p10: Estimate
    points_p90: Estimate
    best_points: float
    worst_points: float
    p_win: Estimate                  # either car wins
    p_any_podium: Estimate
    p_both_points: Estimate
    p_both_classified: Estimate
    p_any_retired: Estimate


def _extreme(x: np.ndarray, how) -> float:
    return float(how(x)) if x.size else math.nan


def driver_stats(classification: pd.DataFrame, entries: pd.DataFrame, confidence: float) -> list[DriverStats]:
    out = []
    n_sims = int(classification["sim"].nunique())
    by_car = dict(tuple(classification.groupby("car_index")))
    for row in entries.itertuples(index=False):
        rows = by_car[row.car_index]
        pos = rows["position"].astype("Float64")
        classified_pos = pos.dropna().to_numpy(dtype=float)
        points = rows["points"].to_numpy(dtype=float)
        status = rows["finish_status"]
        lead_lap = rows.loc[status == "FINISHED", "total_time_s"].to_numpy(dtype=float)
        out.append(DriverStats(
            car_index=int(row.car_index), car_id=str(row.car_id), team_id=str(row.team_id),
            driver_id=str(row.driver_id), driver_code=str(row.driver_code), n=n_sims,
            n_classified=int(classified_pos.size),
            mean_position=mean_interval(classified_pos, confidence),
            median_position=quantile_interval(classified_pos, 0.5, confidence),
            best_position=_extreme(classified_pos, np.min), worst_position=_extreme(classified_pos, np.max),
            p_win=wilson(int((pos == 1).sum()), n_sims, confidence),
            p_podium=wilson(int((pos <= 3).sum()), n_sims, confidence),
            p_points=wilson(int((points > 0).sum()), n_sims, confidence),
            p_not_classified=wilson(int(pos.isna().sum()), n_sims, confidence),
            p_retired=wilson(int(status.isin([RETIRED, DNS]).sum()), n_sims, confidence),
            expected_points=mean_interval(points, confidence),
            points_p10=quantile_interval(points, 0.1, confidence),
            race_time_s=mean_interval(lead_lap, confidence),
        ))
    return out


def team_table(classification: pd.DataFrame, entries: pd.DataFrame, team_id: str) -> pd.DataFrame:
    """Per simulation: the team's points, best position, scorers, classified and retired cars."""
    cars = entries.loc[entries["team_id"] == team_id, "car_index"].tolist()
    rows = classification[classification["car_index"].isin(cars)]
    rows = rows.assign(scored=rows["points"] > 0, stopped=rows["finish_status"].isin([RETIRED, DNS]))
    return rows.groupby("sim").agg(points=("points", "sum"), best=("position", "min"), scorers=("scored", "sum"),
                                   classified=("classified", "sum"), retired=("stopped", "sum"), cars=("points", "size"))


def team_stats(classification: pd.DataFrame, entries: pd.DataFrame, team_id: str, confidence: float) -> TeamStats:
    t = team_table(classification, entries, team_id)
    n = len(t)
    points, best = t["points"].to_numpy(dtype=float), t["best"].astype("Float64")

    def share(mask) -> Estimate:
        return wilson(int(mask.sum()), n, confidence)

    return TeamStats(
        team_id=team_id, constructors_points=mean_interval(points, confidence),
        median_points=quantile_interval(points, 0.5, confidence), points_p10=quantile_interval(points, 0.1, confidence),
        points_p90=quantile_interval(points, 0.9, confidence),
        best_points=_extreme(points, np.max), worst_points=_extreme(points, np.min),
        p_win=share(best == 1), p_any_podium=share(best <= 3), p_both_points=share(t["scorers"] == t["cars"]),
        p_both_classified=share(t["classified"] == t["cars"]), p_any_retired=share(t["retired"] > 0),
    )
