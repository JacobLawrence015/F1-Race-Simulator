"""Many strategies on common random numbers, quickly (DECISIONS.md D-057).

A candidate gives each of the primary team's cars a `Plan`. Simulation i has the same parameter draw, rival
plans and random numbers whatever the candidate, so a worker builds them once and runs every candidate on
them. The races are exactly those `strategy.evaluate.evaluate` runs through the parameter layers (a test
compares the two), and the results do not depend on the number of workers.
"""
from __future__ import annotations

import dataclasses
import multiprocessing as mp
from dataclasses import dataclass

import numpy as np

from f1sim.engine.race import draw_random_inputs, simulate_race
from f1sim.errors import ConfigError, IntegrityError
from f1sim.experiments.assemble import build_race_config
from f1sim.models.params import ResolvedParameterSet
from f1sim.models.race import CarPlan, PolicyConfig, RaceConfig
from f1sim.models.seeding import parameter_deviates
from f1sim.models.template import RaceTemplate
from f1sim.strategy.evaluate import FEATURES, Evaluation, summarise
from f1sim.strategy.files import CONTINGENCY, CarStrategy, Strategy, car_id_of

Stints = tuple[tuple[str, int | None], ...]


@dataclass(frozen=True)
class Plan:
    """One car's strategy, hashable. `rules` are strategy-file contingency fields; empty: the plan exactly."""

    stints: Stints
    rules: tuple[tuple[str, object], ...] = ()
    start_age: int = 0
    energy: tuple[int, ...] = ()

    @property
    def text(self) -> str:
        return ",".join(c if e is None else f"{c}@{e}" for c, e in self.stints)

    @property
    def stops(self) -> int:
        return len(self.stints) - 1

    def policy(self, compounds: tuple[str, ...]) -> PolicyConfig:
        r = {CONTINGENCY[k]: v for k, v in self.rules}
        late = r.pop("late_compound", None)
        return PolicyConfig(**{"min_stint_laps": 1, **r}, late_compound=compounds.index(str(late).upper()) if late else -1)

    def car_plan(self, compounds: tuple[str, ...]) -> CarPlan:
        idx = [compounds.index(c) for c, _ in self.stints]
        return CarPlan(idx[0], self.start_age, tuple((e, k) for (_, e), k in zip(self.stints[:-1], idx[1:])), self.energy)


def plan_of(cs: CarStrategy) -> Plan:
    return Plan(cs.stints, tuple(sorted(cs.contingency.items())), cs.start_tyre_age_laps, cs.energy)


Candidate = tuple[Plan, ...]          # one per primary car, in the template's order


def candidate_of(strategy: Strategy, template: RaceTemplate, fallback: Candidate) -> Candidate:
    """A strategy's plans for the primary cars; a car it does not name keeps `fallback`'s."""
    named = {car_id_of(template, cs.car): plan_of(cs) for cs in strategy.cars}
    ids = [template.car_ids[i] for i in template.primary_car_indices()]
    extra = set(named) - set(ids)
    if extra:
        raise ConfigError(f"{strategy.name}: only the primary team's cars can be given plans here, not {', '.join(sorted(extra))}")
    return tuple(named.get(car, plan) for car, plan in zip(ids, fallback))


_ENVS: dict[str, tuple[RaceTemplate, ResolvedParameterSet]] = {}


def _init(envs) -> None:
    global _ENVS
    _ENVS = envs


def configure(base: RaceConfig, cars: tuple[int, ...], cand: Candidate) -> RaceConfig:
    comps = base.tyres.compounds
    plans, policies = list(base.plans), list(base.car_policies or (None,) * base.cars.n)
    for i, plan in zip(cars, cand):
        plans[i], policies[i] = plan.car_plan(comps), plan.policy(comps)
    return dataclasses.replace(base, plans=tuple(plans), car_policies=tuple(policies))


def _job(job) -> tuple[np.ndarray, np.ndarray]:
    env, seed, a, b, cands = job
    template, params = _ENVS[env]
    cars = template.primary_car_indices()
    data = np.empty((len(cands), b - a, len(cars), len(FEATURES)))
    neutral = np.empty((len(cands), b - a), dtype=bool)
    names = params.uncertain_names()
    for i in range(a, b):
        base = build_race_config(template, params.to_engine_values(parameter_deviates(names, seed, i)), seed, i)
        rnd = draw_random_inputs(base)
        for c, cand in enumerate(cands):
            res = simulate_race(configure(base, cars, cand), rnd)
            if res.integrity_failures:
                bad = res.integrity_failures[0]
                raise IntegrityError(f"simulation {i} of {' / '.join(p.text for p in cand)}: {bad.check}: {bad.message}")
            data[c, i - a], neutral[c, i - a] = summarise(cars, res)
    return data, neutral


class RacePool:
    """`envs`: name -> (template, resolved parameters). Use as a context manager."""

    def __init__(self, envs: dict[str, tuple[RaceTemplate, ResolvedParameterSet]], workers: int = 1) -> None:
        if not isinstance(workers, int) or workers < 1:
            raise ConfigError("workers must be a whole number >= 1")
        self.envs, self.workers, self.races = envs, workers, 0
        self._pool = mp.get_context("spawn").Pool(workers, _init, (envs,)) if workers > 1 else None

    def __enter__(self) -> "RacePool":
        return self

    def __exit__(self, *exc) -> None:
        if self._pool is not None:
            self._pool.terminate()
            self._pool.join()

    def run(self, env: str, seed: int, candidates: list[Candidate], start: int, stop: int) -> tuple[np.ndarray, np.ndarray]:
        """(data (candidates, simulations, cars, FEATURES), neutralised (candidates, simulations)) for
        simulations start .. stop - 1."""
        n, m = stop - start, len(candidates)
        if n < 1 or m < 1:
            raise ConfigError("nothing to simulate")
        self.races += n * m
        if self._pool is None:
            _init(self.envs)
            return _job((env, seed, start, stop, candidates))
        # split over simulations first: a worker shares each simulation's set-up between its candidates
        sims = np.array_split(np.arange(start, stop), min(n, 4 * self.workers))
        parts = max(1, min(m, round(4 * self.workers / len(sims))))
        cands = np.array_split(np.arange(m), parts)
        jobs = [(env, seed, int(s[0]), int(s[-1]) + 1, [candidates[k] for k in c]) for s in sims for c in cands]
        data, neutral = np.empty((m, n, len(candidates[0]), len(FEATURES))), np.empty((m, n), dtype=bool)
        results = self._pool.imap(_job, jobs)
        for s in sims:
            for c in cands:
                d, k = next(results)
                rows, cols = slice(c[0], c[-1] + 1), slice(s[0] - start, s[-1] + 1 - start)
                data[rows, cols], neutral[rows, cols] = d, k
        return data, neutral


def evaluate_candidates(pool: RacePool, env: str, template: RaceTemplate, named: dict[str, Candidate], n_simulations: int,
                        seed: int, confidence: float) -> Evaluation:
    """Named candidates on the same `n_simulations`, as an Evaluation. The first is the reference."""
    cands = list(named.values())
    data, neutral = pool.run(env, seed, cands, 0, n_simulations)
    ids = tuple(template.car_ids[i] for i in template.primary_car_indices())
    labels = tuple(" / ".join(f"{car.split(':')[1]} {p.text}" for car, p in zip(ids, c)) for c in cands)
    return Evaluation(tuple(named), ids, data, neutral, n_simulations, seed, confidence, labels)
