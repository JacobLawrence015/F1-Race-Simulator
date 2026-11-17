"""Tyre costs from the plans teams chose (MATHS.md 14; DECISIONS.md D-054; RISKS.md R-26).

The lap-time fits (`estimation.racepace`, pooled in `estimation.v1`) give the soft compound the lowest wear
of the three. The model's best plan therefore finished on softs at every 2026 race, while teams mostly ran
MEDIUM to HARD. Teams know their tyres far better than a fit to filtered lap times can, so their choices
are treated as evidence about the costs.

**Cost of a plan** at race j, with a linear wear curve as model v1 selects:

    cost = mu_j x sum over stints of (o_role x n + s_j x k_role x n (n - 1) / 2)
           + the stop losses + b_first

- `o_role` is the compound offset against HARD and `k_role` its wear per lap of age, both as fractions of
  the race's lap time `mu_j`. A stint of n laps on new tyres has ages 0 to n - 1.
- `s_j` is the race's wear severity, log-normal with median 1 and sd `sigma` (log scale). It is not
  known before a race, so a prediction mixes over it. It is what lets one set of costs give one-stop
  races and two-stop races.
- A stop at the end of lap l costs `loss_j(l)`: the lane loss plus the median stationary time, less
  (lap ratio - 1) x the bypass time if lap l is under a Safety Car or VSC, as the engine has it
  (`config/model_v2.yaml`), and nothing at a red flag, where tyres are changed for free.
- The lane loss is the race's median pit-lane time minus the offset b, pooled as model v3 pools it
  (`estimation.pits.estimate_pits`): the median over races of each race's median (pit-lane time minus
  lap-based lane loss), races with at least 3 measured stops, shrunk toward a prior. The lap-based loss of
  a single race is too noisy (at Albert Park its middle half runs from -2 to 18 s); the pit-lane time is
  steady.
- `b_first` is a preference, in seconds, for the compound a car starts on (MEDIUM and SOFT against HARD).
  The stint costs do not depend on the order of the stints, but teams mostly start on the softer
  compound: better launch grip, and the option of a cheap early stop under a Safety Car. It shapes plan
  choice only; it is not a lap-time cost.

The cost is linear in theta = (o_MEDIUM, o_SOFT, k_HARD, k_MEDIUM, k_SOFT) and b for a given s_j.

**Choice model.** Each car's plan is drawn from every legal plan (the engine's plan set: at most
`max_stops` stops, stints of at least `min_stint` laps, at least two compounds) with

    P(plan | s_j) proportional to exp(-cost / T)

T sets how closely teams follow the cheapest plan. The scale is fixed by the stop loss, which is
measured in seconds: the trade between one more stop and fresher tyres is what reveals the wear.

**Fit** (`fit_choice`): maximum a posteriori over the earlier races' real plans, with the cars of a race
sharing its severity, integrated by Gauss-Hermite quadrature:
- theta kept in the order the compounds are designed in: a softer compound is never slower when new
  (o_SOFT <= o_MEDIUM <= 0) and never wears less (0 <= k_HARD <= k_MEDIUM <= k_SOFT). Without this, the
  fits on a few early races gave the hard a negative wear (Suzuka) and the medium and soft offsets
  slower than the hard (Hungaroring);
- normal priors on theta centred on the lap-time fit's values (sds in the config);
- a normal prior on b centred on 0;
- a normal prior on log sigma;
- T free.

**Which plans count** (`plan_choices`):
- Full-distance cars on dry tyres only.
- The stop laps come from the pit-stop table, the compound order from the stints. OpenF1's stint
  boundaries are wrong at some races (Albert Park, Marina Bay); the pit-stop laps agree with the lap
  table.
- A pit-lane entry of a minute or more is a red-flag suspension. It is a free tyre change if the car's
  stints say it changed tyres there.
- A red flag before lap `min_stint` restarts the plan: the race is counted from the restart.
- A car is left out if it stopped before lap 4 (mostly repairs after lap-1 damage), if its stints and
  stops disagree, or if its plan is outside the engine's plan set.
- A race where more than a quarter of the starters used wet-weather tyres is left out.

Reasons for leaving a car out are counted.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from itertools import product

import numpy as np
import pandas as pd

from f1sim.data.asof import DataView
from f1sim.estimation.incidents import neutral_periods

ROLES = ("HARD", "MEDIUM", "SOFT")
THETA = ("offset.MEDIUM", "offset.SOFT", "wear.HARD", "wear.MEDIUM", "wear.SOFT")
START = ("start.MEDIUM", "start.SOFT")
PARAMS = THETA + START + ("log_temperature", "log_severity_sd", "stop_premium")
MIN_STOP_LAP = 4
MAX_WET_SHARE = 0.25
RED_FLAG_LANE_S = 60.0       # a longer pit-lane entry is a red-flag suspension
NODES = 9                    # Gauss-Hermite nodes for the severity

Plan = tuple[tuple[str, int | None], ...]


# --- plan sets ----------------------------------------------------------------------------------------

def _stint_features(roles, lengths) -> tuple[np.ndarray, np.ndarray]:
    """(offset features (..., 2), wear features (..., 3)) of plans with these stint roles and lengths."""
    shape = np.broadcast(*lengths).shape
    xo, xw = np.zeros(shape + (2,)), np.zeros(shape + (3,))
    for r, n in zip(roles, lengths):
        n = np.broadcast_to(np.asarray(n, dtype=float), shape)
        if r != "HARD":
            xo[..., ROLES.index(r) - 1] += n
        xw[..., ROLES.index(r)] += n * (n - 1) / 2
    return xo, xw


def _start_features(first: str) -> np.ndarray:
    return np.array([first == "MEDIUM", first == "SOFT"], dtype=float)


@dataclass(frozen=True)
class PlanSet:
    """Every legal plan of an n-lap race, as arrays (one row per plan)."""

    n_laps: int
    seq: np.ndarray          # index into `sequences`
    s1: np.ndarray           # first stop lap
    s2: np.ndarray           # second stop lap, 0 for a one-stop plan
    xo: np.ndarray           # (P, 2) laps on MEDIUM, SOFT
    xw: np.ndarray           # (P, 3) wear sums on HARD, MEDIUM, SOFT
    xb: np.ndarray           # (P, 2) starts on MEDIUM, SOFT
    sequences: tuple[tuple[str, ...], ...]

    @property
    def stops(self) -> np.ndarray:
        return (self.s1 > 0).astype(int) + (self.s2 > 0).astype(int)

    def plan(self, i: int) -> Plan:
        roles = self.sequences[int(self.seq[i])]
        ends = [int(self.s1[i])] + ([int(self.s2[i])] if len(roles) == 3 else [])
        return tuple(zip(roles, [*ends, None]))

    def stop_cost(self, loss_by_lap: np.ndarray) -> np.ndarray:
        """Each plan's stop losses; `loss_by_lap[l]` is the loss of a stop at the end of lap l."""
        return loss_by_lap[self.s1] + np.where(self.s2 > 0, loss_by_lap[self.s2], 0.0)

    def index_of(self, plan: Plan) -> int | None:
        roles = tuple(r for r, _ in plan)
        if roles not in self.sequences:
            return None
        ends = [e for _, e in plan[:-1]]
        mask = (self.seq == self.sequences.index(roles)) & (self.s1 == ends[0]) & \
               (self.s2 == (ends[1] if len(ends) > 1 else 0))
        hit = np.flatnonzero(mask)
        return int(hit[0]) if hit.size else None


def plan_set(n_laps: int, *, min_stint: int, max_stops: int) -> PlanSet:
    L, m = n_laps, min_stint
    seqs, cols = [], []
    for r1, r2 in product(ROLES, repeat=2):
        s = np.arange(m, L - m + 1)
        if r1 == r2 or not s.size:
            continue
        seqs.append((r1, r2))
        xo, xw = _stint_features([r1, r2], [s, L - s])
        cols.append((np.full(s.size, len(seqs) - 1), s, np.zeros(s.size, dtype=int), xo, xw,
                     np.tile(_start_features(r1), (s.size, 1))))
    if max_stops >= 2:
        for r1, r2, r3 in product(ROLES, repeat=3):
            if len({r1, r2, r3}) < 2:
                continue
            a, b = np.meshgrid(np.arange(m, L - 2 * m + 1), np.arange(2 * m, L - m + 1), indexing="ij")
            ok = (b - a) >= m
            a, b = a[ok], b[ok]
            if not a.size:
                continue
            seqs.append((r1, r2, r3))
            xo, xw = _stint_features([r1, r2, r3], [a, b - a, L - b])
            cols.append((np.full(a.size, len(seqs) - 1), a, b, xo, xw, np.tile(_start_features(r1), (a.size, 1))))
    if not seqs:
        raise ValueError(f"no legal plan with stints of at least {min_stint} laps in a {n_laps}-lap race")
    seq, s1, s2, xo, xw, xb = (np.concatenate(c) for c in zip(*cols))
    return PlanSet(L, seq, s1, s2, xo, xw, xb, tuple(seqs))


_PLAN_SETS: dict[tuple[int, int, int], PlanSet] = {}


def cached_plan_set(n_laps: int, *, min_stint: int, max_stops: int) -> PlanSet:
    key = (n_laps, min_stint, max_stops)
    if key not in _PLAN_SETS:
        _PLAN_SETS[key] = plan_set(n_laps, min_stint=min_stint, max_stops=max_stops)
    return _PLAN_SETS[key]


# --- facts ----------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class NeutralCosts:
    """How a neutralised stop is cheaper, as in the engine (`config/model_v2.yaml`)."""

    bypass_s: float
    sc_ratio: float
    vsc_ratio: float


@dataclass(frozen=True)
class PlanChoices:
    """One earlier race's real plans that count (module docstring)."""

    event_id: str
    n_laps: int                                   # counted from the restart after an early red flag
    mu_s: float                                   # typical green lap
    lane_s: float                                 # median pit-lane time of the race's stops
    stationary_s: float                           # median stationary time of its green-flag stops
    offsets_s: tuple[float, ...]                  # per measured green stop: pit-lane time - lap-based loss
    neutral_ratio: tuple[float, ...]              # per lap 0..n_laps: 1 green, else the SC or VSC lap ratio
    red_laps: tuple[int, ...]                     # laps (from the restart) ending at a red flag
    plans: tuple[tuple[Plan, int], ...]           # (plan, cars)
    dropped: dict[str, int] = field(default_factory=dict)
    restart_lap: int = 0
    bypass_s: float = 25.0

    @property
    def cars(self) -> int:
        return sum(c for _, c in self.plans)

    def green_loss(self, offset_s: float) -> float:
        return float(self.lane_s - offset_s + self.stationary_s)

    def loss_by_lap(self, offset_s: float) -> np.ndarray:
        """The loss of a stop at the end of each lap 0..n_laps, given the pooled lane-time offset."""
        ratio = np.array(self.neutral_ratio)
        out = np.maximum(0.0, self.green_loss(offset_s) - (ratio - 1.0) * self.bypass_s)
        out[list(self.red_laps)] = 0.0
        return out


def pooled_offset(choices: list[PlanChoices], prior: tuple[float, float]) -> float:
    """b, as model v3 pools it: the median over races (with at least 3 measured stops) of each race's median
    (pit-lane time - lap-based lane loss), shrunk toward the prior (value, weight in races)."""
    per_race = [float(np.median(c.offsets_s)) for c in choices if len(c.offsets_s) >= 3]
    b0, w = prior
    if not per_race:
        return float(b0)
    return float((np.median(per_race) * len(per_race) + b0 * w) / (len(per_race) + w))


def _typical_lap(laps: pd.DataFrame) -> float:
    pit = laps["is_pit_in"].fillna(False).astype(bool) | laps["is_pit_out"].fillna(False).astype(bool)
    ok = laps[laps["lap_time_s"].notna() & ~pit & (laps["lap_number"] > 1)]
    per = ok.groupby("driver_id")["lap_time_s"].median()
    return float(per.median()) if len(per) else float("nan")


def plan_choices(view: DataView, event_id: str, neutral_costs: NeutralCosts, *, min_stint: int,
                 max_stops: int) -> PlanChoices:
    from f1sim.estimation.pits import stop_facts

    sid = f"{event_id}:R"
    res = view.table("results", session_id=sid)
    n = int(res["laps_completed"].max())
    st = view.table("stints", session_id=sid)
    pits = view.table("pit_stops", session_id=sid)
    mu = _typical_lap(view.table("laps", session_id=sid))
    periods = neutral_periods(view.table("race_control", session_id=sid))
    pf = stop_facts(view, event_id).stops
    lanes = pits["lane_time_s"].astype(float)
    ok = lanes < RED_FLAG_LANE_S
    lane = float(lanes[ok].median()) if ok.any() else float("nan")
    stat = float(pd.to_numeric(pf["stationary_s"], errors="coerce").median())
    measured = pf[pf["lane_s"].notna() & pf["lane_loss_s"].notna()]
    offsets = tuple(float(x) for x in (measured["lane_s"] - measured["lane_loss_s"]))
    starters = st["driver_id"].nunique()
    wet = st.loc[~st["compound_role"].isin(ROLES), "driver_id"].nunique()

    def empty(reason: str) -> PlanChoices:
        return PlanChoices(event_id, n, mu, lane, stat, offsets, (), (), (), {reason: int(len(res))},
                           bypass_s=neutral_costs.bypass_s)

    if starters and wet / starters > MAX_WET_SHARE:
        return empty("wet race")
    if not (np.isfinite(lane) and np.isfinite(stat) and np.isfinite(mu)):
        return empty("no pit-lane or stationary times")
    ratio = np.ones(n + 1)
    reds = sorted({lap for kind, lap, *_ in periods if kind == "RED"})
    for kind, lap, length, *_ in periods:
        if kind in ("SC", "VSC"):
            r = neutral_costs.sc_ratio if kind == "SC" else neutral_costs.vsc_ratio
            for l in range(lap, min(n, lap + length - 1) + 1):
                ratio[l] = max(ratio[l], r)
    restart = max([r for r in reds if r < min_stint], default=0)
    dropped: dict[str, int] = {}

    def drop(reason: str) -> None:
        dropped[reason] = dropped.get(reason, 0) + 1

    counts: dict[Plan, int] = {}
    for d in res.loc[res["laps_completed"] >= n - 1, "driver_id"]:
        g = st[st["driver_id"] == d].sort_values("stint_number")
        if g.empty:
            drop("no stints"); continue
        if not g["compound_role"].isin(ROLES).all():
            drop("wet-weather tyres"); continue
        own = pits[pits["driver_id"] == d]
        own_lane = own["lane_time_s"].astype(float)
        real = sorted(int(x) for x in own.loc[~(own_lane >= RED_FLAG_LANE_S), "lap_number"])
        red = sorted(int(x) for x in own.loc[own_lane >= RED_FLAG_LANE_S, "lap_number"])
        roles = [str(r) for r in g["compound_role"]]
        if len(roles) - 1 == len(real) + len(red):
            changes = sorted(real + red)
        elif len(roles) - 1 == len(real):
            changes = real
        else:
            drop("stints and stops disagree"); continue
        if any(x < MIN_STOP_LAP for x in real):
            drop("stop before lap 4"); continue
        if restart:
            if changes and changes[0] <= restart:   # the free change at the early red flag starts the plan
                changes, roles = changes[1:], roles[1:]
            changes = [c - restart for c in changes]
        if len(changes) > max_stops:
            drop(f"more than {max_stops} stops"); continue
        if len(set(roles)) < 2:
            drop("one compound"); continue
        bounds = [0, *changes, n - restart]
        if any(b - a < min_stint for a, b in zip(bounds[:-1], bounds[1:])):
            drop(f"stint under {min_stint} laps"); continue
        plan = tuple(zip(roles, [*changes, None]))
        counts[plan] = counts.get(plan, 0) + 1
    return PlanChoices(event_id, n - restart, mu, lane, stat, offsets, tuple(float(x) for x in ratio[restart:]),
                       tuple(r - restart for r in reds if restart < r <= n),
                       tuple(sorted(counts.items(), key=lambda x: -x[1])), dropped, restart, neutral_costs.bypass_s)


# --- fit ------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class ChoicePrior:
    mean: dict[str, float]           # every parameter; log_temperature's is only the starting value
    sd: dict[str, float]             # parameters with a prior


@dataclass(frozen=True)
class ChoiceFit:
    values: dict[str, float]         # PARAMS
    races: int
    cars: int
    log_lik: float                   # marginal log-likelihood of the real plans used, at the fit
    converged: bool
    prior: ChoicePrior
    lane_offset_s: float = float("nan")

    @property
    def theta(self) -> dict[str, float]:
        return {k: self.values[k] for k in THETA}

    @property
    def temperature_s(self) -> float:
        return float(np.exp(self.values["log_temperature"]))

    @property
    def severity_sd(self) -> float:
        return float(np.exp(self.values["log_severity_sd"]))


@dataclass(frozen=True)
class _Design:
    mu: float
    xo: np.ndarray
    xw: np.ndarray
    xb: np.ndarray
    sc: np.ndarray           # stop losses per plan
    ns: np.ndarray           # stops per plan
    ro: np.ndarray           # real plans, one row per car
    rw: np.ndarray
    rb: np.ndarray
    rs: np.ndarray
    rn: np.ndarray


def _design(c: PlanChoices, offset_s: float, min_stint: int, max_stops: int) -> _Design | None:
    if not c.plans:
        return None
    ps = cached_plan_set(c.n_laps, min_stint=min_stint, max_stops=max_stops)
    idx = []
    for plan, k in c.plans:
        i = ps.index_of(plan)
        if i is not None:
            idx += [i] * k
    if not idx:
        return None
    idx = np.array(idx)
    sc = ps.stop_cost(c.loss_by_lap(offset_s))
    ns = ps.stops.astype(float)
    return _Design(c.mu_s, ps.xo, ps.xw, ps.xb, sc, ns, ps.xo[idx], ps.xw[idx], ps.xb[idx], sc[idx], ns[idx])


_GH_X, _GH_W = np.polynomial.hermite_e.hermegauss(NODES)
_GH_LOGW = np.log(_GH_W / _GH_W.sum())
N_PARAMS = len(PARAMS)
SCALE = np.array([1e3] * len(THETA) + [1.0] * (N_PARAMS - len(THETA)))   # theta in thousandths
I_T, I_SIG, I_PREM = PARAMS.index("log_temperature"), PARAMS.index("log_severity_sd"), PARAMS.index("stop_premium")


def _race_terms(v: np.ndarray, d: _Design) -> tuple[float, np.ndarray]:
    """(marginal log-likelihood of the race's real plans, its gradient in PARAMS)."""
    o, k, b = v[0:2], v[2:5], v[5:7]
    T, sig, prem = np.exp(v[I_T]), np.exp(v[I_SIG]), v[I_PREM]
    base = d.mu * (d.xo @ o) + d.sc + d.xb @ b + prem * d.ns
    wear = d.mu * (d.xw @ k)
    rbase = d.mu * (d.ro @ o) + d.rs + d.rb @ b + prem * d.rn
    rwear = d.mu * (d.rw @ k)
    C = len(rbase)
    ell, grads = np.empty(NODES), np.empty((NODES, N_PARAMS))
    for q, xi in enumerate(_GH_X):
        s = np.exp(sig * xi)
        u = -(base + s * wear) / T
        top = u.max()
        w = np.exp(u - top)
        z = w.sum()
        p = w / z
        ur = -(rbase + s * rwear) / T
        ell[q] = float(ur.sum() - C * (top + np.log(z)))
        # the gradient of each term is (sum over the real plans) - C x (expectation over the plan set)
        g = np.empty(N_PARAMS)
        g[0:2] = -(d.mu / T) * (d.ro.sum(axis=0) - C * (p @ d.xo))
        g[2:5] = -(d.mu * s / T) * (d.rw.sum(axis=0) - C * (p @ d.xw))
        g[5:7] = -(1.0 / T) * (d.rb.sum(axis=0) - C * (p @ d.xb))
        g[I_T] = float(-ur.sum() - C * (p @ -u))                                  # d u / d log T = -u
        g[I_SIG] = float(-(s * xi * sig / T) * (rwear.sum() - C * (p @ wear)))    # d s / d log sigma = s xi sigma
        g[I_PREM] = float(-(1.0 / T) * (d.rn.sum() - C * (p @ d.ns)))
        grads[q] = g
    a = ell + _GH_LOGW
    top = a.max()
    r = np.exp(a - top)
    return float(top + np.log(r.sum())), (r / r.sum()) @ grads


# theta = ORDER @ eta, eta >= 0: (-o_MEDIUM, o_MEDIUM - o_SOFT, k_HARD, k_MEDIUM - k_HARD, k_SOFT - k_MEDIUM)
ORDER = np.array([[-1, 0, 0, 0, 0], [-1, -1, 0, 0, 0], [0, 0, 1, 0, 0], [0, 0, 1, 1, 0], [0, 0, 1, 1, 1]], dtype=float)


def _to_eta(theta: np.ndarray) -> np.ndarray:
    """The nearest eta >= 0, coordinate by coordinate."""
    return np.maximum(0.0, np.linalg.solve(ORDER, theta))


def _unpack(z: np.ndarray, free: np.ndarray, fixed: np.ndarray) -> np.ndarray:
    """Model parameters from the optimiser's vector (eta in thousandths, then the rest)."""
    w = z / SCALE
    v = np.where(free, w, fixed)
    if free[0]:
        v[:5] = ORDER @ w[:5]
    return v


def _objective(z: np.ndarray, designs: list[_Design], prior: ChoicePrior, free: np.ndarray, fixed: np.ndarray
               ) -> tuple[float, np.ndarray]:
    v = _unpack(z, free, fixed)
    ll, grad = 0.0, np.zeros(N_PARAMS)
    for d in designs:
        a, g = _race_terms(v, d)
        ll += a
        grad += g
    pen, pgrad = 0.0, np.zeros(N_PARAMS)
    for i, name in enumerate(PARAMS):
        if name in prior.sd:
            dz = (v[i] - prior.mean[name]) / prior.sd[name]
            pen += 0.5 * dz * dz
            pgrad[i] = dz / prior.sd[name]
    total = -grad + pgrad
    total[:5] = ORDER.T @ total[:5]
    return -ll + pen, total * free / SCALE


BOUNDS = {"log_temperature": (float(np.log(0.2)), float(np.log(200.0))),
          "log_severity_sd": (float(np.log(0.01)), float(np.log(2.0)))}


_FITS: dict[tuple, ChoiceFit] = {}


def fit_choice(choices: list[PlanChoices], prior: ChoicePrior, *, min_stint: int, max_stops: int,
               offset_prior: tuple[float, float], free: tuple[str, ...] = PARAMS) -> ChoiceFit:
    """MAP fit (module docstring). Theta is fitted only as a whole (all five in `free`, kept in order) or
    not at all; other parameters not in `free` stay at `prior.mean`. With no usable plans, every parameter
    stays there (theta moved into order). `offset_prior`: b's prior (value, weight in races).

    Fits are remembered by their inputs, so the variants of a model share one fit."""
    from scipy.optimize import minimize

    key = (tuple(c.event_id for c in choices), tuple(sorted(prior.mean.items())), tuple(sorted(prior.sd.items())),
           min_stint, max_stops, tuple(offset_prior), tuple(free))
    if key in _FITS:
        return _FITS[key]
    offset = pooled_offset(choices, offset_prior)
    start = np.array([float(np.clip(prior.mean[k], *BOUNDS[k])) if k in BOUNDS else float(prior.mean[k])
                      for k in PARAMS])
    mask = np.array([k in free for k in PARAMS])
    if mask[:5].any() and not mask[:5].all():
        raise ValueError("theta is fitted as a whole or not at all")
    if mask[0]:
        start[:5] = ORDER @ _to_eta(start[:5])
    designs = [d for d in (_design(c, offset, min_stint, max_stops) for c in choices) if d is not None]
    cars = int(sum(len(d.rs) for d in designs))
    if not designs:
        out = ChoiceFit(dict(zip(PARAMS, start.tolist())), 0, 0, float("nan"), True, prior, offset)
    else:
        z0 = start * SCALE
        if mask[0]:
            z0[:5] = _to_eta(start[:5]) * SCALE[:5]
        bounds = [(0.0, None) if i < 5 and mask[0] else
                  (BOUNDS[k][0] * sc, BOUNDS[k][1] * sc) if k in BOUNDS and k in free else (None, None)
                  for i, (k, sc) in enumerate(zip(PARAMS, SCALE))]
        res = minimize(_objective, z0, args=(designs, prior, mask, start), jac=True, method="L-BFGS-B",
                       bounds=bounds, options={"maxiter": 2000})
        v = _unpack(res.x, mask, start)
        ll = sum(_race_terms(v, d)[0] for d in designs)
        out = ChoiceFit(dict(zip(PARAMS, v.tolist())), len(designs), cars, float(ll), bool(res.success), prior, offset)
    _FITS[key] = out
    return out


# --- prediction -----------------------------------------------------------------------------------------

def _base_and_wear(ps: PlanSet, fit: ChoiceFit, mu_s: float, loss_by_lap: np.ndarray, *, planning: bool
                   ) -> tuple[np.ndarray, np.ndarray]:
    v = np.array([fit.values[k] for k in PARAMS])
    base = mu_s * (ps.xo @ v[0:2]) + ps.stop_cost(loss_by_lap)
    if planning:
        base = base + ps.xb @ v[5:7] + v[I_PREM] * ps.stops
    return base, mu_s * (ps.xw @ v[2:5])


def plan_probabilities(ps: PlanSet, fit: ChoiceFit, mu_s: float, loss_by_lap: np.ndarray) -> np.ndarray:
    """P(plan) for every plan of the set, mixed over the severity."""
    base, wear = _base_and_wear(ps, fit, mu_s, loss_by_lap, planning=True)
    T, sig = fit.temperature_s, fit.severity_sd
    out = np.zeros(len(base))
    for xi, lw in zip(_GH_X, _GH_LOGW):
        u = -(base + np.exp(sig * xi) * wear) / T
        w = np.exp(u - u.max())
        out += np.exp(lw) * w / w.sum()
    return out


def plan_costs(ps: PlanSet, fit: ChoiceFit, mu_s: float, loss_by_lap: np.ndarray, *, severity: float = 1.0,
               planning: bool = True) -> np.ndarray:
    """Each plan's cost in seconds. `planning`: with the start preference and the stop premium (what teams
    choose by); without them, the clean-air race time the tyres and stops cost."""
    base, wear = _base_and_wear(ps, fit, mu_s, loss_by_lap, planning=planning)
    return base + severity * wear
