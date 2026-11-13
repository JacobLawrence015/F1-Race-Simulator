"""Component metrics (MATHS.md 17; DECISIONS.md D-046): how well a model's lap-time terms predict a race.

Model-agnostic. A model's point parameters give a `RaceConfig`. Each representative lap of the race is
then predicted with the engine's own clean-air formula, from the lap's actual driver, compound, tyre age
and lap number:

    reference + car + driver + compound offset + degradation(age) + time per kg x fuel(lap)

Strategy and traffic are not tested here; the race-level metrics cover them. Race k's laps are read
only after the race, through the scoring view.

Metrics, in seconds:
- `lap_mae`, `lap_rmse`, `lap_bias` over representative laps;
- `lap_mae_debiased`, after removing the race's mean error, which shows the relative structure;
- `stint_mae`, from each stint's mean predicted and actual lap, after removing the race's mean error;
- `team_pace_mae`, from each team's predicted race-pace offset against the offset fitted after the race,
  both centred over the teams;
- `deg_slope_mae`, from the predicted mean slope over ages 0 to 15 for each compound used, against the
  linear slope fitted after the race.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from f1sim.estimation.history import RaceFacts
from f1sim.models.race import RaceConfig
from f1sim.models.template import RaceTemplate

COMPONENT_METRICS = ("lap_mae", "lap_rmse", "lap_bias", "lap_mae_debiased", "stint_mae", "team_pace_mae",
                     "deg_slope_mae")
SLOPE_AGES = 15


def _deg(cfg: RaceConfig, car: int, comp: int | None, age: np.ndarray) -> np.ndarray:
    if comp is None:
        return np.zeros_like(age)
    t = cfg.tyres
    if t.deg_table_s is not None:
        return t.deg_table_s[car, comp, np.minimum(age.astype(np.int64), t.deg_table_s.shape[2] - 1)]
    return t.deg_s_per_lap[car, comp] * age


def predicted_laps(cfg: RaceConfig, template: RaceTemplate, facts: RaceFacts) -> pd.DataFrame:
    """Representative laps of the race with a `pred_s` column (drivers not in the template are dropped)."""
    laps = facts.rep.laps
    index = {e.driver_id: i for i, e in enumerate(template.entries)}
    role_of_c = {c: r for r, c in facts.nominations.items()}
    comp_index = {r: k for k, r in enumerate(cfg.tyres.compounds)}
    df = laps[laps["driver_id"].isin(index)].copy()
    if not len(df):
        return df.assign(pred_s=pd.Series(dtype=float))
    car = df["driver_id"].map(index).to_numpy()
    age = df["tyre_age"].to_numpy(dtype=float)
    lap = df["lap_number"].to_numpy(dtype=float)
    comps = [comp_index.get(role_of_c.get(c, ""), None) for c in df["compound"]]
    p, f = cfg.pace, cfg.fuel
    pred = p.reference_lap_s + p.car_offset_s[car] + p.driver_offset_s[car]
    pred = pred + np.array([cfg.tyres.offset_s[i, k] if k is not None else 0.0 for i, k in zip(car, comps)])
    pred = pred + np.array([_deg(cfg, i, k, np.array([a]))[0] for i, k, a in zip(car, comps, age)])
    pred = pred + f.time_per_kg_s[car] * (f.start_kg[car] - f.burn_kg_per_lap[car] * (lap - 1))
    return df.assign(pred_s=pred)


def component_metrics(cfg: RaceConfig, template: RaceTemplate, facts: RaceFacts) -> dict[str, float]:
    out = {m: float("nan") for m in COMPONENT_METRICS}
    df = predicted_laps(cfg, template, facts)
    if len(df) < 20:
        return out
    err = df["pred_s"].to_numpy() - df["lap_time_s"].to_numpy(dtype=float)
    bias = float(err.mean())
    out.update(lap_mae=float(np.mean(np.abs(err))), lap_rmse=float(np.sqrt(np.mean(err * err))), lap_bias=bias,
               lap_mae_debiased=float(np.mean(np.abs(err - bias))))
    stint = df.assign(err=err - bias).groupby(["driver_id", "stint_number"])["err"].mean()
    out["stint_mae"] = float(np.mean(np.abs(stint.to_numpy())))
    if "linear" in facts.fits:
        fit = facts.fit("linear")
        teams = sorted(set(fit.team_effect) & {e.team_id for e in template.entries})
        pred_team = {}
        for t in teams:
            idx = [i for i, e in enumerate(template.entries) if e.team_id == t]
            pred_team[t] = float(np.mean(cfg.pace.car_offset_s[idx] + cfg.pace.driver_offset_s[idx]))
        if len(teams) >= 2:
            a = np.array([pred_team[t] for t in teams]); a -= a.mean()
            b = np.array([fit.team_effect[t] for t in teams]); b -= b.mean()
            out["team_pace_mae"] = float(np.mean(np.abs(a - b)))
        role_of_c = {c: r for r, c in facts.nominations.items()}
        comp_index = {r: k for k, r in enumerate(cfg.tyres.compounds)}
        ages = np.arange(SLOPE_AGES + 1, dtype=float)
        errs = []
        for c, coefs in fit.deg.items():
            k = comp_index.get(role_of_c.get(c, ""), None)
            curve = np.median([_deg(cfg, i, k, ages) for i in range(cfg.cars.n)], axis=0)
            slope = float(np.polyfit(ages, curve, 1)[0])
            errs.append(abs(slope - coefs[0]))
        if errs:
            out["deg_slope_mae"] = float(np.mean(errs))
    return out
