"""Plans that differ between cars, for model v4 (MATHS.md 14; DECISIONS.md D-053).

**Base plans.** Every legal clean-air plan for the median car is costed as in model v1 (`estimation.v1.best_plan`):
- up to `max_stops` stops, stints of at least `min_stint` laps, at least two compounds;
- a stint of n laps costs the sum over ages 0..n-1 of (compound offset + degradation curve);
- each stop costs the lane loss plus the median stationary time.

The cheapest plan is the base plan. The cheapest plan with the other number of stops is the alternative.

**Variation, from the earlier 2026 races** (`stop_facts`, `estimate_variation`):
- **Stop-lap spread.** Each car's green-flag first stop, minus the race's median first stop, as a fraction of
  race distance. Pooled as a robust sd (1.4826 x the median absolute value), shrunk toward a prior.
- **Other stop count.** The share of full-distance cars whose number of green-flag stops differs from the
  race's most common count, with a beta prior.

**The menu.**
- The base plan's compound sequence, with each stop lap moved by up to three sds; the weights are normal
  in the move, and together come to 1 - p_alt.
- The alternative plan, likewise, with weight p_alt.
- Moves that break the minimum stint are left out. Weights below `min_weight` are dropped, and the rest
  renormalised.

Each car draws its plan from the menu per simulation, from its own RIVAL_POLICY stream
(`experiments.assemble`).

**Why not a temperature on plan cost.** The first design drew plans with P proportional to exp(-cost / T),
with T fitted to the real plans' regret under the model's costs. Real 2026 plans sat 15-44 s from the model's
best plan, further than the average legal plan, so the fit ran to its upper bound. The model's clean-air
costs do not rank plans the way teams do (D-053).
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import product

import numpy as np

from f1sim.data.asof import DataView
from f1sim.estimation.incidents import neutral_periods

Plan = tuple[tuple[str, int | None], ...]


def stint_costs(n_laps: int, roles: tuple[str, ...], offset_s: dict[str, float], curve_s: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """cum[role][k]: the cost of a k-lap stint on that role, k = 0..n_laps."""
    return {r: np.concatenate([[0.0], np.cumsum(offset_s[r] + curve_s[r][:n_laps])]) for r in roles}


def enumerate_plans(n_laps: int, roles: tuple[str, ...], offset_s: dict[str, float], curve_s: dict[str, np.ndarray],
                    stop_loss_s: float, *, min_stint: int, max_stops: int) -> list[tuple[float, Plan]]:
    """Every legal plan with its cost, cheapest first."""
    cum = stint_costs(n_laps, roles, offset_s, curve_s)
    L, m = n_laps, min_stint
    out: list[tuple[float, Plan]] = []
    for r1, r2 in product(roles, repeat=2):
        if r1 == r2:
            continue
        for s in range(m, L - m + 1):
            out.append((float(cum[r1][s] + cum[r2][L - s] + stop_loss_s), ((r1, s), (r2, None))))
    if max_stops >= 2:
        for r1, r2, r3 in product(roles, repeat=3):
            if len({r1, r2, r3}) < 2:
                continue
            for s1 in range(m, L - 2 * m + 1):
                for s2 in range(s1 + m, L - m + 1):
                    cost = cum[r1][s1] + cum[r2][s2 - s1] + cum[r3][L - s2] + 2 * stop_loss_s
                    out.append((float(cost), ((r1, s1), (r2, s2), (r3, None))))
    out.sort(key=lambda x: x[0])
    return out


def plan_cost(plan: Plan, n_laps: int, cum: dict[str, np.ndarray], stop_loss_s: float) -> float:
    cost, start = 0.0, 0
    for role, end in plan:
        stop = n_laps if end is None else end
        cost += float(cum[role][min(stop - start, n_laps)])
        start = stop
    return cost + stop_loss_s * (len(plan) - 1)


def encode(plan: Plan) -> str:
    """'MEDIUM@24,HARD': the role of each stint and the lap at the end of which the car pits."""
    return ",".join(role if end is None else f"{role}@{end}" for role, end in plan)


def decode(text: str) -> Plan:
    out = []
    for part in text.split(","):
        role, _, end = part.partition("@")
        out.append((role, int(end) if end else None))
    return tuple(out)


@dataclass(frozen=True)
class StopFacts:
    event_id: str
    first_stop_devs: tuple[float, ...]    # (first green stop - race median) / race laps, full-distance cars
    cars: int                             # full-distance cars with a known number of green stops
    other_count: int                      # of those, how many made a number of green stops other than the most common


def stop_facts(view: DataView, event_id: str) -> StopFacts:
    sid = f"{event_id}:R"
    res = view.table("results", session_id=sid)
    n_laps = int(res["laps_completed"].max())
    pits = view.table("pit_stops", session_id=sid)
    neutral = set()
    for kind, lap, length, *_ in neutral_periods(view.table("race_control", session_id=sid)):
        neutral.update(range(lap, lap + length))
    firsts, counts = [], []
    for d in res.loc[res["laps_completed"] >= n_laps - 1, "driver_id"]:
        laps = sorted(int(x) for x in pits.loc[pits["driver_id"] == d, "lap_number"] if int(x) > 3)
        green = [x for x in laps if x not in neutral]
        counts.append(len(green))
        if laps and laps[0] not in neutral:
            firsts.append(laps[0])
    devs = tuple((f - float(np.median(firsts))) / n_laps for f in firsts) if len(firsts) >= 3 else ()
    if counts:
        values, freq = np.unique(counts, return_counts=True)
        mode = int(values[np.argmax(freq)])
        other = sum(1 for c in counts if c != mode)
    else:
        other = 0
    return StopFacts(event_id, devs, len(counts), other)


def estimate_variation(facts: list[StopFacts], spread_prior: tuple[float, float],
                       other_prior: tuple[float, float]) -> tuple[float, float, int, int]:
    """(stop-lap spread as a fraction of race distance, P(other stop count), first stops used, cars used)."""
    devs = np.array([d for f in facts for d in f.first_stop_devs])
    s0, sw = spread_prior
    raw = 1.4826 * float(np.median(np.abs(devs))) if len(devs) else s0
    spread = float(np.sqrt((len(devs) * raw ** 2 + sw * s0 ** 2) / (len(devs) + sw)))
    q0, qw = other_prior
    cars = sum(f.cars for f in facts)
    other = (sum(f.other_count for f in facts) + q0 * qw) / (cars + qw)
    return spread, float(other), int(len(devs)), int(cars)


def _jittered(plan: Plan, n_laps: int, sd_laps: float, min_stint: int, total: float) -> dict[Plan, float]:
    """Plans with the same compounds and stop laps moved by up to three sds, with normal weights summing to `total`."""
    roles = [r for r, _ in plan]
    stops = [e for _, e in plan[:-1]]
    reach = max(0, int(np.ceil(3 * sd_laps)))
    grids = [range(max(min_stint, s - reach), min(n_laps - min_stint, s + reach) + 1) for s in stops]
    out = {}
    for laps in product(*grids):
        bounds = [0, *laps, n_laps]
        if any(b - a < min_stint for a, b in zip(bounds[:-1], bounds[1:])):
            continue
        z = sum(((x - s) / sd_laps) ** 2 for x, s in zip(laps, stops)) if sd_laps > 0 else 0.0
        out[tuple(zip(roles, [*laps, None]))] = float(np.exp(-0.5 * z))
    if not out:
        out = {plan: 1.0}
    norm = sum(out.values())
    return {p: total * w / norm for p, w in out.items()}


def build_menu(plans: list[tuple[float, Plan]], n_laps: int, spread_frac: float, p_other: float, *, min_stint: int,
               min_weight: float) -> tuple[tuple[str, ...], tuple[float, ...], Plan, Plan | None]:
    """(encoded plans, probabilities, base plan, alternative plan) (module docstring)."""
    base = plans[0][1]
    alt = next((p for _, p in plans if len(p) != len(base)), None)
    sd = spread_frac * n_laps
    weights = _jittered(base, n_laps, sd, min_stint, 1.0 - (p_other if alt else 0.0))
    if alt is not None:
        for p, w in _jittered(alt, n_laps, sd, min_stint, p_other).items():
            weights[p] = weights.get(p, 0.0) + w
    kept = {p: w for p, w in weights.items() if w >= min_weight}
    norm = sum(kept.values())
    ordered = sorted(kept.items(), key=lambda x: -x[1])
    return (tuple(encode(p) for p, _ in ordered), tuple(round(w / norm, 6) for _, w in ordered), base, alt)
