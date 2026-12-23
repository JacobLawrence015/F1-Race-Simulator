"""The strategy optimiser (brief 11.2, 11.3; MATHS.md 16; DECISIONS.md D-057).

For each set of tyre costs (`strategy.environment`), on common random numbers:

1. **Enumerate** every compound sequence of up to `max_stops` stops that meets the dry-specification rule and
   any tyre sets you imported, with stop laps on a coarse grid.
2. **Screen and halve.** Every plan is run on the same few simulations; the count doubles each round. A plan
   is dropped only when it is distinguishably worse than the best so far, simulation by simulation, and is not
   distinguishably better on another objective (points, a win, a podium). If more plans remain than the round's
   budget allows, the lowest are cut, and the round records how many.
3. **Refine** the best plans' stop laps, then search their contingency rules.
4. **Independent, then joint.** Steps 2 and 3 are done for each car with its teammate on the reference plan.
   The best few plans of each car are then paired, and the pairs are halved on the team's objective.
5. **The best at each stop count** (both cars on their best one-stop, or two-stop) is kept too, even when it is not
   competitive, because that is the comparison a strategist asks for.
6. **Final evaluation** of the finalists, the reference (also without its contingency rules) and your manual
   strategies, together, under every set of tyre costs, on **new random numbers**. The search picks plans partly for their luck on its own simulations;
   a fresh seed, derived from the master seed, keeps that luck out of the reported results.

The objective is a weighted sum over points, P(win) and P(podium): the car's own in independent mode, and in
joint mode the constructors' points and either car's win or podium. The default weight is 1 on points alone.

Everything follows from the master seed, for any number of workers.
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from itertools import product
from pathlib import Path
from typing import Callable

import numpy as np
from scipy.stats import t as student_t

from f1sim.config.layers import read_yaml
from f1sim.errors import ConfigError
from f1sim.strategy.environment import REFERENCE, Environment
from f1sim.strategy.evaluate import Evaluation, F
from f1sim.strategy.files import CarStrategy, Strategy
from f1sim.strategy.pool import Candidate, Plan, RacePool, candidate_of, evaluate_candidates, plan_of

OPTIMISER_PATH = Path(__file__).resolve().parent.parent / "config" / "optimiser.yaml"
METRICS = ("points", "win", "podium")
EXACT = "model plan, no rules"
FRONT = ("expected constructors' points", "points, 10th percentile", "P(either car wins)", "P(either car on the podium)")


@dataclass(frozen=True)
class SearchSettings:
    max_stops: int
    coarse_step_laps: int
    refine_step_laps: int
    screen_simulations: int
    search_simulations: int
    confidence: float
    round_budget_races: int
    refine_top: int
    rules_top: int
    joint_top: int
    distinct_laps: int
    finalists: int
    safety_car_min_stint_laps: tuple
    vsc_window_laps: tuple

    def __post_init__(self) -> None:
        for f in dataclasses.fields(self):
            v = getattr(self, f.name)
            if f.type == "int" and (not isinstance(v, int) or v < 1):
                raise ConfigError(f"optimiser: {f.name} must be a whole number >= 1")
        if self.max_stops > 2:
            raise ConfigError("optimiser: max_stops is at most 2")
        if self.search_simulations < self.screen_simulations or self.screen_simulations < 2:
            raise ConfigError("optimiser: search_simulations must be at least screen_simulations, which is at least 2")
        if not 0.5 < self.confidence < 1:
            raise ConfigError("optimiser: confidence must be between 0.5 and 1")


def load_settings(path: Path | None = None, **overrides) -> SearchSettings:
    path = Path(path or OPTIMISER_PATH)
    raw = {k: v["value"] for k, v in read_yaml(path).items()}
    raw = {k: tuple(v) if isinstance(v, list) else v for k, v in raw.items()}
    try:
        return SearchSettings(**{**raw, **{k: v for k, v in overrides.items() if v is not None}})
    except TypeError as exc:
        raise ConfigError(f"{path.name}: malformed ({exc})") from None


def parse_objective(text: str) -> dict[str, float]:
    """`points`, or weights such as `points=1,win=10`."""
    out = {}
    for part in text.split(","):
        name, sep, w = part.strip().partition("=")
        try:
            out[name] = float(w) if sep else 1.0
        except ValueError:
            raise ConfigError(f"objective weight {w!r} is not a number") from None
        if name not in METRICS or not out[name] > 0:
            raise ConfigError(f"objective must weight {', '.join(METRICS)} with numbers above 0; got {part.strip()!r}")
    return out


def metric(data: np.ndarray, name: str) -> np.ndarray:
    """(candidates, simulations) from (candidates, simulations, cars, FEATURES), over the cars given."""
    if name == "points":
        return data[..., F["points"]].sum(axis=-1)
    limit = 1 if name == "win" else 3
    with np.errstate(invalid="ignore"):
        return (data[..., F["position"]] <= limit).any(axis=-1).astype(float)


def final_seed(master_seed: int) -> int:
    return int(np.random.SeedSequence(master_seed, spawn_key=(0x57A7,)).generate_state(1, dtype=np.uint32)[0])


# --- the plans ------------------------------------------------------------------------------------------

def enumerate_plans(n_laps: int, compounds: tuple[str, ...], *, dry_specs: int, min_stint: int, max_stops: int, step: int,
                    sets: dict[str, int] | None = None) -> list[tuple[tuple[str, int | None], ...]]:
    """Every compound sequence that meets the rule and the new sets available (None: not known), with stops on a
    grid of `step` laps from `min_stint`."""
    grid = range(min_stint, n_laps - min_stint + 1, step)
    out = []
    for stops in range(1, max_stops + 1):
        for seq in product(compounds, repeat=stops + 1):
            if len(set(seq)) < dry_specs or (sets is not None and any(seq.count(c) > sets.get(c, 0) for c in seq)):
                continue
            for laps in product(grid, repeat=stops):
                if all(b - a >= min_stint for a, b in zip(laps[:-1], laps[1:])):
                    out.append(tuple(zip(seq, (*laps, None))))
    if not out:
        raise ConfigError(f"no plan with stints of at least {min_stint} laps fits {n_laps} laps and the tyres available")
    return out


def moved(plan: Plan, step: int, n_laps: int, min_stint: int) -> list[Plan]:
    """The plan with each stop moved by -step, 0 or +step laps, in every combination that keeps the stints legal."""
    ends = [e for _, e in plan.stints[:-1]]
    out = []
    for shift in product((-step, 0, step), repeat=len(ends)):
        laps = [e + d for e, d in zip(ends, shift)]
        bounds = [0, *laps, n_laps]
        if any(shift) and all(b - a >= min_stint for a, b in zip(bounds[:-1], bounds[1:])):
            out.append(dataclasses.replace(plan, stints=tuple(zip((c for c, _ in plan.stints), (*laps, None)))))
    return out


def distinct(a: Plan, b: Plan, laps: int) -> bool:
    if [c for c, _ in a.stints] != [c for c, _ in b.stints]:
        return True
    return any(abs(x - y) >= laps for (_, x), (_, y) in zip(a.stints[:-1], b.stints[:-1]))


# --- the search -----------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Round:
    tyres: str
    phase: str
    simulations: int
    tested: int
    kept: int
    cut_by_budget: int
    best: str
    best_value: float


@dataclass(frozen=True)
class Tested:
    """One plan in one round: what the optimiser's record keeps (strategy.records)."""

    tyres: str
    round: int                       # the round's place in `Optimisation.rounds`
    plans: Candidate
    simulations: int
    mean: float                      # the objective, over the round's simulations
    difference: float                # from the round's best plan, simulation by simulation
    low: float
    high: float
    outcome: str                     # kept, dropped (distinguishably worse) or cut (by the budget)


class Search:
    """Candidates' simulations under one set of tyre costs, kept so that none is run twice."""

    def __init__(self, pool: RacePool, env: str, seed: int, settings: SearchSettings, weights: dict[str, float],
                 rounds: list[Round], progress: Callable[[str], None], tested: list[Tested] | None = None) -> None:
        self.pool, self.env, self.seed, self.s, self.weights = pool, env, seed, settings, weights
        self.rounds, self.progress = rounds, progress
        self.tested = [] if tested is None else tested
        self.data: dict[Candidate, np.ndarray] = {}

    def ensure(self, cands: list[Candidate], n: int) -> None:
        todo: dict[int, list[Candidate]] = {}
        for c in cands:
            have = len(self.data[c]) if c in self.data else 0
            if have < n:
                todo.setdefault(have, []).append(c)
        for have, group in sorted(todo.items()):
            new, _ = self.pool.run(self.env, self.seed, group, have, n)
            for c, d in zip(group, new):
                self.data[c] = np.concatenate([self.data[c], d]) if have else d

    def values(self, cands: list[Candidate], n: int, cars: tuple[int, ...], name: str | None = None) -> np.ndarray:
        data = np.stack([self.data[c][:n] for c in cands])[:, :, list(cars)]
        if name is not None:
            return metric(data, name)
        return sum(w * metric(data, m) for m, w in self.weights.items())

    def paired(self, x: np.ndarray, best: int) -> tuple[np.ndarray, np.ndarray]:
        """(mean, half width) of each candidate's difference from candidate `best`, simulation by simulation (paired t)."""
        d, n = x - x[best], x.shape[1]
        return d.mean(axis=1), student_t.ppf(0.5 + self.s.confidence / 2, n - 1) * d.std(axis=1, ddof=1) / np.sqrt(n)

    def against(self, x: np.ndarray, best: int) -> tuple[np.ndarray, np.ndarray]:
        """(distinguishably worse, distinguishably better) than candidate `best`."""
        mean, half = self.paired(x, best)
        return mean + half < 0, mean - half > 0

    def halve(self, cands: list[Candidate], cars: tuple[int, ...], phase: str, start: int | None = None) -> list[Candidate]:
        """Successive halving (module docstring). Returns the survivors, best first."""
        alive = list(dict.fromkeys(cands))
        n = min(start or self.s.screen_simulations, self.s.search_simulations)
        while True:
            self.ensure(alive, n)
            x = self.values(alive, n, cars)
            mean = x.mean(axis=1)
            order = np.argsort(-mean, kind="stable")
            best = int(order[0])
            keep = ~self.against(x, best)[0]
            for m in METRICS:
                keep |= self.against(self.values(alive, n, cars, m), best)[1]
            ranked = [int(i) for i in order if keep[i]]
            nxt = min(2 * n, self.s.search_simulations)
            cap = max(1, self.s.round_budget_races // (nxt - n)) if nxt > n else len(ranked)
            cut = max(0, len(ranked) - cap)
            text = " / ".join(alive[best][k].text for k in cars)
            diff, half = self.paired(x, best)
            stay = set(ranked[:cap])
            self.tested += [Tested(self.env, len(self.rounds), c, n, float(mean[i]), float(diff[i]), float(diff[i] - half[i]),
                                   float(diff[i] + half[i]), "kept" if i in stay else "cut" if keep[i] else "dropped")
                            for i, c in enumerate(alive)]
            self.rounds.append(Round(self.env, phase, n, len(alive), len(ranked) - cut, cut, text, float(mean[best])))
            self.progress(f"  {phase:<24} {n:>4} simulations: {len(alive):>4} -> {len(ranked) - cut:<4}"
                          + (f" ({cut} cut by the budget)" if cut else "") + f" best {text} {mean[best]:.2f}")
            alive = [alive[i] for i in ranked[:cap]]
            if n >= self.s.search_simulations or len(alive) == 1:
                return alive
            n = nxt

    def shortlist(self, ranked: list[Candidate], car: int, size: int) -> list[Candidate]:
        out: list[Candidate] = []
        for c in ranked:
            if all(distinct(c[car], o[car], self.s.distinct_laps) for o in out):
                out.append(c)
            if len(out) == size:
                break
        return out

    def best_with_stops(self, stops: int, car: int, teammate: Candidate, phase: str, size: int = 24) -> Candidate | None:
        """The best plan with this many stops among those tried with the teammate and rules unchanged: the `size`
        highest over the first screen, halved."""
        tried = [c for c in self.data if c[car].stops == stops and c[car].rules == teammate[car].rules
                 and all(c[k] == teammate[k] for k in range(len(c)) if k != car)]
        if not tried:
            return None
        first = self.values(tried, self.s.screen_simulations, (car,)).mean(axis=1)
        top = [tried[i] for i in np.argsort(-first, kind="stable")[:size]]
        top += [c for c in tried if len(self.data[c]) >= self.s.search_simulations and c not in top]
        return self.halve(top, (car,), phase, 2 * self.s.screen_simulations)[0]

    def windows(self, best: Candidate, car: int) -> list[tuple[int, int]]:
        """Per stop of the best plan, the laps tested (same compounds and rules, teammate the same) that cannot be
        told apart from it."""
        same = [c for c in self.data if all(c[k] == best[k] for k in range(len(best)) if k != car)
                and c[car].rules == best[car].rules and [x for x, _ in c[car].stints] == [x for x, _ in best[car].stints]
                and len(self.data[c]) >= 4 * self.s.screen_simulations]
        ok = []
        for c in same:
            n = min(len(self.data[c]), len(self.data[best]))
            if not self.against(self.values([best, c], n, (car,)), 0)[0][1]:
                ok.append([e for _, e in c[car].stints[:-1]])
        return [(min(v), max(v)) for v in zip(*(ok or [[e for _, e in best[car].stints[:-1]]]))]


@dataclass(frozen=True)
class Found:
    """What the search found under one set of tyre costs."""

    independent: Candidate                       # each car's best with the teammate on the reference plan, combined
    pairs: tuple[Candidate, ...]                 # the finalists, best first
    by_stops: dict[int, Candidate]               # stop count -> both cars on their best plan with it
    windows: tuple[tuple[tuple[int, int], ...], ...]   # per car, per stop of the independent best


@dataclass(frozen=True)
class Optimisation:
    environments: dict[str, Environment]
    settings: SearchSettings
    weights: dict[str, float]
    mode: str
    master_seed: int
    final_seed: int
    found: dict[str, Found]
    rounds: tuple[Round, ...]
    candidates: dict[str, Candidate]             # name -> plans, in the final evaluation's order
    manual: tuple[str, ...]
    evaluations: dict[str, Evaluation]           # per set of tyre costs
    probe: dict[str, dict[str, float]]           # what one more stop costs in the engine
    races: int
    tested: tuple[Tested, ...] = ()              # every plan of every round

    def value(self, tyres: str, name: str) -> np.ndarray:
        """The objective per simulation of the final evaluation."""
        ev = self.evaluations[tyres]
        d = ev.data[ev.names.index(name)][None]
        return sum(w * metric(d, m)[0] for m, w in self.weights.items())

    def best(self, tyres: str) -> str:
        return max(self.candidates, key=lambda k: self.value(tyres, k).mean())

    def regret(self, name: str) -> dict[str, float]:
        """How far a strategy is from the best finalist under each set of tyre costs."""
        return {t: float(self.value(t, self.best(t)).mean() - self.value(t, name).mean()) for t in self.evaluations}

    def robust(self) -> str:
        """The finalist whose largest regret over the sets of tyre costs is smallest. That does not make it good
        under either."""
        return min(self.candidates, key=lambda k: max(self.regret(k).values()))

    def front(self, tyres: str) -> list[str]:
        """Finalists no other finalist matches or beats on every one of FRONT (point estimates)."""
        ev = self.evaluations[tyres]
        v = {k: tuple(ev.objectives(s)["team"][o].value for o in FRONT) for s, k in enumerate(ev.names)}
        return [a for a in v if not any(all(x >= y for x, y in zip(v[b], v[a])) and v[b] != v[a] for b in v)]


def _rules(env: Environment, sc, vsc) -> tuple[tuple[str, object], ...]:
    r = {k: v for k, v in env.rules.items() if k not in ("safety_car_min_stint_laps", "vsc_window_laps")}
    if sc is not None:
        r["safety_car_min_stint_laps"] = int(sc)
    if vsc is not None:
        r["vsc_window_laps"] = int(vsc)
    return tuple(sorted(r.items()))


def _search(pool: RacePool, env: Environment, seed: int, s: SearchSettings, weights, mode: str, dry_specs: int,
            sets: list[dict[str, int] | None], rounds: list[Round], progress, tested: list[Tested]) -> Found:
    t = env.template
    ref: Candidate = tuple(plan_of(c) for c in env.reference.cars)
    dry = tuple(c for c, d in zip(t.compounds, t.compound_is_dry) if d)
    min_stint = int(env.rules["min_stint_laps"])
    search = Search(pool, env.tyres, seed, s, weights, rounds, progress, tested)
    lists, windows = [], []
    by_stops: dict[int, list[Plan]] = {}
    for car in range(len(ref)):
        who = t.car_ids[t.primary_car_indices()[car]].split(":")[1]

        def with_plan(plan: Plan) -> Candidate:
            return ref[:car] + (plan,) + ref[car + 1:]

        stints = enumerate_plans(t.n_laps, dry, dry_specs=dry_specs, min_stint=min_stint, max_stops=s.max_stops,
                                 step=s.coarse_step_laps, sets=sets[car])
        alive = search.halve([ref] + [with_plan(Plan(p, ref[car].rules)) for p in stints], (car,), f"{who}: screen")
        near = [with_plan(p) for c in alive[:s.refine_top] for p in moved(c[car], s.refine_step_laps, t.n_laps, min_stint)]
        late = 4 * s.screen_simulations
        alive = search.halve(alive + near, (car,), f"{who}: stop laps", late)
        windows.append(tuple(search.windows(alive[0], car)))
        tops = search.shortlist(alive, car, s.rules_top)
        ruled = [with_plan(dataclasses.replace(c[car], rules=_rules(env, sc, vsc)))
                 for c in tops for sc, vsc in product(s.safety_car_min_stint_laps, s.vsc_window_laps)]
        alive = search.halve(alive + ruled, (car,), f"{who}: contingency rules", late)
        lists.append(search.shortlist(alive, car, s.joint_top))
        for k in range(1, s.max_stops + 1):
            top = search.best_with_stops(k, car, ref, f"{who}: best {k}-stop")
            if top is not None:
                by_stops.setdefault(k, []).append(dataclasses.replace(top[car], rules=alive[0][car].rules))
    independent = tuple(lists[car][0][car] for car in range(len(ref)))
    counts = {k: tuple(v) for k, v in by_stops.items() if len(v) == len(ref)}
    if mode == "independent":
        return Found(independent, (independent,), counts, tuple(windows))
    pairs = [tuple(c[k] for k, c in enumerate(combo)) for combo in product(*lists)]
    alive = search.halve([independent] + pairs, tuple(range(len(ref))), "both cars", 4 * s.screen_simulations)
    return Found(independent, tuple(alive[:s.finalists]), counts, tuple(windows))


def optimise(envs: dict[str, Environment], *, master_seed: int, n_simulations: int = 1000, workers: int = 1,
             weights: dict[str, float] | None = None, mode: str = "joint", manual: list[Strategy] | None = None,
             settings: SearchSettings | None = None, dry_specs_required: int = 2,
             sets: list[dict[str, int] | None] | None = None, confidence: float = 0.95,
             progress: Callable[[str], None] = lambda line: None) -> Optimisation:
    """Search under each environment, then evaluate every finalist under all of them (module docstring).
    `sets`: per primary car, the new sets of each compound (None: not known). Validate `manual` first."""
    if mode not in ("joint", "independent"):
        raise ConfigError(f"mode must be joint or independent, got {mode!r}")
    if n_simulations < 2:
        raise ConfigError("n_simulations must be at least 2")
    s, weights, manual = settings or load_settings(), weights or {"points": 1.0}, manual or []
    first = next(iter(envs.values()))
    ref: Candidate = tuple(plan_of(c) for c in first.reference.cars)
    names = [REFERENCE] + [m.name for m in manual]
    if len(set(names)) != len(names):
        raise ConfigError("two strategies have the same name")
    candidates = dict(zip(names, [ref] + [candidate_of(m, first.template, ref) for m in manual]))
    if EXACT in candidates:
        raise ConfigError(f"a strategy cannot be called {EXACT!r}")
    candidates[EXACT] = tuple(dataclasses.replace(p, rules=()) for p in ref)
    rounds: list[Round] = []
    tested: list[Tested] = []
    found: dict[str, Found] = {}
    seed2 = final_seed(master_seed)
    with RacePool({k: (e.template, e.layers.resolve()) for k, e in envs.items()}, workers) as pool:
        for k, env in envs.items():
            progress(f"{k}:")
            found[k] = _search(pool, env, master_seed, s, weights, mode, dry_specs_required, sets or [None] * len(ref),
                               rounds, progress, tested)
            short = {"lap_time": "L", "plan_choice": "P"}.get(k, k)
            j = 0
            for c in dict.fromkeys((*found[k].pairs, found[k].independent, *found[k].by_stops.values())):
                if c not in candidates.values():
                    j += 1
                    candidates[f"{short}{j}"] = c
        progress(f"final evaluation: {len(candidates)} strategies x {n_simulations} simulations x {len(envs)} set(s) of tyre costs")
        evaluations, probe = {}, {}
        for k in envs:
            evaluations[k] = evaluate_candidates(pool, k, first.template, candidates, n_simulations, seed2, confidence)
            probe[k] = _stop_probe(pool, k, seed2, ref, first.template.n_laps, min(n_simulations, 400))
        races = pool.races
    return Optimisation(envs, s, weights, mode, master_seed, seed2, found, tuple(rounds), candidates,
                        tuple(m.name for m in manual), evaluations, probe, races, tuple(tested))


def _stop_probe(pool: RacePool, env: str, seed: int, ref: Candidate, n_laps: int, n: int) -> dict[str, float]:
    """The seconds one more stop costs in traffic (R-27): the reference with its last stint split in two on the
    same compound, against the reference, over the cars' races that ran to the flag in both."""
    def split(p: Plan) -> Plan:
        last = p.stints[-2][1] if p.stops else 0
        return dataclasses.replace(p, stints=(*p.stints[:-1], (p.stints[-1][0], (last + n_laps) // 2), p.stints[-1]))

    d, _ = pool.run(env, seed, [ref, tuple(split(p) for p in ref)], 0, n)
    ran = (d[..., F["retired"]] == 0).all(axis=0)
    diff = {k: (d[1, ..., F[k]] - d[0, ..., F[k]])[ran] for k in ("stops", "traffic_s", "points")}
    extra = float(diff["stops"].mean())
    return {"extra_stops": extra, "traffic_s_per_stop": float(diff["traffic_s"].mean() / extra) if extra > 0 else float("nan"),
            "points_per_car": float(diff["points"].mean())}


def as_strategy(name: str, cand: Candidate, env: Environment, description: str) -> Strategy:
    ids = [env.template.car_ids[i] for i in env.template.primary_car_indices()]
    return Strategy(name, description, env.template.event_id, tuple(
        CarStrategy(car, p.stints, p.start_age, p.energy, dict(p.rules)) for car, p in zip(ids, cand)), "", "")
