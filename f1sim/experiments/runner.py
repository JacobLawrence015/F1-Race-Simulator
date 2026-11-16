"""Monte Carlo runner (brief section 12).

Simulation `i` is a pure function of (template, resolved parameters, master seed, i): its parameter
draw and every random number in the race are addressed by those values (models.seeding). Work is
split into contiguous chunks and gathered in index order, so the results do not depend on how many
worker processes ran them. Worker processes use the `spawn` start method, which is what Windows has.
"""
from __future__ import annotations

import multiprocessing as mp
from dataclasses import dataclass
from typing import Callable

from f1sim.engine.race import simulate_race
from f1sim.errors import ConfigError
from f1sim.experiments.assemble import build_race_config
from f1sim.experiments.records import concat_columns, result_to_columns
from f1sim.models.params import ResolvedParameterSet
from f1sim.models.race import RaceResult
from f1sim.models.seeding import check_seed, parameter_deviates
from f1sim.models.template import RaceTemplate


@dataclass(frozen=True)
class RunSpec:
    """Everything that determines the results of an experiment."""

    template: RaceTemplate
    params: ResolvedParameterSet
    master_seed: int
    n_simulations: int
    sample_parameter_uncertainty: bool = True

    def __post_init__(self) -> None:
        check_seed(self.master_seed, 0)
        if not isinstance(self.n_simulations, int) or self.n_simulations < 1:
            raise ConfigError("n_simulations must be a whole number >= 1")


def simulate_one(spec: RunSpec, simulation_index: int) -> RaceResult:
    """Build and run simulation `simulation_index` of an experiment."""
    draw = None
    if spec.sample_parameter_uncertainty:
        draw = parameter_deviates(spec.params.uncertain_names(), spec.master_seed, simulation_index)
    values = spec.params.to_engine_values(draw)
    config = build_race_config(spec.template, values, spec.master_seed, simulation_index)
    return simulate_race(config)


def _run_range(spec: RunSpec, start: int, stop: int, detail: bool) -> list[dict]:
    cars = spec.template.primary_car_indices()
    return [result_to_columns(simulate_one(spec, i), cars, detail=detail) for i in range(start, stop)]


_WORKER_SPEC: RunSpec | None = None
_WORKER_DETAIL = True


def _init_worker(spec: RunSpec, detail: bool) -> None:
    global _WORKER_SPEC, _WORKER_DETAIL
    _WORKER_SPEC, _WORKER_DETAIL = spec, detail


def _worker(bounds: tuple[int, int]) -> list[dict]:
    assert _WORKER_SPEC is not None
    return _run_range(_WORKER_SPEC, bounds[0], bounds[1], _WORKER_DETAIL)


def chunk_bounds(n: int, workers: int) -> list[tuple[int, int]]:
    """Contiguous index ranges, about four per worker, covering 0..n-1 in order."""
    pieces = max(1, min(n, workers * 4))
    edges = [round(k * n / pieces) for k in range(pieces + 1)]
    return [(a, b) for a, b in zip(edges[:-1], edges[1:]) if b > a]


def run_simulations(spec: RunSpec, *, workers: int = 1, detail: bool = True) -> dict[str, dict]:
    """Run all simulations; return table columns (see records.py) joined in simulation order."""
    if not isinstance(workers, int) or workers < 1:
        raise ConfigError("workers must be a whole number >= 1")
    if workers == 1 or spec.n_simulations == 1:
        parts = _run_range(spec, 0, spec.n_simulations, detail)
    else:
        ctx = mp.get_context("spawn")
        with ctx.Pool(processes=workers, initializer=_init_worker, initargs=(spec, detail)) as pool:
            parts = [part for chunk in pool.imap(_worker, chunk_bounds(spec.n_simulations, workers)) for part in chunk]
    return concat_columns(parts)


_WORKER_SPECS: tuple[RunSpec, ...] = ()
_WORKER_FN: Callable[[RaceResult], float] | None = None


def _init_map_worker(specs: tuple[RunSpec, ...], fn: Callable[[RaceResult], float]) -> None:
    global _WORKER_SPECS, _WORKER_FN
    _WORKER_SPECS, _WORKER_FN = specs, fn


def _map_worker(job: tuple[int, int, int]) -> list[float]:
    assert _WORKER_FN is not None
    k, a, b = job
    return [_WORKER_FN(simulate_one(_WORKER_SPECS[k], i)) for i in range(a, b)]


def map_simulations(specs: list[RunSpec], fn: Callable[[RaceResult], float], *, workers: int = 1) -> list[list[float]]:
    """`fn(result)` for every simulation of each spec, in simulation order, one list per spec. `fn` must be a
    module-level function so that worker processes can import it. One pool serves every spec. Nothing is
    stored; used for calibration (D-052)."""
    if not isinstance(workers, int) or workers < 1:
        raise ConfigError("workers must be a whole number >= 1")
    if workers == 1:
        return [[fn(simulate_one(spec, i)) for i in range(spec.n_simulations)] for spec in specs]
    jobs = [(k, a, b) for k, spec in enumerate(specs) for a, b in chunk_bounds(spec.n_simulations, workers)]
    ctx = mp.get_context("spawn")
    with ctx.Pool(processes=workers, initializer=_init_map_worker, initargs=(tuple(specs), fn)) as pool:
        parts = list(pool.imap(_map_worker, jobs))
    out: list[list[float]] = [[] for _ in specs]
    for (k, _, _), part in zip(jobs, parts):
        out[k].extend(part)
    return out
