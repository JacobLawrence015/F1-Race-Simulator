"""Summary statistics with confidence intervals (MATHS.md section 15).

Probabilities: Wilson score interval. Means: t interval. Percentiles: plain sample percentiles (their
intervals arrive with the full aggregate report in Stage 7).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats as st


@dataclass(frozen=True)
class Estimate:
    value: float
    low: float
    high: float
    n: int


def wilson(k: int, n: int, confidence: float) -> Estimate:
    if n <= 0:
        return Estimate(math.nan, math.nan, math.nan, 0)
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
        return Estimate(math.nan, math.nan, math.nan, 0)
    m = float(x.mean())
    if n < 2:
        return Estimate(m, math.nan, math.nan, n)
    half = float(st.t.ppf(0.5 + confidence / 2, n - 1)) * float(x.std(ddof=1)) / math.sqrt(n)
    return Estimate(m, m - half, m + half, n)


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
    median_position: float
    best_position: float
    worst_position: float
    p_win: Estimate
    p_podium: Estimate
    p_points: Estimate
    p_not_classified: Estimate
    expected_points: Estimate
    points_p10: float
    race_time_s: Estimate            # over finishes on the lead lap


@dataclass(frozen=True)
class TeamStats:
    team_id: str
    constructors_points: Estimate
    points_p10: float
    p_win: Estimate                  # either car wins
    p_any_podium: Estimate
    p_both_points: Estimate


def driver_stats(classification: pd.DataFrame, entries: pd.DataFrame, confidence: float) -> list[DriverStats]:
    out = []
    n_sims = int(classification["sim"].nunique())
    for row in entries.itertuples(index=False):
        rows = classification[classification["car_index"] == row.car_index]
        pos = rows["position"].astype("Float64")
        classified_pos = pos.dropna().to_numpy(dtype=float)
        points = rows["points"].to_numpy(dtype=float)
        lead_lap = rows.loc[rows["finish_status"] == "FINISHED", "total_time_s"].to_numpy(dtype=float)
        out.append(DriverStats(
            car_index=int(row.car_index), car_id=str(row.car_id), team_id=str(row.team_id),
            driver_id=str(row.driver_id), driver_code=str(row.driver_code), n=n_sims,
            n_classified=int(classified_pos.size),
            mean_position=mean_interval(classified_pos, confidence),
            median_position=float(np.median(classified_pos)) if classified_pos.size else math.nan,
            best_position=float(classified_pos.min()) if classified_pos.size else math.nan,
            worst_position=float(classified_pos.max()) if classified_pos.size else math.nan,
            p_win=wilson(int((pos == 1).sum()), n_sims, confidence),
            p_podium=wilson(int((pos <= 3).sum()), n_sims, confidence),
            p_points=wilson(int((points > 0).sum()), n_sims, confidence),
            p_not_classified=wilson(int(pos.isna().sum()), n_sims, confidence),
            expected_points=mean_interval(points, confidence),
            points_p10=float(np.percentile(points, 10)) if points.size else math.nan,
            race_time_s=mean_interval(lead_lap, confidence),
        ))
    return out


def team_stats(classification: pd.DataFrame, entries: pd.DataFrame, team_id: str, confidence: float) -> TeamStats:
    cars = entries.loc[entries["team_id"] == team_id, "car_index"].tolist()
    rows = classification[classification["car_index"].isin(cars)]
    n_sims = int(classification["sim"].nunique())
    per_sim = rows.groupby("sim").agg(
        points=("points", "sum"),
        best=("position", "min"),
        scorers=("points", lambda p: int((p > 0).sum())),
    )
    points = per_sim["points"].to_numpy(dtype=float)
    best = per_sim["best"].astype("Float64")
    return TeamStats(
        team_id=team_id,
        constructors_points=mean_interval(points, confidence),
        points_p10=float(np.percentile(points, 10)) if points.size else math.nan,
        p_win=wilson(int((best == 1).sum()), n_sims, confidence),
        p_any_podium=wilson(int((best <= 3).sum()), n_sims, confidence),
        p_both_points=wilson(int((per_sim["scorers"] >= len(cars)).sum()), n_sims, confidence),
    )
