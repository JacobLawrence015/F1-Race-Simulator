"""Stage 3: metrics, baselines, model v0 inputs, holdout enforcement and the walk-forward backtest.

Invented numbers in these tests are test input only. The real-data tests read the local raw cache
(skipped with a reason where it is absent), never print or assert anything about holdout races, and
use small simulation counts: they test the machinery, not accuracy.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy import stats as st

from f1sim.data import schema
from f1sim.data.asof import DataView
from f1sim.data.snapshot import Snapshot, build_snapshot
from f1sim.errors import ConfigError, LeakageError
from f1sim.estimation.prerace import PreRace, long_runs
from f1sim.estimation.v0 import build_inputs, load_v0_config, overtaking_prior
from f1sim.models.params import Status
from f1sim.validation import baselines as bl
from f1sim.validation.backtest import PREDICTORS, SIMULATOR, run_backtest
from f1sim.validation.metrics import (
    Forecast, Outcome, actual_categories, bootstrap_mean, bootstrap_paired, category_counts, finisher_ranks, kendall,
    race_metrics, ranked_probability_score, spearman,
)
from f1sim.validation.report import render_markdown, render_summary

UTC = timezone.utc
ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"


# --- metrics ----------------------------------------------------------------------------------------

def test_category_counts_and_actual_categories():
    pos = np.array([[1, 2, np.nan], [2, 1, 3]])
    assert category_counts(pos).tolist() == [[1, 1, 0, 0], [1, 1, 0, 0], [0, 0, 1, 1]]
    # positions are re-ranked among the classified starters; not classified -> category n
    assert actual_categories(np.array([3.0, np.nan, 1.0]), np.array([True, False, True])).tolist() == [1, 3, 0]
    with pytest.raises(ConfigError):
        actual_categories(np.array([np.nan]), np.array([True]))


def test_rank_correlations_match_scipy():
    rng = np.random.default_rng(3)
    for _ in range(20):
        a, b = rng.permutation(15) + 1.0, rng.permutation(15) + 1.0
        assert spearman(a, b) == pytest.approx(st.spearmanr(a, b).statistic, abs=1e-12)
        assert kendall(a, b) == pytest.approx(st.kendalltau(a, b).statistic, abs=1e-12)
    assert spearman(np.arange(5.0), np.arange(5.0)) == pytest.approx(1.0)
    assert kendall(np.arange(5.0), -np.arange(5.0)) == pytest.approx(-1.0)


def test_finisher_ranks_break_ties_by_grid_and_skip_retirements():
    score = np.array([2.0, 1.0, 2.0, 0.5])
    grid = np.array([3.0, 1.0, 2.0, 4.0])
    ranks = finisher_ranks(score, grid, np.array([True, True, True, False]))
    assert ranks.tolist() == [3.0, 1.0, 2.0]   # car 3 retired; cars 0 and 2 tie on score, grid decides


def test_rps_known_values():
    perfect = np.eye(3)
    assert ranked_probability_score(perfect, np.array([0, 1, 2])).tolist() == [0.0, 0.0, 0.0]
    uniform = np.full((1, 3), 1 / 3)
    # cumulative forecast (1/3, 2/3) against observed (1, 1): ((2/3)^2 + (1/3)^2) / 2
    assert ranked_probability_score(uniform, np.array([0]))[0] == pytest.approx((4 / 9 + 1 / 9) / 2)


def test_race_metrics_by_hand():
    ids = ("a", "b", "c")
    # 10 samples: a wins 7, b wins 3; c is always third
    counts = np.array([[7, 3, 0, 0], [3, 7, 0, 0], [0, 0, 10, 0]])
    f = Forecast("x", ids, counts, 10, np.array([1.3, 1.7, 3.0]))
    o = Outcome(ids, np.array([2.0, 1.0, np.nan]), np.array([True, True, False]), np.array([1.0, 2.0, 3.0]))
    m = race_metrics(f, o, n_points=2)
    assert m["position_mae"] == pytest.approx(1.0)          # predicted a, b; actual b, a
    assert m["spearman"] == pytest.approx(-1.0) and m["kendall"] == pytest.approx(-1.0)
    assert m["brier_win"] == pytest.approx(((0.7 - 0) ** 2 + (0.3 - 1) ** 2 + 0) / 3)
    assert m["brier_retire"] == pytest.approx((0 + 0 + 1) / 3)
    lw = -(np.log(1 - 8 / 12) + np.log(4 / 12) + np.log(1 - 1 / 12)) / 3   # smoothed (count + 1) / (10 + 2)
    assert m["logloss_win"] == pytest.approx(lw)
    assert 0 < m["rps"] < 1
    with pytest.raises(ConfigError):
        race_metrics(f, Outcome(("a", "c", "b"), o.position, o.classified, o.grid_slot))


def test_forecast_refuses_inconsistent_counts():
    with pytest.raises(ConfigError, match="sum"):
        Forecast("x", ("a", "b"), np.array([[1, 0, 0], [0, 2, 0]]), 1, np.zeros(2))


def test_bootstrap_is_deterministic_and_recovers_a_planted_difference():
    rng = np.random.default_rng(7)
    b = rng.normal(2.0, 0.5, 17)
    a = b + 0.5 + rng.normal(0, 0.1, 17)
    one, two = bootstrap_mean(a, seed=5), bootstrap_mean(a, seed=5)
    assert one == two and one.low < one.value < one.high and one.n_races == 17
    d = bootstrap_paired(a, b, seed=5)
    assert 0.4 < d.value < 0.6 and d.low > 0.0          # interval excludes zero
    single = bootstrap_mean(np.array([1.5, np.nan]))
    assert single.value == 1.5 and np.isnan(single.low) and single.n_races == 1


# --- baselines --------------------------------------------------------------------------------------

def test_rank_noise_model_limits():
    ranks = np.array([3.0, 1.0, 2.0])
    rng = np.random.default_rng(1)
    pos = bl.sample_positions(ranks, 0.0, 0.0, rng, 50)
    assert (pos == ranks).all()
    assert np.isnan(bl.sample_positions(ranks, 1.0, 1.0, rng, 5)).all()


def test_fitted_noise_recovers_planted_values():
    """Data generated from the model with known sigma and retirement rate; the fit must recover them."""
    rng = np.random.default_rng(11)
    sigma, q, n = 2.0, 0.10, 20
    hist = []
    for r in range(30):
        ranks = rng.permutation(n) + 1.0
        pos = bl.sample_positions(ranks, sigma, q, rng, 1)[0]
        hist.append(bl.History(r + 1, ranks, actual_categories(pos, ~np.isnan(pos))))
    model = bl.fit_order_model(hist, bl.SigmaCache(0, 0))
    assert abs(model.sigma_fitted - sigma) <= 0.5
    assert abs(model.p_retire - q) <= 0.04
    assert model.races == 30 and model.sigma == pytest.approx((30 * model.sigma_fitted + 2 * 3.0) / 32)
    prior = bl.fit_order_model([], bl.SigmaCache(0, 0))
    assert prior.sigma == bl.PRIOR_SIGMA and prior.p_retire == pytest.approx(bl.PRIOR_RETIRE) and prior.races == 0


def _prerace(**over) -> PreRace:
    base = dict(
        event_id="2026-90-test", season=2026, round=90, name="Test GP", circuit_id="sepang",
        race_start=datetime(2026, 11, 15, 14, tzinfo=UTC), n_laps=50, lap_length_m=5000.0, sector_m=(1500.0, 2000.0, 1500.0),
        car_ids=("t1:a", "t1:b", "t2:c", "t2:d"), team_ids=("t1", "t1", "t2", "t2"), driver_ids=("a", "b", "c", "d"),
        driver_codes=("AAA", "BBB", "CCC", "DDD"), grid_slot=np.array([2, 1, 4, 3]),
        pit_lane_start=np.zeros(4, dtype=bool), quali_best_s=np.array([80.2, 80.0, np.nan, 80.5]),
        long_run_s=np.array([0.1, np.nan, -0.2, 0.0]), long_run_laps=np.array([8, 0, 10, 7]),
    )
    base.update(over)
    return PreRace(**base)


def test_baseline_orders_and_missing_values():
    pre = _prerace()
    assert bl.baseline_ranks("grid", pre).tolist() == [2, 1, 4, 3]
    # no qualifying time -> last; otherwise fastest first
    assert bl.baseline_ranks("qualifying_pace", pre).tolist() == [2, 1, 4, 3]
    # no long run -> field median (0 s), ties broken by grid: d (0.0, slot 3) and b (0.0, slot 1)
    assert bl.baseline_ranks("long_run_pace", pre).tolist() == [4, 2, 1, 3]
    with pytest.raises(ConfigError):
        bl.baseline_ranks("bookmaker", pre)


# --- pre-race facts and model v0 --------------------------------------------------------------------

def test_long_runs_filter_and_compound_relative_pace():
    rows = []
    for drv, base, comp in (("a", 90.0, "MEDIUM"), ("b", 90.5, "MEDIUM"), ("c", 89.0, "MEDIUM"), ("d", 88.0, "SOFT")):
        times = [base] * 7 + [base * 1.2]                      # one slow lap (> 107% of the median) is dropped
        for i, t in enumerate(times):
            rows.append({"session_id": "s:FP2", "driver_id": drv, "stint_number": 2, "compound_role": comp,
                         "lap_time_s": t, "is_pit_out": i == 0 and drv == "x", "is_pit_in": False})
    rows += [{"session_id": "s:FP2", "driver_id": "e", "stint_number": 1, "compound_role": "MEDIUM", "lap_time_s": 90.0,
              "is_pit_out": False, "is_pit_in": False}] * 5      # only 5 laps: not a long run
    runs = long_runs(pd.DataFrame(rows)).set_index("driver_id")
    assert sorted(runs.index) == ["a", "b", "c", "d"] and (runs["laps"] == 7).all()
    assert runs.loc["a", "rel_s"] == pytest.approx(0.0) and runs.loc["b", "rel_s"] == pytest.approx(0.5)
    # SOFT has a single run, so it is compared with the session median of all four runs (89.5)
    assert runs.loc["d", "rel_s"] == pytest.approx(88.0 - 89.5)


class _StubView:
    """Just what build_inputs reads: pit stops and entries of earlier races."""

    snapshot_id = "2026@stub"

    def __init__(self, pits, entries):
        self._t = {"pit_stops": pits, "entries": entries}

    def table(self, name, **_):
        return self._t[name]


def test_v0_inputs_from_invented_facts(settings):
    pits = pd.DataFrame({"session_id": ["e1:R", "e1:R", "e1:R", "e1:FP1"], "driver_id": ["a", "b", "a", "a"],
                         "stationary_time_s": [2.4, 2.6, 30.0, 2.0]})
    entries = pd.DataFrame({"session_id": ["e1:R", "e1:R", "e1:FP1"], "driver_id": ["a", "b", "a"],
                            "team_id": ["t1", "t1", "t1"]})
    pre = _prerace()
    out = build_inputs(_StubView(pits, entries), pre, settings)
    p = out.layers.resolve()
    gap = {"a": 0.2, "b": 0.0, "c": 81.5 - 80.0, "d": 0.5}   # c has no time: slowest (80.5) + 1.0 s, assumed
    for d, t in zip(pre.driver_ids, pre.team_ids):
        total = p.get(f"pace.car_offset_s.{t}").value + p.get(f"pace.driver_offset_s.{d}").value
        assert total == pytest.approx(gap[d], abs=2e-4)
    assert p.get("pace.driver_offset_s.c").status == Status.ASSUMED
    assert p.get("pit.stationary_s.t1").value == pytest.approx(2.5)      # race stops in the window only
    assert p.get("pit.stationary_s.t1").sample_size == 2
    assert p.get("pit.stationary_s.t2").status == Status.ASSUMED         # no earlier stop: fallback
    assert "not covered" in p.get("overtake.p_max").evidence             # sepang has no prior: median
    assert p.get("overtake.p_max").value == overtaking_prior("sepang")[0]["overtake.p_max"]
    t = out.template
    assert t.grid == ("t1:b", "t1:a", "t2:d", "t2:c") and t.grid_kind == "official" and not t.synthetic
    assert {s.stints[0].end_lap for s in t.strategies} == {25}
    assert sum(p.get("circuit.sector_fraction").value) == pytest.approx(1.0)
    cfg = load_v0_config()
    assert p.get("pace.lap_noise_sd_s.a").value == cfg.value("lap_noise_sd_s")
    assert all(not q.is_missing for q in p.params.values())


# --- holdout exclusion in DataView (invented data) ---------------------------------------------------

def _frame(name, rows):
    frame = pd.DataFrame(rows)
    for col in schema.TABLES[name].columns:
        if col not in frame:
            frame[col] = None
    for col, val in (("source", "test"), ("retrieved_at", "2026-11-10T00:00:00Z"), ("status", "measured"), ("snapshot_id", "t")):
        frame[col] = val
    return schema.conform(name, frame[list(schema.TABLES[name].columns) + list(schema.PROVENANCE)])


def test_excluded_events_are_invisible_and_refused(tmp_path):
    t0 = datetime(2026, 7, 1, tzinfo=UTC)
    frames = {
        "events": _frame("events", [
            {"event_id": e, "season": 2026, "round": r, "name": e, "circuit_id": e, "format": "standard",
             "race_start": t0 + timedelta(days=7 * r), "completed": True, "holdout": r == 10, "available_from": t0}
            for e, r in (("2026-09-a", 9), ("2026-10-b", 10))]),
        "results": _frame("results", [
            {"session_id": f"{e}:R", "driver_id": "x", "team_id": "t", "classified": True, "finish_status": "FINISHED",
             "position": 1, "available_from": t0 + timedelta(days=7 * r, hours=2)}
            for e, r in (("2026-09-a", 9), ("2026-10-b", 10))]),
        "sessions": schema.empty("sessions"),
    }
    for name, frame in frames.items():
        frame.to_parquet(tmp_path / f"{name}.parquet", index=False)
    snap = Snapshot(tmp_path, {"snapshot_id": "2026@t", "tables": {n: len(f) for n, f in frames.items()}})
    later = t0 + timedelta(days=200)
    assert len(DataView(snap, later).table("results")) == 2
    view = DataView(snap, later, exclude_events={"2026-10-b"})
    assert view.table("results")["session_id"].tolist() == ["2026-09-a:R"]
    assert len(view.table("events")) == 2                      # the schedule stays complete
    for call in (lambda: view.table("results", event_id="2026-10-b"),
                 lambda: view.table("results", session_id="2026-10-b:R"),
                 lambda: view.pre_start_notices("2026-10-b")):
        with pytest.raises(LeakageError, match="holdout"):
            call()


# --- real frozen 2026 data ---------------------------------------------------------------------------

needs_raw = pytest.mark.skipif(not (RAW / "freeze").is_dir(),
                               reason="no local raw cache (run `uv run f1sim data freeze` to create it)")


@pytest.fixture(scope="module")
def real_snapshot(tmp_path_factory):
    return build_snapshot(tmp_path_factory.mktemp("snap"), 2026, raw_root=RAW)


class TracingView(DataView):
    """Records every table read: the view's as_of, the table, and the rows' events and latest availability."""

    reads: list[dict] = []

    def table(self, name, **kwargs):
        frame = super().table(name, **kwargs)
        if len(frame) and "available_from" in frame.columns:
            ev = frame["event_id"] if "event_id" in frame.columns else (
                frame["session_id"].str.rsplit(":", n=1).str[0] if "session_id" in frame.columns else None)
            TracingView.reads.append({"as_of": self.as_of, "table": name, "latest": frame["available_from"].max(),
                                      "events": set(ev) if ev is not None else set(),
                                      "sessions": set(frame["session_id"]) if "session_id" in frame.columns else set(),
                                      "excluded": self.exclude_events})
        return frame


TARGETS = ["2026-01-albert_park", "2026-11-hungaroring", "2026-12-zandvoort"]


@needs_raw
@pytest.mark.integration
def test_backtest_reads_nothing_after_its_as_of_and_nothing_from_the_holdout(real_snapshot, settings):
    TracingView.reads = []
    result = run_backtest(real_snapshot, settings, n_simulations=6, master_seed=3, events=TARGETS, bootstrap=50,
                          view_factory=TracingView, models=("v0", "v1"))
    assert [r.event_id for r in result.races] == TARGETS
    # model v1 learned from earlier races' laps, read through the traced race-start views
    assert any(r["table"] == "laps" and any(s.endswith(":R") for s in r["sessions"]) for r in TracingView.reads)
    reads = TracingView.reads
    assert reads, "the prediction path read nothing through the traced views"
    holdout = set(result.manifest["holdout_excluded"])
    assert {"2026-10-spa", "2026-14-madring", "2026-18-americas"} <= holdout
    starts = {r.event_id: r.race_start for r in result.races}
    for read in reads:
        assert read["latest"] <= pd.Timestamp(read["as_of"]), f"{read['table']} read past as_of"
        if read["table"] not in ("events", "sessions"):
            assert not (read["events"] & holdout), f"{read['table']} returned holdout rows"
    for event_id, start in starts.items():
        own = [r for r in reads if pd.Timestamp(r["as_of"]) == pd.Timestamp(start)]
        assert own, f"no traced read for {event_id}"
        for r in own:
            assert f"{event_id}:R" not in r["sessions"] or r["table"] in ("sessions", "entries", "race_control", "weather")
    # earlier races' results were used, through the race-start view, to fit the baselines (walk-forward)
    assert any(r["table"] == "results" and pd.Timestamp(r["as_of"]) == pd.Timestamp(starts["2026-12-zandvoort"])
               for r in reads)
    hung = next(r for r in result.races if r.event_id == "2026-11-hungaroring")
    assert hung.order_models["grid"].races == 9                 # rounds 1-9; round 10 is holdout


@needs_raw
@pytest.mark.integration
def test_holdout_races_cannot_be_backtested(real_snapshot, settings):
    with pytest.raises(LeakageError, match="holdout"):
        run_backtest(real_snapshot, settings, n_simulations=2, master_seed=1, events=["2026-10-spa"])
    # an id that can never exist: a real future race would turn into a holdout refusal once its schedule is public
    with pytest.raises(ConfigError, match="not a completed race"):
        run_backtest(real_snapshot, settings, n_simulations=2, master_seed=1, events=["2026-99-nowhere"])


def _perturbed(snap: Snapshot, after: pd.Timestamp) -> Snapshot:
    """Same snapshot, but every row published after `after` is scrambled."""
    cache = {}
    for name in snap.manifest["tables"]:
        frame = snap._load(name).copy()
        if name in schema.TABLES and "available_from" in frame.columns:
            late = frame["available_from"] > after
            if name == "results":
                # every car gets a position (each session upside down), so that the ones now marked classified have one
                upside_down = frame.loc[late].groupby("session_id").cumcount(ascending=False) + 1
                frame.loc[late, "position"] = upside_down.astype(frame["position"].dtype)
                frame.loc[late, "classified"] = ~frame.loc[late, "classified"].astype(bool)
            for col in ("lap_time_s", "stationary_time_s", "q1_s", "q2_s", "q3_s"):
                if col in frame.columns:
                    frame.loc[late, col] = frame.loc[late, col] + 7.0
            if name == "grids":
                frame.loc[late, "position"] = frame.loc[late, "position"][::-1].to_numpy()
        cache[name] = frame
    return Snapshot(snap.path, snap.manifest, cache)


@needs_raw
@pytest.mark.integration
def test_prediction_is_unchanged_when_later_data_change(real_snapshot, settings):
    target = "2026-11-hungaroring"
    start = DataView(real_snapshot, datetime(2027, 1, 1, tzinfo=UTC)).table("events", event_id=target)["race_start"].iloc[0]
    kwargs = dict(n_simulations=6, master_seed=9, events=[target], bootstrap=20, models=("v0", "v1"))
    a = run_backtest(real_snapshot, settings, **kwargs).races[0]
    b = run_backtest(_perturbed(real_snapshot, start), settings, **kwargs).races[0]
    assert a.params_hash == b.params_hash and a.template_hash == b.template_hash
    assert set(a.params_hash) == {"v0", "v1"}
    for p in a.forecasts:
        assert np.array_equal(a.forecasts[p].counts, b.forecasts[p].counts), p
    assert not np.array_equal(a.outcome.classified, b.outcome.classified)   # the scoring did see the change


@needs_raw
@pytest.mark.integration
def test_backtest_is_reproducible_stored_and_independent_of_workers(real_snapshot, settings, tmp_path):
    events = ["2026-19-rodriguez", "2026-20-interlagos"]
    one = run_backtest(real_snapshot, settings, n_simulations=8, master_seed=21, events=events, bootstrap=100,
                       store_root=tmp_path)
    two = run_backtest(real_snapshot, settings, n_simulations=8, master_seed=21, events=events, bootstrap=100, workers=2)
    for r1, r2 in zip(one.races, two.races):
        for p in PREDICTORS:
            assert np.array_equal(r1.forecasts[p].counts, r2.forecasts[p].counts)
        assert r1.metrics == r2.metrics
    assert one.summary == two.summary
    folder = one.path
    assert folder is not None and (folder / "manifest.json").exists()
    for name in ("metrics", "forecasts", "outcomes", "params"):
        assert (folder / f"{name}.parquet").exists()
    assert one.manifest["events"] == events and one.manifest["n_simulations"] == 8
    sim = one.races[0].forecasts[SIMULATOR]
    assert sim.samples == 8 and sim.counts.shape == (22, 23)
    text = render_summary(one)
    assert "simulator v0" in text and "grid order" in text and "holdout excluded" in text
    assert "| simulator v0 |" in render_markdown(one)


@needs_raw
@pytest.mark.integration
def test_v0_inputs_for_a_real_race(real_snapshot, settings):
    from f1sim.estimation.prerace import read_prerace

    target = "2026-20-interlagos"
    start = DataView(real_snapshot, datetime(2027, 1, 1, tzinfo=UTC)).table("events", event_id=target)["race_start"].iloc[0]
    view = DataView(real_snapshot, start.to_pydatetime())
    pre = read_prerace(view, target)
    grid = view.table("grids", event_id=target)
    official = grid[(grid["session_code"] == "R") & (grid["grid_kind"] == "official")]
    assert pre.n == len(official)
    out = build_inputs(view, pre, settings)
    slotted = official[official["position"].notna()].sort_values("position")["driver_id"].tolist()
    assert [c.split(":")[1] for c in out.template.grid][: len(slotted)] == slotted
    params = out.layers.resolve()
    assert not any(p.is_missing for p in params.params.values())
    counts = params.status_counts()
    assert counts.get("estimated", 0) > 0 and counts.get("assumed", 0) > 0


@needs_raw
@pytest.mark.integration
def test_v1_inputs_for_a_real_race_from_earlier_races_only(real_snapshot, settings):
    from f1sim.estimation.history import FactsCache
    from f1sim.estimation.prerace import read_prerace
    from f1sim.estimation.v1 import build_inputs_v1
    from f1sim.experiments.assemble import build_race_config

    target = "2026-12-zandvoort"
    allv = DataView(real_snapshot, datetime(2027, 1, 1, tzinfo=UTC))
    start = allv.table("events", event_id=target)["race_start"].iloc[0].to_pydatetime()
    hold = {"2026-10-spa", "2026-14-madring", "2026-18-americas", "2026-21-vegas", "2026-22-losail", "2026-23-yas_marina"}
    view = DataView(real_snapshot, start, exclude_events=hold)
    earlier = ["2026-01-albert_park", "2026-08-red_bull_ring", "2026-11-hungaroring"]
    cache = FactsCache()
    history = [cache.get(view, e) for e in earlier]
    out = build_inputs_v1(view, read_prerace(view, target), settings, history)
    p = out.layers.resolve()
    assert not any(q.is_missing for q in p.params.values())
    assert out.prediction.history_rounds == (1, 8, 11)
    assert out.prediction.car_sd_s > 0 and out.prediction.driver_sd_s > 0
    assert len({s.stints[0].compound for s in out.template.strategies}) == 1         # one common plan
    plan = out.template.strategies[0].stints
    assert len({s.compound for s in plan}) >= 2                                      # two dry specifications
    cfg = build_race_config(out.template, p.to_engine_values(None), 1, 0)
    assert cfg.tyres.deg_table_s is not None and cfg.tyres.deg_table_s.shape[:2] == (cfg.cars.n, 3)
    assert cfg.fuel.time_per_kg_s.min() >= 0
