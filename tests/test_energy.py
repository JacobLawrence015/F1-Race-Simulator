"""Stage 4c: the energy model (state of charge, modes, Recharge, Overtake) and experiment schema 2.

Every number here is invented test input. TESTING.md 4 asks that the state of charge stays in its window
and Recharge per lap never exceeds the limit in every lap of 200 simulated races; that is
`test_energy_constraints_hold_in_200_races`.
"""
from __future__ import annotations

import dataclasses

import numpy as np
import pandas as pd
import pytest

from f1sim.engine.integrity import check_integrity, raise_on_failure
from f1sim.engine.race import simulate_race
from f1sim.errors import ConfigError
from f1sim.models.race import ATTACK, NEUTRAL, SAVE, CarPlan, EnergyConfig, result_hash
from tests.conftest import make_config


def energy(n, *, start=2.0, window=4.0, limit=8.5, save=0.5, attack=0.5, save_t=0.15, attack_t=0.15, gap=1.0, bonus=0.0):
    return EnergyConfig(window, [start] * n, limit, 0.5, limit - save, [[save, 0.0, -attack]] * n,
                        [[save_t, 0.0, -attack_t]] * n, gap, bonus)


def with_energy(cfg, en, modes=None):
    plans = cfg.plans if modes is None else tuple(dataclasses.replace(p, energy_modes=m) for p, m in zip(cfg.plans, modes))
    return dataclasses.replace(cfg, energy=en, plans=plans)


def test_neutral_energy_changes_nothing():
    cfg = make_config(n=8, laps=30, seed=5)
    a = simulate_race(cfg)
    b = simulate_race(with_energy(cfg, energy(8)))
    raise_on_failure(b)
    assert np.array_equal(a.laps.lap_time_s, b.laps.lap_time_s, equal_nan=True)
    assert np.array_equal(a.classification.position, b.classification.position, equal_nan=True)
    assert [(e.kind, e.car_index, e.lap) for e in a.events] == [(e.kind, e.car_index, e.lap) for e in b.events]
    assert np.nanmax(np.abs(b.attribution["energy"])) == 0.0
    assert np.all(b.laps.soc_mj[b.laps.completed] == 2.0)
    assert np.isnan(a.laps.soc_mj).all() and result_hash(a) != result_hash(b)


def test_attack_spends_until_empty_then_runs_neutral():
    cfg = make_config(n=3, laps=10, seed=1)
    res = simulate_race(with_energy(cfg, energy(3, start=1.0), modes=[(ATTACK, ATTACK)] * 3))
    raise_on_failure(res)
    soc = res.laps.soc_mj[0, :6].tolist()
    assert soc == pytest.approx([1.0, 0.5, 0.0, 0.0, 0.0, 0.0])
    assert res.attribution["energy"][0, :4].tolist() == pytest.approx([-0.15, -0.15, 0.0, 0.0])
    assert res.laps.energy_mode[0, :4].tolist() == [ATTACK, ATTACK, NEUTRAL, NEUTRAL]


def test_save_stores_until_full_and_recharge_stays_at_the_limit():
    cfg = make_config(n=3, laps=10, seed=1)
    res = simulate_race(with_energy(cfg, energy(3, start=3.0), modes=[(SAVE, SAVE)] * 3))
    raise_on_failure(res)
    assert res.laps.soc_mj[0, :4].tolist() == pytest.approx([3.0, 3.5, 4.0, 4.0])
    assert res.laps.recharge_mj[0, :3].tolist() == pytest.approx([8.5, 8.5, 8.0])
    assert res.attribution["energy"][0, :3].tolist() == pytest.approx([0.15, 0.15, 0.0])


def test_energy_constraints_hold_in_200_races():
    rng = np.random.default_rng(42)
    for sim in range(200):
        cfg = make_config(n=6, laps=25, seed=sim % 17, sim=sim)
        modes = [tuple(int(m) for m in rng.integers(-1, 2, size=len(p.stops) + 1)) for p in cfg.plans]
        en = energy(6, start=float(rng.uniform(0, 4)), save=float(rng.uniform(0, 1)), attack=float(rng.uniform(0, 1)))
        c = with_energy(cfg, en, modes)
        res = simulate_race(c)
        raise_on_failure(res)                          # includes check 8: window, Recharge limit, mode bookkeeping
        done = res.laps.completed
        assert np.all(res.laps.soc_mj[done] >= -1e-9) and np.all(res.laps.soc_mj[done] <= 4.0 + 1e-9)
        assert np.all(res.laps.recharge_mj[done] <= 8.5 + 0.5 * res.laps.overtake[done] + 1e-9)


def test_overtake_flag_and_pass_bonus():
    cfg = make_config(n=8, laps=40, seed=3, car_offset=[0.05 * i for i in range(8)], threshold=0.6, p_max=0.3)
    flat = simulate_race(with_energy(cfg, energy(8)))
    lt = flat.laps
    assert not lt.overtake[:, 0].any()                                          # never on lap 1
    for lap in range(1, cfg.n_laps):
        starts = lt.cumulative_time_s[:, lap - 1]
        order = np.argsort(starts)
        for a, b in zip(order[:-1], order[1:]):
            assert bool(lt.overtake[b, lap]) == bool(starts[b] - starts[a] < 1.0)
    passes = lambda r: sum(1 for e in r.events if e.kind == "OVERTAKE")  # noqa: E731
    total_flat = total_bonus = 0
    for sim in range(20):
        c = dataclasses.replace(cfg, simulation_index=sim)
        total_flat += passes(simulate_race(with_energy(c, energy(8))))
        total_bonus += passes(simulate_race(with_energy(c, energy(8, bonus=0.3))))
    assert total_bonus > total_flat


def test_energy_validation_and_integrity_catch_mistakes():
    with pytest.raises(ConfigError, match="Recharge limit"):
        EnergyConfig(4.0, [2.0], 8.5, 0.5, 8.4, [[0.5, 0.0, -0.5]], [[0.1, 0.0, -0.1]], 1.0)
    with pytest.raises(ConfigError, match="save must store"):
        EnergyConfig(4.0, [2.0], 8.5, 0.5, 8.0, [[-0.5, 0.0, -0.5]], [[0.1, 0.0, -0.1]], 1.0)
    with pytest.raises(ConfigError, match="window"):
        EnergyConfig(4.0, [5.0], 8.5, 0.5, 8.0, [[0.5, 0.0, -0.5]], [[0.1, 0.0, -0.1]], 1.0)
    with pytest.raises(ConfigError, match="energy_modes"):
        CarPlan(0, 0, ((10, 1),), energy_modes=(ATTACK,))
    cfg = with_energy(make_config(n=4, laps=12), energy(4))
    res = simulate_race(cfg)
    bad_soc = res.laps.soc_mj.copy()
    bad_soc[1, 5] = 9.0
    tampered = dataclasses.replace(res, laps=dataclasses.replace(res.laps, soc_mj=bad_soc))
    outcome = {o.check: o for o in check_integrity(cfg, tampered)}["8_fuel_energy"]
    assert outcome.status == "failed" and "window" in outcome.message


def test_experiment_schema_2_and_reading_schema_1(tmp_path, demo):
    from f1sim.experiments.experiment import run_experiment
    from f1sim.experiments.storage import SCHEMA_VERSION, read_table

    res = run_experiment(demo.template, demo.layers, n_simulations=2, master_seed=7, store_root=tmp_path, name="e")
    assert SCHEMA_VERSION == 3 and res.manifest["schema_version"] == 3          # schema 3 since Stage 5a (D-050)
    laps = read_table(res.path, "laps")
    assert {"soc_mj", "energy_mode", "overtake"} <= set(laps.columns) and laps["soc_mj"].notna().all()
    att = read_table(res.path, "attribution")
    assert {"energy", "neutralisation"} <= set(att.columns)
    att.drop(columns=["neutralisation"]).to_parquet(res.path / "attribution.parquet", index=False)   # schema 2
    assert read_table(res.path, "attribution")["neutralisation"].isna().all()
    old = laps.drop(columns=["soc_mj", "energy_mode", "overtake"])                 # what a schema 1 table holds
    old.to_parquet(res.path / "laps.parquet", index=False)
    back = read_table(res.path, "laps")
    assert back["soc_mj"].isna().all() and back["overtake"].isna().all()           # missing, never 0
    assert pd.api.types.is_float_dtype(back["soc_mj"])
