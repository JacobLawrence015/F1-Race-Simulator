"""Monte Carlo runner, storage and reproduction (brief section 12; TESTING.md section 4)."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from f1sim.errors import ConfigError
from f1sim.experiments import storage
from f1sim.experiments.experiment import config_hash, load_spec, reproduce_race, run_experiment
from f1sim.experiments.runner import RunSpec, chunk_bounds, run_simulations
from f1sim.models.race import result_hash

pytestmark = pytest.mark.integration


def _hashes(columns) -> list[str]:
    return columns["simulations"]["result_hash"].tolist()


@pytest.mark.windows
def test_results_are_identical_for_1_2_and_4_workers(demo):
    spec = RunSpec(demo.template, demo.layers.resolve(), master_seed=4242, n_simulations=16)
    serial = run_simulations(spec, workers=1)
    for workers in (2, 4):
        parallel = run_simulations(spec, workers=workers)
        assert _hashes(parallel) == _hashes(serial)
        for table in serial:
            for col in serial[table]:
                a, b = serial[table][col], parallel[table][col]
                if a.dtype.kind == "f":
                    assert np.array_equal(a, b, equal_nan=True), (table, col)
                else:
                    assert a.tolist() == b.tolist(), (table, col)


def test_chunks_cover_every_simulation_once_in_order():
    for n, w in ((1, 4), (7, 2), (1000, 4), (13, 13)):
        bounds = chunk_bounds(n, w)
        assert bounds[0][0] == 0 and bounds[-1][1] == n
        assert all(a[1] == b[0] for a, b in zip(bounds[:-1], bounds[1:]))


def test_parameter_uncertainty_is_sampled_and_can_be_switched_off(demo):
    params = demo.layers.resolve()
    sampled = run_simulations(RunSpec(demo.template, params, 5, 4), detail=False)
    point = run_simulations(RunSpec(demo.template, params, 5, 4, sample_parameter_uncertainty=False), detail=False)
    assert _hashes(sampled) != _hashes(point)
    assert len(set(_hashes(point))) == 4  # race randomness still differs between simulations


def test_single_race_reproduces_from_the_manifest(demo, tmp_path):
    result = run_experiment(demo.template, demo.layers, n_simulations=10, master_seed=777, name="repro",
                            store_root=tmp_path, regulation_versions=demo.regulations.issues_in_force)
    folder = result.path
    assert folder is not None and (folder / storage.MANIFEST).exists()
    stored = storage.read_table(folder, "simulations")
    laps = storage.read_table(folder, "laps")
    for sim in (0, 4, 9):
        race = reproduce_race(folder / storage.MANIFEST, sim)
        assert result_hash(race) == stored.loc[stored["sim"] == sim, "result_hash"].iloc[0]
        rows = laps[laps["sim"] == sim].sort_values(["car_index", "lap"])
        mask = race.laps.completed
        car, lap = np.nonzero(mask)
        assert np.array_equal(rows["lap_time_s"].to_numpy(), race.laps.lap_time_s[car, lap])


def test_manifest_records_what_the_brief_requires(demo, tmp_path):
    result = run_experiment(demo.template, demo.layers, n_simulations=3, master_seed=1, name="manifest",
                            store_root=tmp_path, regulation_versions={"A": 3, "B": 9, "C": 21})
    m = storage.read_manifest(result.path)
    for key in ("config_hash", "params_hash", "regulation_versions", "data_snapshot_id", "code_version",
                "code_dirty", "master_seed", "n_simulations", "workers", "created", "synthetic", "platform",
                "timings_s", "share_params_estimated_or_assumed", "scenario", "grid_kind", "strategies"):
        assert key in m, key
    assert m["synthetic"] is True and m["master_seed"] == 1 and m["regulation_versions"]["C"] == 21
    assert m["experiment_id"].endswith(m["config_hash"][:8])
    assert set(m["tables"]) >= {"classification", "laps", "stints", "pit_stops", "events", "attribution", "params"}


def test_worker_count_is_not_part_of_the_configuration(demo):
    spec = RunSpec(demo.template, demo.layers.resolve(), 3, 10)
    assert config_hash(spec) == config_hash(RunSpec(demo.template, demo.layers.resolve(), 3, 10))
    assert config_hash(spec) != config_hash(RunSpec(demo.template, demo.layers.resolve(), 4, 10))


def test_altered_stored_inputs_are_refused(demo, tmp_path):
    result = run_experiment(demo.template, demo.layers, n_simulations=2, master_seed=9, name="tamper",
                            store_root=tmp_path)
    inputs_file = result.path / storage.INPUTS
    data = json.loads(inputs_file.read_text(encoding="utf-8"))
    for p in data["params"]["params"]:
        if p["name"] == "pace.reference_lap_s":
            p["value"] = 80.0
    inputs_file.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ConfigError, match="hash"):
        load_spec(result.path)


@pytest.mark.needs_pyarrow
def test_missing_values_stay_missing_through_parquet(tmp_path):
    cols = {"sim": np.array([0, 0]), "car_index": np.array([0, 1], dtype=np.int16),
            "position": np.array([1.0, np.nan]), "finish_status": np.array(["FINISHED", "DSQ"], dtype=object)}
    frame = storage.columns_to_frame("classification", cols)
    frame.to_parquet(tmp_path / "c.parquet", index=False)
    back = pd.read_parquet(tmp_path / "c.parquet")
    assert str(back["position"].dtype) == "Int16"
    assert back["position"].iloc[0] == 1 and back["position"].isna().iloc[1]
    events = storage.columns_to_frame("events", {"car_index": np.array([None, 3], dtype=object)})
    assert events["car_index"].isna().iloc[0] and events["car_index"].iloc[1] == 3


def test_experiments_can_be_listed_and_found(demo, tmp_path):
    a = run_experiment(demo.template, demo.layers, n_simulations=2, master_seed=1, name="one", store_root=tmp_path / "experiments")
    found = storage.list_experiments(tmp_path)
    assert [m["experiment_id"] for m in found] == [a.experiment_id]
    assert storage.find_experiment(tmp_path, a.experiment_id[:20]) == a.path
    with pytest.raises(ConfigError, match="no experiment"):
        storage.find_experiment(tmp_path, "nope")


def test_the_lap_table_is_stored_slim_and_read_back_whole(demo, tmp_path):
    """Schema 4 (D-059): sector times and the gap to the leader are not stored, and reading restores them bit for bit."""
    r = run_experiment(demo.template, demo.layers, n_simulations=5, master_seed=3, name="slim", store_root=tmp_path, estimation_model="v5b")
    left_out = {"s1_s", "s2_s", "s3_s", "gap_to_leader_s"}
    assert left_out.isdisjoint(pd.read_parquet(r.path / "laps.parquet").columns)
    back = storage.read_table(r.path, "laps")
    pd.testing.assert_frame_equal(back, r.frames["laps"], check_exact=True)
    one = storage.read_table(r.path, "laps", sim=3)                                   # the leader is among one race's rows too
    pd.testing.assert_frame_equal(one, back[back["sim"] == 3].reset_index(drop=True), check_exact=True)
    assert storage.read_manifest(r.path)["estimation_model"] == "v5b"

    # a column that would not come back exactly is kept as it is
    odd = r.frames["laps"].assign(s2_s=r.frames["laps"]["s2_s"] + 1e-9)
    inputs = storage.read_inputs(r.path)
    kept = storage.finalize(storage.write_tables(tmp_path, "odd", inputs, {"laps": odd}), {})
    assert left_out & set(pd.read_parquet(kept / "laps.parquet").columns) == {"s2_s"}
    pd.testing.assert_frame_equal(storage.read_table(kept, "laps"), odd, check_exact=True)

    # an experiment stored before schema 4 has every column and reads the same
    full = storage.new_partial(tmp_path, "full")
    r.frames["laps"].to_parquet(full / "laps.parquet", index=False)
    pd.testing.assert_frame_equal(storage.read_table(full, "laps"), back, check_exact=True)
