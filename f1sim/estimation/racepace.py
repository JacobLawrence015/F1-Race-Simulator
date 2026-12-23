"""Fit one race's representative laps (MATHS.md 1.4 and 3; DECISIONS.md D-044).

    lap_time = mu + a(driver) + b(compound) + f_compound(tyre age) + trend * lap_number + error

- `a` are driver effects. A team's effect is the mean of its drivers'. Both are reported relative to the
  field median driver.
- `b` are compound offsets relative to the hardest compound used. `f` is the degradation curve, one per
  compound, in one of the candidate forms below.
- `trend` is the lap-number trend. It combines falling fuel mass and track evolution, which race data
  cannot separate (MATHS.md 4).

Candidate curves (age `a`), each linear in its coefficients once its shape setting is fixed:
`linear` k1*a; `quadratic` k1*a + k2*a^2; `cliff_<c>` k1*a + k3*max(0, a - c);
`exp_<s>` k1*(exp(a/s) - 1).

Selection uses leave-one-stint-out cross-validation: each stint is predicted from a fit to all the
other stints of the race. The score is the RMSE over the held-out laps. Only drivers with at least two
stints can be held out. The simplest form within one standard error of the best is chosen
(`select_form`). This is done on earlier races only, never on the race being predicted.

This module is a descriptive fit of a completed race. Prediction is in `estimation.v1`.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from f1sim.errors import MissingDataError
from f1sim.models.tyre_curves import FORMS, SIMPLICITY, curve_columns, curve_value  # noqa: F401 (re-exported)


@dataclass(frozen=True)
class Design:
    X: np.ndarray
    drivers: tuple[str, ...]
    compounds: tuple[str, ...]          # hardest first (reference)
    form: str


def _design(df: pd.DataFrame, form: str, drivers: tuple[str, ...], compounds: tuple[str, ...]) -> np.ndarray:
    n = len(df)
    cols = [np.ones(n)]
    d = df["driver_id"].to_numpy()
    for drv in drivers[1:]:
        cols.append((d == drv).astype(float))
    c = df["compound"].to_numpy()
    for comp in compounds[1:]:
        cols.append((c == comp).astype(float))
    age = df["tyre_age"].to_numpy(dtype=float)
    for comp in compounds:
        mask = (c == comp).astype(float)
        cols += [mask * col for col in curve_columns(age, form)]
    cols.append(df["lap_number"].to_numpy(dtype=float))
    return np.column_stack(cols)


def _sorted_compounds(values) -> tuple[str, ...]:
    return tuple(sorted(set(values), key=lambda c: int(c[1:])))   # C1 (hardest) first


@dataclass(frozen=True)
class RaceFit:
    session_id: str
    form: str
    n_laps: int
    mu: float                               # lap time of the reference driver, hardest compound, age 0, lap 0
    driver_effect: dict[str, float]         # relative to the field median driver
    team_effect: dict[str, float]
    driver_team: dict[str, str]
    compound_offset: dict[str, float]       # relative to the hardest compound used
    deg: dict[str, tuple[float, ...]]       # curve coefficients per compound
    deg_laps: dict[str, int]
    trend_s_per_lap: float
    residual_sd: dict[str, float]           # per driver (robust: 1.4826 x median absolute deviation)
    residual_sd_all: float
    fastest_mu: float                       # mu + the fastest driver's effect (hardest compound, age 0, lap 0)
    cv: dict[str, tuple[float, float]] = field(default_factory=dict)   # form -> (cv mse, se of mse)


def _robust_sd(x: np.ndarray) -> float:
    return float(1.4826 * np.median(np.abs(x - np.median(x)))) if x.size else float("nan")


MIN_DRIVER_LAPS = 8   # a driver with fewer representative laps gets no effect (a damaged car, an early retirement)
COMPOUND_RIDGE = 5.0   # compound offsets are pulled toward 0 with the weight of 5 laps (D-044): enough to settle
                       # an offset the data cannot identify, too little to bias one they can (tests/test_stage4.py)


def _solve(X: np.ndarray, y: np.ndarray, n_drivers: int, n_compounds: int) -> np.ndarray:
    """Least squares with a ridge penalty on the compound-offset columns only.

    Without it a compound used by one team alone (a sprint, where nobody stops) is indistinguishable from
    that team's pace, and the split between them is arbitrary."""
    first = n_drivers                    # column 0 is the intercept, then n_drivers - 1 driver columns
    cols = range(first, first + n_compounds - 1)
    if n_compounds > 1:
        pen = np.zeros((n_compounds - 1, X.shape[1]))
        for row, col in enumerate(cols):
            pen[row, col] = np.sqrt(COMPOUND_RIDGE)
        X = np.vstack([X, pen])
        y = np.concatenate([y, np.zeros(n_compounds - 1)])
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    return beta


def fit_race(session_id: str, laps: pd.DataFrame, driver_team: dict[str, str], *, form: str = "linear",
             cross_validate: bool = False) -> RaceFit:
    """`laps`: representative laps with driver_id, compound, tyre_age, lap_number, lap_time_s, stint_number."""
    df = laps[laps["driver_id"].isin(driver_team)]
    counts = df["driver_id"].value_counts()
    df = df[df["driver_id"].isin(counts[counts >= MIN_DRIVER_LAPS].index)]
    if len(df) < 50 or df["driver_id"].nunique() < 5:
        raise MissingDataError(f"{session_id}: too few representative laps to fit ({len(df)})")
    drivers = tuple(sorted(df["driver_id"].unique()))
    compounds = _sorted_compounds(df["compound"])
    X = _design(df, form, drivers, compounds)
    y = df["lap_time_s"].to_numpy(dtype=float)
    beta = _solve(X, y, len(drivers), len(compounds))
    resid = y - X @ beta
    k = 1
    raw = {drivers[0]: 0.0}
    for drv in drivers[1:]:
        raw[drv] = float(beta[k]); k += 1
    offsets = {compounds[0]: 0.0}
    for comp in compounds[1:]:
        offsets[comp] = float(beta[k]); k += 1
    n_cols = len(curve_columns(np.zeros(1), form))
    deg = {}
    for comp in compounds:
        deg[comp] = tuple(float(v) for v in beta[k:k + n_cols]); k += n_cols
    trend = float(beta[k])
    med = float(np.median(list(raw.values())))
    effect = {d: v - med for d, v in raw.items()}
    teams = sorted({driver_team[d] for d in drivers})
    team_effect = {t: float(np.mean([effect[d] for d in drivers if driver_team[d] == t])) for t in teams}
    dvec = df["driver_id"].to_numpy()
    rsd = {d: _robust_sd(resid[dvec == d]) for d in drivers}
    out = RaceFit(
        session_id=session_id, form=form, n_laps=int(len(df)), mu=float(beta[0]) + med, driver_effect=effect,
        team_effect=team_effect, driver_team={d: driver_team[d] for d in drivers}, compound_offset=offsets, deg=deg,
        deg_laps={c: int((df["compound"] == c).sum()) for c in compounds}, trend_s_per_lap=trend,
        residual_sd=rsd, residual_sd_all=_robust_sd(resid), fastest_mu=float(beta[0]) + min(raw.values()),
    )
    if cross_validate:
        object.__setattr__(out, "cv", {f: cross_validate_form(df, f) for f in FORMS})
    return out


def cross_validate_form(df: pd.DataFrame, form: str) -> tuple[float, float]:
    """Leave-one-stint-out CV: (mean squared error over held-out laps, its standard error over stints)."""
    stints = df.groupby(["driver_id", "stint_number"]).size()
    per_driver = stints.groupby(level=0).size()
    eligible = [s for s in stints.index if per_driver[s[0]] >= 2]
    sq_err, weights = [], []
    # One design serves every fold: the held-out driver has another stint and the held-out compound must have other laps, so the
    # drivers and compounds left are always all of them.
    drivers, compounds = tuple(sorted(df["driver_id"].unique())), _sorted_compounds(df["compound"])
    X, y = _design(df, form, drivers, compounds), df["lap_time_s"].to_numpy(dtype=float)
    driver, stint_of, compound = df["driver_id"].to_numpy(), df["stint_number"].to_numpy(), df["compound"].to_numpy()
    for drv, stint in eligible:
        test = (driver == drv) & (stint_of == stint)
        if not set(compound[test]) <= set(compound[~test]):
            continue
        beta = _solve(X[~test], y[~test], len(drivers), len(compounds))
        e = y[test] - X[test] @ beta
        sq_err.append(float(np.mean(e * e)))
        weights.append(int(test.sum()))
    if not sq_err:
        return float("nan"), float("nan")
    se, w = np.array(sq_err), np.array(weights, dtype=float)
    mse = float(np.average(se, weights=w))
    return mse, float(np.std(se, ddof=1) / np.sqrt(se.size)) if se.size > 1 else float("nan")


def select_form(cvs: list[dict[str, tuple[float, float]]]) -> tuple[str, dict[str, float]]:
    """Pool CV results over races (sum of MSE, SE combined in quadrature) and pick the simplest form within
    one SE of the best. Returns the form and the pooled MSE per form."""
    pooled, ses = {}, {}
    for f in FORMS:
        vals = [cv[f] for cv in cvs if f in cv and np.isfinite(cv[f][0])]
        if not vals:
            continue
        pooled[f] = float(np.mean([v[0] for v in vals]))
        ses[f] = float(np.sqrt(np.nansum([v[1] ** 2 for v in vals])) / len(vals))
    if not pooled:
        return "linear", {}
    best = min(pooled, key=pooled.get)
    ok = [f for f in pooled if pooled[f] <= pooled[best] + ses[best]]
    return min(ok, key=lambda f: (SIMPLICITY[f], pooled[f])), pooled
