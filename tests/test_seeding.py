"""Random-number addresses (D-006; TESTING.md section 5, random streams)."""
from __future__ import annotations

import numpy as np
import pytest

from f1sim.engine.race import draw_random_inputs
from f1sim.errors import ConfigError
from f1sim.models.race import CarPlan
from f1sim.models.seeding import Purpose, generator, parameter_deviates
from tests.conftest import make_config


def test_spawn_identity():
    seq = np.random.SeedSequence(2026).spawn(5)
    for i, child in enumerate(seq):
        assert np.random.SeedSequence(2026, spawn_key=(i,)).state == child.state


def test_streams_are_independent_of_each_other():
    a = generator(7, 3, Purpose.LAP_NOISE, 2).standard_normal(5)
    generator(7, 3, Purpose.OVERTAKE, 2).random(1000)       # drawing elsewhere changes nothing
    b = generator(7, 3, Purpose.LAP_NOISE, 2).standard_normal(5)
    c = generator(7, 3, Purpose.LAP_NOISE, 1).standard_normal(5)
    d = generator(7, 4, Purpose.LAP_NOISE, 2).standard_normal(5)
    assert np.array_equal(a, b)
    assert not np.array_equal(a, c) and not np.array_equal(a, d)


def test_changing_one_cars_strategy_leaves_every_draw_unchanged():
    base = make_config(n=5, laps=20)
    plans = list(base.plans)
    plans[0] = CarPlan(0, 3, ((5, 1), (12, 2)))
    other = make_config(n=5, laps=20, plans=plans)
    r1, r2 = draw_random_inputs(base), draw_random_inputs(other)
    assert np.array_equal(r1.lap_noise_z, r2.lap_noise_z)
    assert np.array_equal(r1.overtake_u, r2.overtake_u)


def test_parameter_deviates_do_not_depend_on_other_parameters():
    one = parameter_deviates(["pace.car_offset_s.ferrari"], 11, 5)
    many = parameter_deviates(["a", "pace.car_offset_s.ferrari", "z"], 11, 5)
    assert one["pace.car_offset_s.ferrari"] == many["pace.car_offset_s.ferrari"]
    assert parameter_deviates(["x"], 11, 5) != parameter_deviates(["x"], 11, 6)


def test_bad_seeds_are_refused():
    with pytest.raises(ConfigError):
        generator(-1, 0, Purpose.LAP_NOISE, 0)
    with pytest.raises(ConfigError):
        parameter_deviates(["x"], 1, -2)


def test_purpose_numbers_never_change():
    # Append-only list (CONTRACTS.md 6.1). Renumbering would silently change every stored experiment.
    assert [p.value for p in Purpose] == list(range(12))
    assert Purpose.LAP_NOISE == 1 and Purpose.OVERTAKE == 8 and Purpose.SAFETY_CAR == 11
