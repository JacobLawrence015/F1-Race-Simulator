"""Shared helpers. Every number in these hand-built races is synthetic test input."""
from __future__ import annotations

import pytest

from f1sim.config.layers import load_defaults
from f1sim.demo import load_demo
from f1sim.engine.integrity import raise_on_failure
from f1sim.engine.race import simulate_race
from f1sim.models.race import (
    CarPlan, CarsConfig, FuelConfig, PaceConfig, PitConfig, RaceConfig, RulesConfig, TrafficConfig, TyreConfig,
)

POINTS = (25.0, 18.0, 15.0, 12.0, 10.0, 8.0, 6.0, 4.0, 2.0, 1.0)


def make_config(n: int = 6, laps: int = 30, *, seed: int = 1, sim: int = 0, car_offset=None, driver_offset=None,
                noise_sd=0.3, grid=None, plans=None, deg=(0.08, 0.05, 0.03), compound_offset=(0.0, 0.4, 0.8),
                min_gap=0.5, p_max=0.5, steepness=4.0, threshold=0.3, lane_loss=21.0, stationary=2.5,
                slot_gap=0.25, fuel_start=80.0, burn=1.5, time_per_kg=0.03, dry_specs=2,
                share=0.9, points=POINTS) -> RaceConfig:
    grid = list(grid) if grid is not None else list(range(1, n + 1))
    car_offset = list(car_offset) if car_offset is not None else [0.2 * i for i in range(n)]
    driver_offset = list(driver_offset) if driver_offset is not None else [0.0] * n
    noise = list(noise_sd) if isinstance(noise_sd, (list, tuple)) else [noise_sd] * n
    if plans is None:
        plans = [CarPlan(1, 0, ((laps // 2, 2),)) for _ in range(n)]
    return RaceConfig(
        event_id="test-race", n_laps=laps, lap_length_m=5000.0, master_seed=seed, simulation_index=sim,
        cars=CarsConfig(tuple(f"t{i:02d}:d{i:02d}" for i in range(n)), list(range(n)), grid,
                        [slot_gap * (g - 1) for g in grid]),
        pace=PaceConfig(90.0, [0.3, 0.4, 0.3], car_offset, driver_offset, noise),
        tyres=TyreConfig(("SOFT", "MEDIUM", "HARD"), [True, True, True], [list(compound_offset)] * n, [list(deg)] * n),
        fuel=FuelConfig([fuel_start] * n, [burn] * n, [time_per_kg] * n),
        pit=PitConfig(lane_loss, [stationary] * n),
        traffic=TrafficConfig(min_gap, p_max, steepness, threshold),
        rules=RulesConfig(points, share, dry_specs),
        plans=tuple(plans),
    )


def run_checked(config: RaceConfig):
    """Simulate and raise IntegrityError on any failed check (brief: integrity failures raise in tests)."""
    result = simulate_race(config)
    raise_on_failure(result)
    return result


@pytest.fixture(scope="session")
def defaults():
    return load_defaults()


@pytest.fixture(scope="session")
def demo(defaults):
    settings, params = defaults
    return load_demo(settings, params)


@pytest.fixture(scope="session")
def settings(defaults):
    return defaults[0]
