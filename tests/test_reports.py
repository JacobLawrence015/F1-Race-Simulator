"""Stage 7a: statistics with intervals, the race and aggregate reports, and the experiment history (D-058).
Hand-built races and the labelled synthetic demo; no number here is a real result."""
from __future__ import annotations

import dataclasses
import json
import math

import numpy as np
import pandas as pd
import pytest
from scipy import stats as st

from f1sim.engine.race import simulate_race
from f1sim.errors import ConfigError, IntegrityError
from f1sim.experiments import storage
from f1sim.experiments.experiment import run_experiment
from f1sim.models.params import Layer
from f1sim.models.race import ATTRIBUTION_COMPONENTS, CarPlan, IncidentConfig, PolicyConfig
from f1sim.reporting import race as rr
from f1sim.reporting.aggregate import render_aggregate
from f1sim.reporting.history import difference, load, render_comparison, why_not_paired
from f1sim.reporting.stats import mean_interval, quantile_interval
from tests.conftest import make_config

N = 30


# --- intervals ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("n, q", [(1000, 0.1), (1000, 0.5), (200, 0.9), (40, 0.5)])
def test_quantile_interval_covers_at_least_the_stated_confidence(n, q):
    e = quantile_interval(np.arange(1, n + 1), q, 0.95)          # values are their own ranks: the ends are order statistics
    l, u = int(e.low), int(e.high)
    below = st.binom(n, q)                                       # how many values lie below the true quantile
    assert l <= e.value <= u
    assert below.cdf(u - 1) - below.cdf(l - 1) >= 0.95                              # exact coverage, any distribution
    assert below.cdf(u - 2) - below.cdf(l - 1) < 0.975 + 1e-9                       # and not much wider than needed


def test_quantile_interval_does_not_invent_a_missing_end():
    e = quantile_interval(np.arange(10.0), 0.1, 0.95)            # P(none of 10 is below the 10% point) = 35%
    assert math.isnan(e.low) and math.isfinite(e.high)
    assert math.isnan(quantile_interval(np.zeros(0), 0.5, 0.95).value)


# --- one race -------------------------------------------------------------------------------------------

def view_of(result, n_laps: int) -> rr.RaceView:
    n = len(result.car_ids)
    entries = pd.DataFrame({"car_index": range(n), "car_id": list(result.car_ids), "team_id": [c.split(":")[0] for c in result.car_ids],
                            "driver_id": [c.split(":")[1] for c in result.car_ids],
                            "driver_code": [c.split(":")[1].upper() for c in result.car_ids], "grid_position": range(1, n + 1)})
    return rr.RaceView(0, n_laps, entries, rr.frames_of(result), "hand-built")


def incident_race(forced, *, n=8, laps=30, hazard=0.0, plans=None):
    cfg = make_config(n=n, laps=laps, seed=3, plans=plans)
    return view_of(simulate_race(dataclasses.replace(cfg, incidents=IncidentConfig(
        [hazard] * n, [0.0] * n, [0.0] * n, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, (3, 5), (2,), 1.4, 1.35, 1.2, 1.0, 0.25, 25.0, tuple(forced)))), laps)


def test_every_component_belongs_to_one_cause():
    parts = [p for _, ps in rr.CAUSES.values() for p in ps]
    assert sorted(parts + ["reference"]) == sorted(ATTRIBUTION_COMPONENTS)


@pytest.mark.parametrize("forced, hazard", [((), 0.0), ((("SC", 8, 3), ("VSC", 20, 2)), 0.0), ((("RED", 12, 1),), 0.02)])
def test_the_causes_add_up_to_the_gap_for_every_pair(forced, hazard):
    view = incident_race(forced, hazard=hazard)
    pairs = 0
    for a in range(8):
        for b in range(8):
            s = rr.time_split(view, a, b) if a != b else None    # raises IntegrityError if they did not add up
            if s is None:
                continue
            la, lb = (view.rows("laps", c).set_index("lap")["cumulative_time_s"] for c in (a, b))
            assert s.laps == min(len(la), len(lb)) and s.gap_s == pytest.approx(la[s.laps] - lb[s.laps])
            assert sum(s.difference(c) for c in rr.CAUSES) == pytest.approx(s.gap_s, abs=1e-6)
            assert sum(sum(d.values()) for *_, d in s.by_stint) + s.difference("start") == pytest.approx(s.gap_s, abs=1e-6)
            assert [x for x, *_ in s.by_stint][0] == 1 and s.by_stint[-1][1] == s.laps
            pairs += 1
    assert pairs > 20


def test_a_tyre_change_under_a_red_flag_starts_a_stint():
    n, laps = 4, 30
    cfg = make_config(n=n, laps=laps, seed=3, plans=[CarPlan(1, 0, ((20, 2),)) for _ in range(n)])
    inc = IncidentConfig([0.0] * n, [0.0] * n, [0.0] * n, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, (3, 5), (2,), 1.4, 1.35, 1.2, 1.0, 0.25, 25.0,
                         (("RED", 12, 1),))
    view = view_of(simulate_race(dataclasses.replace(cfg, incidents=inc, policy=PolicyConfig(red_flag_change=True))), laps)
    changes = view.frames["events"].query("kind == 'TYRE_CHANGE'")
    assert len(changes)
    car = int(changes["car_index"].iloc[0])
    stints = view.stints(car)
    assert [s.first for s in stints][1] == int(changes["lap"].iloc[0]) + 1 and stints[1].start_age == 0
    assert sum(s.last - s.first + 1 for s in stints) == laps and [s.number for s in stints] == list(range(1, len(stints) + 1))


def test_race_report_text():
    view = incident_race((("SC", 8, 3),))
    text = rr.render_race(view, ["- header"], [0, 5], against=None, laps=True, title="Test race")
    first = rr.finishing_order(view)["car_index"].iloc[0]
    for part in ("# Simulated race 0: Test race", "Safety Car out", "Safety Car in", "takes the chequered flag", "### Laps of D05",
                 "car and driver pace", "| **Gap** |", "one possible outcome, not a forecast"):
        assert part in text, part
    assert "ahead of after" not in text
    assert f"**Against {view.code(first)}:" in text              # both cars are compared with the winner, or it with another
    with pytest.raises(ConfigError, match="not a driver"):
        view.car_of("nobody")
    assert view.car_of("d05") == view.car_of("D05") == view.car_of("t05:d05") == 5


def test_pick_orders_by_points_then_places():
    c = pd.DataFrame({"sim": [0, 0, 1, 1, 2, 2, 3, 3], "car_index": [0, 1] * 4, "points": [10, 0, 25, 18, 10, 0, 0, 0],
                      "position": pd.array([5, 11, 1, 2, 5, 14, None, None], dtype="Int16")})
    entries = pd.DataFrame({"car_index": range(20)})
    assert [rr.pick(c, entries, [0, 1], w) for w in ("best", "median", "worst")] == [1, 0, 3]


# --- stored experiments -----------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def runs(demo, tmp_path_factory):
    root = tmp_path_factory.mktemp("reports")
    lane = demo.layers.resolve().get("pit.lane_loss_s")
    changed = demo.layers.with_overrides([dataclasses.replace(lane, value=lane.value + 10.0, uncertainty=None, layer=Layer.OVERRIDE)])
    kw = dict(n_simulations=N, regulation_versions=demo.regulations.issues_in_force)
    return {"a": run_experiment(demo.template, demo.layers, master_seed=1, name="a", store_root=root, **kw).path,
            "slow": run_experiment(demo.template, changed, master_seed=1, name="slow", store_root=root, **kw).path,
            "other": run_experiment(demo.template, demo.layers, master_seed=2, name="other", store_root=root, **kw).path}


def _older(folder, target):
    """A copy of the experiment that claims to come from an engine this code does not have."""
    import shutil

    shutil.copytree(folder, target)
    m = json.loads((target / storage.MANIFEST).read_text(encoding="utf-8"))
    (target / storage.MANIFEST).write_text(json.dumps(m | {"model_version": "an-older-engine"}), encoding="utf-8")
    return target


def test_an_older_experiment_is_read_from_its_tables(runs, tmp_path):
    now, old = rr.from_experiment(runs["a"], 4), rr.from_experiment(_older(runs["a"], tmp_path / "old"), 4)
    assert "matches the stored result hash" in now.origin and "an-older-engine" in old.origin
    ham, lec = now.car_of("HAM"), now.car_of("LEC")
    assert rr.time_split(old, ham, lec).own == pytest.approx(rr.time_split(now, ham, lec).own, abs=1e-6)
    assert old.stints(ham) == now.stints(ham)
    assert rr.time_split(old, ham, now.car_of("VER")) is None    # rivals' causes were never stored
    assert "**Against" in rr.render_race(old, [], [ham, lec])


def test_a_race_that_no_longer_matches_is_refused(runs, tmp_path):
    import shutil

    bad = tmp_path / "bad"
    shutil.copytree(runs["a"], bad)
    f = pd.read_parquet(bad / "simulations.parquet")
    f["result_hash"] = "0" * 64
    f.to_parquet(bad / "simulations.parquet", index=False)
    with pytest.raises(IntegrityError, match="differs from the stored one"):
        rr.from_experiment(bad, 0)
    with pytest.raises(ConfigError, match="0..29"):
        rr.from_experiment(runs["a"], N)


def test_aggregate_report(runs):
    text = render_aggregate(runs["slow"], 0.95)
    c = storage.read_table(runs["slow"], "classification")
    e = storage.read_table(runs["slow"], "entries")
    lec = int(e.loc[e["driver_id"] == "leclerc", "car_index"].iloc[0])
    points = c.loc[c["car_index"] == lec, "points"].to_numpy(dtype=float)
    assert f"| Expected points | {points.mean():.2f} [" in text
    for part in ("SYNTHETIC DATA", "| Median finishing position |", "| Best finish | P", "of simulations)", "## Strategies as run",
                 "Retirements and Safety Cars are not modelled", "| car and driver pace |", "`pit.lane_loss_s`"):
        assert part in text, part
    assert "Nothing." in render_aggregate(runs["a"], 0.95).split("## What was changed")[1]


def test_paired_and_unpaired_differences(runs):
    a, slow, other = (load(runs[k]) for k in ("a", "slow", "other"))
    assert why_not_paired(a, slow) is None and "seeds" in why_not_paired(a, other)
    x, y = (r.outcomes()["team points"][0] for r in (a, slow))
    assert difference(x, y, True, 0.95) == mean_interval(y - x, 0.95)
    z = other.outcomes()["team points"][0]
    d = difference(x, z, False, 0.95)
    welch = st.ttest_ind(z, x, equal_var=False).confidence_interval(0.95)
    assert (d.value, d.low, d.high) == pytest.approx((z.mean() - x.mean(), welch.low, welch.high))
    text = render_comparison([runs["a"], runs["slow"], runs["other"]], 0.95)
    assert "both used the same random numbers" in text and "Compared as independent runs, because their master seeds differ" in text
    assert "| `pit.lane_loss_s` |" in text and "Master seed:** 1 against 2" in text
    for bad in ([runs["a"]], [runs["a"], runs["a"]]):
        with pytest.raises(ConfigError):
            render_comparison(bad, 0.95)


# --- the data behind a model ------------------------------------------------------------------------------

def test_a_missing_race_history_is_reported(tmp_path):
    """Without the 2023-2025 races the models silently fall back to priors, so the commands say so."""
    from f1sim.data.history import missing_history
    from f1sim.paths import default_data_dir

    assert "f1sim data history" in missing_history(tmp_path / "raw")
    raw = default_data_dir() / "raw"
    if not list(raw.glob("freeze/history-*")):
        pytest.skip("the 2023-2025 race history is not frozen here")
    assert missing_history(raw) is None
