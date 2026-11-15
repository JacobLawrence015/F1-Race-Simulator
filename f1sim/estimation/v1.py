"""Model v1 (Stage 4a; DECISIONS.md D-044): race pace and tyres estimated walk-forward.

For race k, from the race-start view and the facts of earlier non-holdout races (`history`):

- **Pace.** Race k's qualifying gaps to the field median, as fractions, plus each team's and driver's
  qualifying-to-race correction learned from earlier races. A correction is the mean over races of
  (race-pace effect - qualifying gap), centred per race and shrunk toward 0 by empirical Bayes (MATHS.md
  1.2). In seconds: x the predicted median race lap.
- **Pace uncertainty.** The spread of exactly this prediction's errors on the earlier races, each
  predicted from the races before it (nested walk-forward), pooled with a weak prior. Drawn once per
  simulation, for the team and for the driver.
- **Compounds,** pooled by role (HARD, MEDIUM, SOFT within each event), not by C-number. Pirelli
  nominates softer C-numbers for gentler circuits, so a C-number pooled across circuits mixes the
  compound with the circuit's severity; the role is the nomination's own circuit grouping.
  - **Offsets.** MEDIUM and SOFT against HARD, as fractions, by weighted ridge regression toward a prior.
  - **Degradation.** The curve form is chosen by leave-one-stint-out cross-validation on the earlier
    races (`racepace.select_form`). Its coefficients per role are lap-weighted means over earlier races,
    shrunk toward the field-wide curve, which is itself shrunk toward a prior.
- **Lap-number trend** (fuel and track evolution together), from the earlier race fits. It sets the fuel
  effect: time per kg = -trend / burn (MATHS.md 4).
- **Lap noise** per driver, from earlier race residuals, shrunk toward the field value.
- **Reference lap.** The median-driver race pace (hard tyre, age 0, start fuel) over the median
  qualifying lap, from earlier races, x race k's median qualifying lap.
- **Strategy.** One common plan: the cheapest clean-air plan for the median car, with at most
  `max_stops` stops and two dry specifications. Plans that differ between cars come with the Stage 5
  rival policies.
- **Stationary pit time and overtaking** as in v0. Pit-lane loss is assumed.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import product
from pathlib import Path

import numpy as np

from f1sim.config.layers import LayeredParameters, Settings, read_yaml
from f1sim.config.regulations_loader import RegulationSet, load_regulations
from f1sim.data.asof import DataView
from f1sim.errors import ConfigError
from f1sim.estimation.history import RaceFacts, quali_fractions, usable, valid_quali
from f1sim.estimation.prerace import PreRace
from f1sim.estimation.racepace import select_form
from f1sim.estimation.v0 import overtaking_prior, stationary_times
from f1sim.models.params import Layer, Origin, Param, Status, Uncertainty
from f1sim.models.template import Entry, RaceTemplate, StintSpec, StrategySpec
from f1sim.models.tyre_curves import curve_value, n_coefficients

MODEL_V1_PATH = Path(__file__).resolve().parent.parent / "config" / "model_v1.yaml"
ROLES = ("HARD", "MEDIUM", "SOFT")


@dataclass(frozen=True)
class V1Config:
    model_version: str
    assumed: dict
    priors: dict
    min_stint_laps: int
    max_stops: int
    source: str

    def a(self, key: str) -> float:
        return float(self.assumed[key]["value"])

    def p(self, key: str) -> tuple[float, float]:
        return float(self.priors[key]["value"]), float(self.priors[key]["weight"])


def load_v1_config(path: Path | None = None) -> V1Config:
    path = Path(path or MODEL_V1_PATH)
    raw = read_yaml(path)
    try:
        return V1Config(str(raw["model_version"]), dict(raw["assumed"]), dict(raw["priors"]),
                        int(raw["strategy"]["min_stint_laps"]), int(raw["strategy"]["max_stops"]), f"config:{path.name}")
    except (KeyError, TypeError, ValueError) as exc:
        raise ConfigError(f"{path.name}: malformed ({exc})") from None


# --- pace -------------------------------------------------------------------------------------------

def race_pace_fractions(f: RaceFacts) -> tuple[dict[str, float], dict[str, float]]:
    """(team effect, driver-within-team effect) of a fitted race, as fractions of its median-driver pace."""
    fit = f.fit("linear")
    team = {t: e / fit.mu for t, e in fit.team_effect.items()}
    within = {d: (e - fit.team_effect[fit.driver_team[d]]) / fit.mu for d, e in fit.driver_effect.items()}
    return team, within


def deltas(f: RaceFacts) -> tuple[dict[str, float], dict[str, float]]:
    """Race pace minus qualifying gap, per team and per driver within team; each centred over the field."""
    qt, qd = f.quali_fractions()
    rt, rw = race_pace_fractions(f)
    team = {g: rt[g] - qt[g] for g in rt if g in qt}
    drv = {d: rw[d] - (qd[d] - qt[f.driver_team[d]]) for d in rw if d in qd and f.driver_team[d] in qt}
    for out in (team, drv):
        if out:
            m = float(np.mean(list(out.values())))
            for key in out:
                out[key] -= m
    return team, drv


def eb_shrink(groups: dict[str, list[float]]) -> dict[str, float]:
    """Each group's mean, shrunk toward 0 by empirical Bayes: B = tau^2 / (tau^2 + s^2 / n)."""
    groups = {g: v for g, v in groups.items() if v}
    k = len(groups)
    n_tot = sum(len(v) for v in groups.values())
    if k < 2 or n_tot - k < 1:
        return {g: 0.0 for g in groups}
    means = {g: float(np.mean(v)) for g, v in groups.items()}
    s2 = sum((x - means[g]) ** 2 for g, v in groups.items() for x in v) / (n_tot - k)
    tau2 = max(0.0, float(np.var(list(means.values()), ddof=1)) - float(np.mean([s2 / len(v) for v in groups.values()])))
    return {g: (tau2 / (tau2 + s2 / len(groups[g])) if tau2 > 0 else 0.0) * means[g] for g in groups}


VARIANTS = {
    # name: (qualifying-to-race corrections, sprint-weekend update). D-045 declares them before their results.
    "v1": (True, False),
    "v1b": (False, False),
    "v1c": (True, True),
    "v1d": (False, True),
}


def pace_corrections(history: list[RaceFacts], *, enabled: bool = True) -> tuple[dict[str, float], dict[str, float]]:
    if not enabled:
        return {}, {}
    team: dict[str, list[float]] = {}
    drv: dict[str, list[float]] = {}
    for f in history:
        dt, dd = deltas(f)
        for g, v in dt.items():
            team.setdefault(g, []).append(v)
        for d, v in dd.items():
            drv.setdefault(d, []).append(v)
    return eb_shrink(team), eb_shrink(drv)


def pace_sd(history: list[RaceFacts], prior_team: tuple[float, float], prior_driver: tuple[float, float],
            *, corrections: bool = True) -> tuple[float, float, int, int]:
    """Calibrated sd (fractions) of the team and driver pace predictions, from nested walk-forward errors."""
    et, ed = [], []
    for j in range(len(history)):
        ct, cd = pace_corrections(history[:j], enabled=corrections)
        dt, dd = deltas(history[j])
        et += [v - ct.get(g, 0.0) for g, v in dt.items()]
        ed += [v - cd.get(d, 0.0) for d, v in dd.items()]

    def pool(errors: list[float], prior: tuple[float, float]) -> float:
        sd0, w = prior
        return float(np.sqrt((float(np.sum(np.square(errors))) + w * sd0 * sd0) / (len(errors) + w)))

    return pool(et, prior_team), pool(ed, prior_driver), len(et), len(ed)


def sprint_deltas(view: DataView, event_id: str, driver_team: dict[str, str]
                  ) -> tuple[dict[str, float], dict[str, float], int]:
    """At a sprint weekend: the sprint's race pace minus the sprint-qualifying gap, per team and per driver
    within team, centred (fractions). Both sessions end before the Grand Prix starts. Empty if unusable."""
    from f1sim.estimation.laps import representative_laps
    from f1sim.estimation.racepace import fit_race
    from f1sim.errors import LeakageError, MissingDataError

    try:
        laps = view.table("laps", session_id=f"{event_id}:S")
        sq = view.table("laps", session_id=f"{event_id}:SQ")
    except LeakageError:
        return {}, {}, 0
    if not len(laps) or not len(sq):
        return {}, {}, 0
    rep = representative_laps(f"{event_id}:S", laps, view.table("stints", session_id=f"{event_id}:S"),
                              view.table("race_control", session_id=f"{event_id}:S"), race=True)
    try:
        fit = fit_race(f"{event_id}:S", rep.laps, driver_team)
    except MissingDataError:
        return {}, {}, 0
    best = sq[sq["lap_time_s"].notna()].groupby("driver_id")["lap_time_s"].min().astype(float).to_dict()
    qt, qd = quali_fractions(best, driver_team)
    rt = {t: e / fit.mu for t, e in fit.team_effect.items()}
    rw = {d: (e - fit.team_effect[fit.driver_team[d]]) / fit.mu for d, e in fit.driver_effect.items()}
    team = {g: rt[g] - qt[g] for g in rt if g in qt}
    drv = {d: rw[d] - (qd[d] - qt[driver_team[d]]) for d in rw if d in qd and driver_team.get(d) in qt}
    for out in (team, drv):
        if out:
            m = float(np.mean(list(out.values())))
            for key in out:
                out[key] -= m
    return team, drv, fit.n_laps


# --- tyres, trend, noise ----------------------------------------------------------------------------

def _roles_used(f: RaceFacts, fit) -> dict[str, str]:
    """Role -> C-number for the roles whose compound this race's fit has."""
    return {r: c for r, c in f.nominations.items() if c in fit.compound_offset}


def role_offsets(history: list[RaceFacts], prior: tuple[float, float]) -> tuple[dict[str, float], int]:
    """MEDIUM and SOFT offsets against HARD, as fractions of lap time, by weighted ridge toward the prior.

    Pooling is by role, not C-number. Pirelli nominates softer C-numbers for gentler circuits, so a C-number
    pooled across circuits mixes compound with circuit severity (D-044)."""
    step, w0 = prior
    unknown = ("MEDIUM", "SOFT")
    A = np.eye(2) * w0
    b = w0 * np.array([step, 2 * step])
    laps = 0
    for f in history:
        fit = f.fit("linear")
        used = _roles_used(f, fit)
        names = [r for r in ROLES if r in used]
        for i, ra in enumerate(names):
            for rb in names[i + 1:]:
                x = np.array([(1.0 if ra == u else 0.0) - (1.0 if rb == u else 0.0) for u in unknown])
                y = (fit.compound_offset[used[ra]] - fit.compound_offset[used[rb]]) / fit.mu
                w = float(min(fit.deg_laps.get(used[ra], 0), fit.deg_laps.get(used[rb], 0)))
                A += w * np.outer(x, x)
                b += w * x * y
                laps += int(w)
    sol = np.linalg.solve(A, b)
    return {"HARD": 0.0, "MEDIUM": float(sol[0]), "SOFT": float(sol[1])}, laps


def _prior_coefs(form: str, slope: float) -> np.ndarray:
    if form.startswith("exp_"):
        return np.array([slope * float(form.split("_")[1])])   # k1 (exp(a/s) - 1) has slope k1/s at a = 0
    return np.array([slope] + [0.0] * (n_coefficients(form) - 1))


def deg_curves(history: list[RaceFacts], form: str, prior: tuple[float, float]
               ) -> tuple[dict[str, np.ndarray], np.ndarray, dict[str, int]]:
    """Curve coefficients per role (fractions of lap time), shrunk toward the field curve (all roles),
    which is shrunk toward the prior."""
    slope, w0 = prior
    prior_vec = _prior_coefs(form, slope)
    per: dict[str, list[tuple[np.ndarray, float]]] = {}
    for f in history:
        fit = f.fit(form)
        for r, c in _roles_used(f, fit).items():
            per.setdefault(r, []).append((np.array(fit.deg[c]) / fit.mu, float(fit.deg_laps[c])))
    total_w = sum(w for v in per.values() for _, w in v)
    field = (sum(w * x for v in per.values() for x, w in v) + w0 * prior_vec) / (total_w + w0)
    out, laps = {}, {}
    for r, v in per.items():
        w = sum(wi for _, wi in v)
        out[r] = (sum(wi * x for x, wi in v) + w0 * field) / (w + w0)
        laps[r] = int(w)
    return out, field, laps


def trend_fraction(history: list[RaceFacts], prior: tuple[float, float]) -> float:
    p0, w0 = prior
    vals = [f.fit("linear").trend_s_per_lap / f.fit("linear").mu for f in history]
    return float((sum(vals) + w0 * p0) / (len(vals) + w0))


def reference_ratio(history: list[RaceFacts], prior: tuple[float, float]) -> float:
    p0, w0 = prior
    vals = [f.fit("linear").mu / f.quali_median for f in history if np.isfinite(f.quali_median)]
    return float((sum(vals) + w0 * p0) / (len(vals) + w0))


def lap_noise(history: list[RaceFacts], drivers: tuple[str, ...], prior: tuple[float, float]) -> dict[str, float]:
    p0, w0 = prior
    race_medians, per = [], {}
    for f in history:
        fit = f.fit("linear")
        vals = {d: s / fit.mu for d, s in fit.residual_sd.items() if np.isfinite(s)}
        if vals:
            race_medians.append(float(np.median(list(vals.values()))))
        for d, v in vals.items():
            per.setdefault(d, []).append(v)
    field = (sum(race_medians) + w0 * p0) / (len(race_medians) + w0)
    return {d: (sum(per.get(d, [])) + 2.0 * field) / (len(per.get(d, [])) + 2.0) for d in drivers}


# --- strategy ---------------------------------------------------------------------------------------

def best_plan(n_laps: int, roles: tuple[str, ...], offset_s: dict[str, float], curve_s: dict[str, np.ndarray],
              stop_loss_s: float, *, min_stint: int, max_stops: int) -> tuple[tuple[tuple[str, int | None], ...], float]:
    """The cheapest clean-air plan for one car, using at least two different compounds.

    A stint of n laps costs sum over ages 0..n-1 of (offset + curve). Each stop costs `stop_loss_s`.
    """
    cum = {r: np.concatenate([[0.0], np.cumsum(offset_s[r] + curve_s[r][:n_laps])]) for r in roles}
    best: tuple[float, tuple] | None = None
    L, m = n_laps, min_stint
    for r1, r2 in product(roles, repeat=2):
        if r1 == r2:
            continue
        s = np.arange(m, L - m + 1)
        if s.size:
            cost = cum[r1][s] + cum[r2][L - s] + stop_loss_s
            i = int(np.argmin(cost))
            cand = (float(cost[i]), ((r1, int(s[i])), (r2, None)))
            best = cand if best is None or cand[0] < best[0] else best
    if max_stops >= 2:
        for r1, r2, r3 in product(roles, repeat=3):
            if len({r1, r2, r3}) < 2:
                continue
            s1 = np.arange(m, L - 2 * m + 1)[:, None]
            s2 = np.arange(2 * m, L - m + 1)[None, :]
            ok = (s2 - s1) >= m
            if not ok.any():
                continue
            cost = cum[r1][s1] + cum[r2][np.clip(s2 - s1, 0, L)] + cum[r3][np.clip(L - s2, 0, L)] + 2 * stop_loss_s
            cost = np.where(ok, cost, np.inf)
            i, j = np.unravel_index(int(np.argmin(cost)), cost.shape)
            cand = (float(cost[i, j]), ((r1, int(s1[i, 0])), (r2, int(s2[0, j])), (r3, None)))
            best = cand if best is None or cand[0] < best[0] else best
    if best is None:
        raise ConfigError(f"no legal plan with stints of at least {min_stint} laps in a {n_laps}-lap race")
    return best[1], best[0]


# --- assembly ---------------------------------------------------------------------------------------

@dataclass(frozen=True)
class V1Prediction:
    """Point predictions, for the component metrics (validation.components)."""

    ref_lap0_s: float                     # median car, HARD, age 0, start fuel (lap 0)
    trend_s_per_lap: float
    car_offset_s: dict[str, float]        # team -> s, relative to the field median
    driver_offset_s: dict[str, float]     # driver -> s, within team
    car_sd_s: float
    driver_sd_s: float
    role_c: dict[str, str]
    offset_s: dict[str, float]            # role -> s, HARD = 0
    form: str
    coefs_s: dict[str, tuple[float, ...]]   # role -> curve coefficients in seconds
    plan: tuple[tuple[str, int | None], ...]
    history_rounds: tuple[int, ...]


@dataclass(frozen=True)
class V1Inputs:
    template: RaceTemplate
    layers: LayeredParameters
    regulations: RegulationSet
    notes: tuple[str, ...]
    prediction: V1Prediction


def _p(name, value, units, status, origin, layer, source, evidence, *, sd=None, n=None, snap=None) -> Param:
    return Param(name=name, value=value, units=units, status=status, origin=origin, layer=layer, source=source,
                 uncertainty=Uncertainty("normal", sd=sd) if sd is not None else None, sample_size=n,
                 evidence=evidence, snapshot_id=snap)


def build_inputs_v1(view: DataView, pre: PreRace, settings: Settings, history: list[RaceFacts], *,
                    config: V1Config | None = None, variant: str = "v1") -> V1Inputs:
    if variant not in VARIANTS:
        raise ConfigError(f"unknown model v1 variant {variant!r} (known: {', '.join(VARIANTS)})")
    use_corr, use_sprint = VARIANTS[variant]
    cfg = config or load_v1_config()
    snap = view.snapshot_id
    hist = sorted(usable(history), key=lambda f: f.round)
    rounds = tuple(f.round for f in hist)
    notes = list(pre.notes)
    if len(hist) < len(history):
        notes.append(f"{len(history) - len(hist)} earlier race(s) had too few representative laps to fit")
    regs = load_regulations(pre.season, pre.race_start.date(), pre.event_id)
    src = f"model v1 from {len(hist)} earlier race(s), snapshot {snap}"
    est = Status.ESTIMATED if hist else Status.ASSUMED
    E, D = Layer.ESTIMATED, Layer.DEFAULT

    # qualifying at race k
    penalty = cfg.a("no_qualifying_time_penalty_s")
    best = pre.quali_best_s.copy()
    if np.all(np.isnan(best)):
        raise ConfigError(f"{pre.event_id}: no qualifying times; model v1 cannot set pace")
    valid = valid_quali(dict(zip(pre.driver_ids, best)))
    slow = [d for d, t in zip(pre.driver_ids, best) if np.isfinite(t) and d not in valid]
    if slow:
        notes.append(f"qualifying 'best' over 107% of the median, treated as no time: {', '.join(slow)}")
    best = np.array([valid.get(d, np.nan) for d in pre.driver_ids])
    filled = np.where(np.isnan(best), np.nanmax(best) + penalty, best)
    driver_team = dict(zip(pre.driver_ids, pre.team_ids))
    qt, qd = quali_fractions(dict(zip(pre.driver_ids, filled)), driver_team)
    q_median = float(np.median(filled))

    ratio = reference_ratio(hist, cfg.p("race_to_quali_ratio"))
    ref0 = ratio * q_median
    ct, cd = pace_corrections(hist, enabled=use_corr)
    sd_t, sd_d, n_t, n_d = pace_sd(hist, cfg.p("team_pace_sd_frac"), cfg.p("driver_pace_sd_frac"),
                                   corrections=use_corr)
    if use_sprint:
        st, sdv, s_laps = sprint_deltas(view, pre.event_id, driver_team)
        if st:
            w = cfg.a("sprint_weight")
            ct = {g: (1 - w) * ct.get(g, 0.0) + w * st.get(g, ct.get(g, 0.0)) for g in set(ct) | set(st)}
            cd = {d: (1 - w) * cd.get(d, 0.0) + w * sdv.get(d, cd.get(d, 0.0)) for d in set(cd) | set(sdv)}
            notes.append(f"sprint update: {s_laps} representative sprint laps, weight {w}")
    teams = sorted(set(pre.team_ids))
    car = {g: (qt[g] + ct.get(g, 0.0)) * ref0 for g in teams}
    drv = {d: (qd[d] - qt[driver_team[d]] + cd.get(d, 0.0)) * ref0 for d in pre.driver_ids}

    # tyres
    nom = view.table("compound_nominations", event_id=pre.event_id)
    if len(nom):
        role_c = {r: str(nom.iloc[0][r.lower()]) for r in ROLES}
    else:
        role_c = {"HARD": "C3", "MEDIUM": "C4", "SOFT": "C5"}
        notes.append("no compound nominations readable: C3/C4/C5 assumed")
    offsets_frac, step_laps = role_offsets(hist, cfg.p("compound_step_frac"))
    offset = {r: offsets_frac[r] * ref0 for r in ROLES}
    form, _ = select_form([f.cv for f in hist if f.cv]) if hist else ("linear", {})
    curves, field_curve, deg_laps = deg_curves(hist, form, cfg.p("deg_frac_per_lap"))
    coefs = {r: tuple(float(x) * ref0 for x in curves.get(r, field_curve)) for r in ROLES}

    # trend and fuel
    trend = trend_fraction(hist, cfg.p("trend_frac_per_lap")) * ref0
    start_kg = cfg.a("fuel_start_mass_kg")
    burn = (start_kg - 1.0) / pre.n_laps
    tpk = max(0.0, -trend / burn)
    ref_engine = ref0 + trend - tpk * start_kg
    noise = lap_noise(hist, pre.driver_ids, cfg.p("lap_noise_frac"))

    # pit stops and strategy
    stops = stationary_times(view, (1.5, 6.0))
    stationary = {}
    for g in teams:
        own = stops.loc[stops["team_id"] == g, "stationary_time_s"]
        stationary[g] = (float(own.median()), int(len(own))) if len(own) else (cfg.a("pit_stationary_fallback_s"), 0)
    lane = cfg.a("pit_lane_loss_s")
    ages = np.arange(pre.n_laps + 41, dtype=float)
    curve_s = {r: curve_value(ages, form, coefs[r]) for r in ROLES}
    plan, _ = best_plan(pre.n_laps, ROLES, offset, curve_s, lane + float(np.median([s for s, _ in stationary.values()])),
                        min_stint=cfg.min_stint_laps, max_stops=cfg.max_stops)

    # parameters
    from f1sim.config.energy import energy_params

    defaults: list[Param] = list(regs.params.values()) + energy_params()
    estimated: list[Param] = []
    qsrc = f"snapshot:{snap}#qualifying/{pre.event_id}:Q + {src}"
    for g in teams:
        estimated.append(_p(f"pace.car_offset_s.{g}", round(car[g], 4), "s", est, Origin.DERIVED, E, qsrc,
                            f"qualifying gap {qt[g]:+.5f} + correction {ct.get(g, 0.0):+.5f} (fractions) x "
                            f"{ref0:.3f} s; sd from {n_t} walk-forward team errors", sd=round(sd_t * ref0, 4),
                            n=len(hist), snap=snap))
    for d in pre.driver_ids:
        estimated.append(_p(f"pace.driver_offset_s.{d}", round(drv[d], 4), "s", est, Origin.DERIVED, E, qsrc,
                            f"within-team qualifying gap + correction {cd.get(d, 0.0):+.5f}; sd from {n_d} "
                            "walk-forward driver errors", sd=round(sd_d * ref0, 4), n=len(hist), snap=snap))
        estimated.append(_p(f"pace.lap_noise_sd_s.{d}", round(noise[d] * ref0, 4), "s", est, Origin.DERIVED, E, src,
                            "robust residual spread in earlier races, shrunk toward the field", snap=snap))
    estimated.append(_p("pace.reference_lap_s", round(ref_engine, 4), "s", est, Origin.DERIVED, E, src,
                        f"median qualifying lap {q_median:.3f} s x race ratio {ratio:.4f} = {ref0:.3f} s at start "
                        f"fuel; minus the fuel term ({tpk:.4f} s/kg x {start_kg} kg) plus one lap of trend", snap=snap))
    for r in ROLES:
        estimated.append(_p(f"tyre.{r}.offset_s", round(offset[r], 4), "s", est, Origin.DERIVED, E, src,
                            f"{r} ({role_c[r]}) against HARD, pooled by role over {step_laps} laps", snap=snap))
        estimated.append(_p(f"tyre.{r}.deg_form", form, "form", est, Origin.DERIVED, E, src,
                            "leave-one-stint-out cross-validation on earlier races" if hist else "no history: linear",
                            snap=snap))
        estimated.append(_p(f"tyre.{r}.deg_coefs", tuple(round(x, 6) for x in coefs[r]), "s", est, Origin.DERIVED, E,
                            src, f"{r} role, pooled over {deg_laps.get(r, 0)} laps, shrunk toward the field curve",
                            n=deg_laps.get(r, 0), snap=snap))
    for g in teams:
        defaults.append(_p(f"tyre.deg_multiplier.{g}", 1.0, "ratio", Status.ASSUMED, Origin.DEFAULT, D, cfg.source,
                           "team degradation multipliers are not estimated in v1"))
    defaults.append(_p("fuel.start_mass_kg", start_kg, "kg", Status.ASSUMED, Origin.DEFAULT, D,
                       f"{cfg.source}#fuel_start_mass_kg", cfg.assumed["fuel_start_mass_kg"]["why"]))
    defaults.append(_p("fuel.burn_kg_per_lap", round(burn, 6), "kg/lap", Status.ASSUMED, Origin.DEFAULT, D, cfg.source,
                       f"(start mass - 1 kg) / {pre.n_laps} laps"))
    estimated.append(_p("fuel.time_per_kg_s", round(tpk, 6), "s/kg", est, Origin.DERIVED, E, src,
                        f"-trend / burn; trend {trend:+.4f} s/lap (fuel and track evolution together)", snap=snap))
    defaults.append(_p("pit.lane_loss_s", lane, "s", Status.ASSUMED, Origin.DEFAULT, D, f"{cfg.source}#pit_lane_loss_s",
                       cfg.assumed["pit_lane_loss_s"]["why"]))
    for g in teams:
        value, n = stationary[g]
        if n:
            estimated.append(_p(f"pit.stationary_s.{g}", round(value, 3), "s", Status.ESTIMATED, Origin.DERIVED, E,
                                f"snapshot:{snap}#pit_stops (earlier races)", f"median of {n} race stop(s)", n=n, snap=snap))
        else:
            defaults.append(_p(f"pit.stationary_s.{g}", value, "s", Status.ASSUMED, Origin.DEFAULT, D, cfg.source,
                               "no earlier stops"))
    defaults.append(_p("traffic.min_gap_s", cfg.a("min_gap_s"), "s", Status.ASSUMED, Origin.DEFAULT, D, cfg.source,
                       cfg.assumed["min_gap_s"]["why"]))
    defaults.append(_p("start.grid_slot_gap_s", cfg.a("grid_slot_gap_s"), "s", Status.ASSUMED, Origin.DEFAULT, D,
                       cfg.source, cfg.assumed["grid_slot_gap_s"]["why"]))
    prior, how = overtaking_prior(pre.circuit_id)
    units = {"overtake.p_max": "probability", "overtake.steepness_per_s": "1/s", "overtake.threshold_s": "s"}
    for name, value in prior.items():
        estimated.append(Param(name, value, units[name], Status.ASSUMED, Origin.USER_SUPPLIED, E,
                               "config:priors/overtaking_user_supplied.yaml", evidence=how))
    if pre.sector_m is not None:
        total = sum(pre.sector_m)
        frac = (round(pre.sector_m[0] / total, 6), round(pre.sector_m[1] / total, 6))
        estimated.append(_p("circuit.sector_fraction", (frac[0], frac[1], round(1 - frac[0] - frac[1], 6)), "fraction",
                            Status.MEASURED, Origin.FIA_DOCUMENT, E, f"snapshot:{snap}#circuits/{pre.event_id}",
                            "FIA circuit map", snap=snap))
    else:
        defaults.append(_p("circuit.sector_fraction", (0.333334, 0.333333, 0.333333), "fraction", Status.ASSUMED,
                           Origin.DEFAULT, D, cfg.source, "no sector lengths: equal thirds"))
    estimated.append(_p("circuit.lap_length_m", pre.lap_length_m, "m", Status.MEASURED, Origin.FIA_DOCUMENT, E,
                        f"snapshot:{snap}#events/{pre.event_id}", "FIA circuit map", snap=snap))

    stints = tuple(StintSpec(r, end) for r, end in plan)
    entries = tuple(Entry(c, t, d, k) for c, t, d, k in zip(pre.car_ids, pre.team_ids, pre.driver_ids, pre.driver_codes))
    order = sorted(range(pre.n), key=lambda i: int(pre.grid_slot[i]))
    plan_id = "v1-" + "-".join(r.lower() for r, _ in plan)
    template = RaceTemplate(
        event_id=pre.event_id, event_name=pre.name, season=pre.season, round=pre.round, circuit_id=pre.circuit_id,
        race_start=pre.race_start, n_laps=pre.n_laps, entries=entries, grid=tuple(pre.car_ids[i] for i in order),
        grid_kind="official", compounds=ROLES, compound_is_dry=(True, True, True),
        strategies=tuple(StrategySpec(c, plan_id, 0, stints) for c in pre.car_ids),
        primary_team_id=settings.primary_team_id,
        primary_driver_ids=tuple(d for d in settings.primary_driver_ids if d in pre.driver_ids),
        synthetic=False, dataset_id=snap,
    )
    prediction = V1Prediction(ref0, trend, car, drv, sd_t * ref0, sd_d * ref0, role_c, offset, form, coefs, plan, rounds)
    notes.append(f"v1: {len(hist)} earlier race(s); curve {form}; plan {'-'.join(r for r, _ in plan)} "
                 f"(stops on lap(s) {', '.join(str(e) for _, e in plan if e)})")
    return V1Inputs(template, LayeredParameters(tuple(defaults), tuple(estimated)), regs, tuple(notes), prediction)
