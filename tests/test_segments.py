"""Stage 4b: telemetry traces, alignment, segmentation, profiles, clipping and the explanation.

A synthetic lap with a known layout (two straights, two braking zones, two corners, two traction zones) is
driven at a known speed profile and sampled about every 0.24 s, like OpenF1 car data. Every number in it is
invented test input. Real-data tests read the frozen telemetry and are skipped with a reason where it is
absent.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from f1sim.data import schema
from f1sim.data.asof import DataView
from f1sim.data.raw_cache import RawCache, Response
from f1sim.data.snapshot import Snapshot
from f1sim.data.sources.openf1 import car_data_url
from f1sim.errors import ConfigError, LeakageError, MissingDataError
from f1sim.estimation import segments as sg
from f1sim.estimation.explain import bootstrap_gaps
from f1sim.estimation.profiles import clipping, segment_table, team_profile
from f1sim.estimation.traces import DriverTelemetry, lap_trace, lap_traces, reference_speed

UTC = timezone.utc
ROOT = Path(__file__).resolve().parent.parent
L = 2000.0
PTS = [(0, 75), (550, 82), (600, 82), (700, 25), (760, 24), (900, 60), (1450, 82), (1500, 82), (1580, 30),
       (1640, 29), (1800, 70), (2000, 75)]
T0 = datetime(2026, 7, 1, 13, 0, tzinfo=UTC)


def _profile(d):
    x, y = zip(*PTS)
    return np.interp(d % L, x, y)


def _controls(d):
    d = d % L
    brake = ((600 <= d) & (d < 700)) | ((1500 <= d) & (d < 1580))
    full = (d < 600) | ((900 <= d) & (d < 1500)) | (d >= 1800)
    return np.where(brake, 0.0, np.where(full, 100.0, 40.0)), brake


def synthetic_run(laps=3, dt=0.24, jitter=0.0, profile=_profile, seed=0):
    """Continuous telemetry for `laps` laps, and the laps table (lap_number, lap_start, lap_time_s)."""
    rng = np.random.default_rng(seed)
    t, d, h = 0.0, 0.0, 0.005
    times, dists = [0.0], [0.0]
    while d < laps * L + 50:
        d += profile(d) * h
        t += h
        times.append(t)
        dists.append(d)
    times, dists = np.array(times), np.array(dists)
    starts = np.interp(np.arange(laps + 1) * L, dists, times)
    sample_t = np.arange(0.0, times[-1], dt) + (rng.uniform(-jitter, jitter, int(np.ceil(times[-1] / dt))) if jitter else 0)
    sample_t = np.sort(sample_t[(sample_t >= 0) & (sample_t <= times[-1])])
    sd = np.interp(sample_t, times, dists)
    v = profile(sd)
    thr, brk = _controls(sd)
    car = pd.DataFrame({"time": [pd.Timestamp(T0) + pd.Timedelta(seconds=float(s)) for s in sample_t],
                        "speed_mps": v, "throttle": thr, "brake": brk})
    laps_df = pd.DataFrame({"lap_number": np.arange(1, laps + 1),
                            "lap_start": [pd.Timestamp(T0) + pd.Timedelta(seconds=float(s)) for s in starts[:-1]],
                            "lap_time_s": np.diff(starts)})
    return car, laps_df


# --- traces and alignment -----------------------------------------------------------------------------

def test_lap_trace_distance_time_and_segment_times():
    car, laps = synthetic_run(laps=2)
    traces = lap_traces(car, laps, "x", L)
    assert len(traces) == 2
    tr = traces[0]
    assert abs(tr.scale - 1) < 0.005                      # integrated distance agrees with the layout
    assert tr.time_at(np.array([L]))[0] == pytest.approx(tr.lap_time_s)
    b = np.array([0.0, 600.0, 760.0, 1500.0, L])
    times = tr.segment_times(b)
    assert times.sum() == pytest.approx(tr.lap_time_s)
    fine = np.linspace(0, 600, 6001)                       # true time over the first 600 m: integral of 1/v
    assert times[0] == pytest.approx(np.trapezoid(1 / _profile(fine), fine), rel=0.01)


def test_alignment_recovers_a_planted_clock_offset():
    car, laps = synthetic_run(laps=4)
    ref = reference_speed(lap_traces(car, laps.head(2), "x", L), L)
    shifted = laps.assign(lap_start=laps["lap_start"] - pd.Timedelta(seconds=3.7))   # reported 3.7 s early
    aligned = lap_traces(car, shifted, "x", L, reference=ref)
    assert len(aligned) >= 3
    for tr in aligned:
        assert tr.offset_s == pytest.approx(3.7, abs=0.06) and tr.correlation > 0.99
    unaligned = lap_traces(car, shifted.iloc[1:3], "x", L)
    good = lap_traces(car, laps.iloc[1:3], "x", L)
    b = np.array([0.0, 700.0, 1500.0, L])
    err_un = abs(unaligned[0].segment_times(b) - good[0].segment_times(b)).max()
    err_al = abs(aligned[1].segment_times(b) - good[0].segment_times(b)).max()
    assert err_al < 0.05 < err_un


def test_stale_and_gappy_laps_are_rejected():
    car, laps = synthetic_run(laps=3)
    stale = car.copy()
    lap2 = (stale["time"] >= laps["lap_start"][1]) & (stale["time"] < laps["lap_start"][2])
    idx = np.flatnonzero(lap2.to_numpy())
    hold = idx[::5]                                    # hold each value for the next four samples
    for i in hold:
        stale.loc[i + 1:i + 4, "speed_mps"] = stale.loc[i, "speed_mps"]
    got = [tr.lap_number for tr in lap_traces(stale, laps, "x", L)]
    assert got == [1, 3]
    gappy = car[~((car["time"] > laps["lap_start"][2] + pd.Timedelta(seconds=10))
                  & (car["time"] < laps["lap_start"][2] + pd.Timedelta(seconds=13)))]
    assert [tr.lap_number for tr in lap_traces(gappy, laps, "x", L)] == [1, 2]


# --- segmentation -----------------------------------------------------------------------------------

def _segmentation(**over):
    car, laps = synthetic_run(laps=3)
    traces = lap_traces(car, laps, "x", L)
    return sg.segment_circuit(traces, circuit_id="synthetic", event_id="2026-90-x", session_id="2026-90-x:Q",
                              lap_length_m=L, sector_ends_m=(720.0, 1610.0, L), **over)


def test_segmentation_finds_the_layout_and_respects_sectors():
    seg = _segmentation()
    kind_at = {d: next(s.kind for s in seg.segments if s.start_m <= d < s.end_m) for d in
               (300, 640, 740, 850, 1200, 1540, 1640, 1720, 1900)}
    assert kind_at == {300: "straight", 640: "braking", 740: "corner", 850: "traction", 1200: "straight",
                       1540: "braking", 1640: "corner", 1720: "traction", 1900: "straight"}
    seg.validate()
    assert any(abs(s.end_m - 720.0) < 1e-9 for s in seg.segments)      # cut at the sector line
    assert [s.length_m >= 400 for s in seg.main_straights()] and len(seg.main_straights()) >= 1
    corner = next(s for s in seg.segments if s.start_m <= 740 < s.end_m)
    assert corner.v_min_mps == pytest.approx(24, abs=0.5)


def test_segment_file_round_trip_and_validation(tmp_path):
    seg = _segmentation()
    path = sg.save(seg, 2026, root=tmp_path)
    back = sg.load(2026, "synthetic", root=tmp_path)
    assert [(s.kind, round(s.start_m, 1), round(s.end_m, 1)) for s in back.segments] == \
           [(s.kind, round(s.start_m, 1), round(s.end_m, 1)) for s in seg.segments]
    text = path.read_text(encoding="utf-8")
    assert text.startswith("# Circuit segments for synthetic")
    raw = __import__("yaml").safe_load(text)
    raw["segments"][1]["start_m"] += 10.0                               # a gap
    path.write_text(__import__("yaml").safe_dump(raw), encoding="utf-8")
    with pytest.raises(ConfigError, match="gap or overlap"):
        sg.load(2026, "synthetic", root=tmp_path)
    with pytest.raises(MissingDataError):
        sg.load(2026, "nowhere", root=tmp_path)


def test_sector_ends_from_timed_sectors():
    car, laps = synthetic_run(laps=3)
    traces = lap_traces(car, laps, "x", L)
    times = {}
    for tr in traces:
        t1, t2 = tr.time_at(np.array([720.0, 1610.0]))
        times[("x", tr.lap_number)] = (float(t1), float(t2 - t1))
    ends = sg.sector_ends_from_timing(traces, times, L)
    assert ends[0] == pytest.approx(720.0, abs=1.0) and ends[1] == pytest.approx(1610.0, abs=1.0) and ends[2] == L
    assert sg.sector_ends_from_timing(traces[:2], times, L) is None          # too few laps


def test_every_committed_circuit_file_loads_and_validates():
    files = sorted((ROOT / "f1sim" / "config" / "circuits" / "2026").glob("*.yaml"))
    assert files, "no circuit files"
    for f in files:
        seg = sg.load(2026, f.stem)                        # validate() runs on load
        assert seg.circuit_id == f.stem and len(seg.segments) >= 10


def test_short_pieces_are_split_not_swallowed():
    runs = [["corner#1", 0, 100], ["traction", 100, 120], ["corner#2", 120, 160], ["braking", 160, 175],
            ["corner#3", 175, 300]]
    out = sg._merge_short(runs, 40.0, 5.0)
    assert [r[0] for r in out] == ["corner#1", "corner#2", "corner#3"]  # three corners stay three corners
    assert out[0][2] == 110 and out[1][1] == 110


# --- profiles, clipping, bootstrap -------------------------------------------------------------------

CLIP_PTS = [(0, 75), (300, 82), (550, 78), (600, 78)] + PTS[3:]


def _clip_profile(d):
    """As the layout, but on the first straight the speed peaks at 82 m/s (300 m) and fades to 78 by 550 m,
    still at full throttle, before braking at 600 m."""
    x, y = zip(*CLIP_PTS)
    return np.interp(np.asarray(d) % L, x, y)


def test_clipping_index():
    seg = _segmentation()
    car, laps = synthetic_run(laps=3, profile=_clip_profile)
    traces = {"a": lap_traces(car, laps, "a", L)}
    cl = clipping(traces, seg, {"a": "t1"}).set_index("straight")
    first = cl.loc[[s.index for s in seg.main_straights() if s.start_m == 0][0]]
    assert first["clip"] == pytest.approx(4 / 82, abs=0.01)
    plain, plaps = synthetic_run(laps=3)
    flat = clipping({"a": lap_traces(plain, plaps, "a", L)}, seg, {"a": "t1"})
    assert flat["clip"].max() < 0.01


def test_team_profile_and_bootstrap_recover_a_planted_gap():
    seg = _segmentation()
    rows = []
    rng = np.random.default_rng(2)
    corner = {s.index for s in seg.segments if s.kind == "corner"}
    for team, extra in (("t1", 0.0), ("t2", 0.05), ("t3", 0.2)):
        for drv in (f"{team}a", f"{team}b"):
            for lap in range(20):
                for s in seg.segments:
                    base = s.length_m / 50
                    rows.append({"driver_id": drv, "team_id": team, "lap_number": lap, "segment": s.index,
                                 "kind": s.kind, "sector": s.sector, "lap_time_s": 40.0,
                                 "time_s": base + (extra if s.index in corner else 0.0) + rng.normal(0, 0.01)})
    table = pd.DataFrame(rows)
    prof = team_profile(table, seg)
    n_corners = len(corner)
    assert prof.by_kind.loc["t2", "corner"] - prof.by_kind.loc["t1", "corner"] == pytest.approx(0.05 * n_corners, abs=0.01)
    assert abs(prof.by_kind.loc["t2", "straight"] - prof.by_kind.loc["t1", "straight"]) < 0.01
    iv = bootstrap_gaps(table, seg, "t1", ("t2", "t3"), replicates=200)
    lo, hi = iv["t2"]["corner"]
    assert lo < -0.05 * n_corners < hi and hi < 0
    assert iv["t3"]["whole lap"][1] < 0


# --- the telemetry read path keeps the leakage rule ---------------------------------------------------

def _frame(name, rows):
    frame = pd.DataFrame(rows)
    for col in schema.TABLES[name].columns:
        if col not in frame:
            frame[col] = None
    for col, val in (("source", "test"), ("retrieved_at", "2026-11-10T00:00:00Z"), ("status", "measured"), ("snapshot_id", "t")):
        frame[col] = val
    return schema.conform(name, frame[list(schema.TABLES[name].columns) + list(schema.PROVENANCE)])


def test_telemetry_is_readable_only_when_the_sessions_laps_are(tmp_path):
    end = T0 + timedelta(hours=1)
    frames = {
        "events": _frame("events", [{"event_id": "2026-09-a", "season": 2026, "round": 9, "name": "A", "circuit_id": "a",
                                     "format": "standard", "race_start": T0 + timedelta(days=1), "available_from": T0}]),
        "sessions": _frame("sessions", [{"session_id": "2026-09-a:Q", "event_id": "2026-09-a", "session_code": "Q",
                                         "openf1_session_key": 777, "scheduled_start": T0, "scheduled_end": end,
                                         "available_from": T0 - timedelta(days=9)}]),
        "laps": _frame("laps", [{"session_id": "2026-09-a:Q", "driver_id": "x", "lap_number": 1, "lap_time_s": 80.0,
                                 "available_from": end}]),
        "entries": _frame("entries", [{"session_id": "2026-09-a:Q", "car_id": "t:x", "driver_id": "x", "team_id": "t",
                                       "car_number": 16, "available_from": T0}]),
    }
    snap_dir = tmp_path / "snap"
    snap_dir.mkdir()
    for name, frame in frames.items():
        frame.to_parquet(snap_dir / f"{name}.parquet", index=False)
    snap = Snapshot(snap_dir, {"snapshot_id": "2026@t", "tables": {n: len(f) for n, f in frames.items()}})
    raw = tmp_path / "raw"
    body = json.dumps([{"date": "2026-07-01T13:00:00.000Z", "speed": 360, "throttle": 100, "brake": 0, "n_gear": 8,
                        "rpm": 11000}]).encode()
    RawCache(raw).put("openf1", car_data_url(777, 16), Response(200, {}, body), T0)
    with pytest.raises(LeakageError):
        DataView(snap, end - timedelta(minutes=1), raw_root=raw).telemetry("2026-09-a:Q", "x")
    car = DataView(snap, end, raw_root=raw).telemetry("2026-09-a:Q", "x")
    assert car["speed_mps"].tolist() == [pytest.approx(100.0)] and bool(car["brake"].iloc[0]) is False
    with pytest.raises(LeakageError, match="holdout"):
        DataView(snap, end, raw_root=raw, exclude_events={"2026-09-a"}).telemetry("2026-09-a:Q", "x")
    with pytest.raises(MissingDataError, match="not frozen"):
        DataView(snap, end, raw_root=tmp_path / "empty").telemetry("2026-09-a:Q", "x")


# --- real frozen telemetry ---------------------------------------------------------------------------

needs_telemetry = pytest.mark.skipif(not (ROOT / "data" / "raw" / "openf1" / "v1" / "car_data").is_dir(),
                                     reason="no frozen telemetry (run `uv run f1sim data telemetry`)")


@pytest.fixture(scope="module")
def now_view():
    from f1sim.data.snapshot import latest_snapshot
    from f1sim.validation.backtest import holdout_event_ids

    snap = latest_snapshot(ROOT / "data", 2026)
    now = datetime.now(UTC)
    return DataView(snap, now, exclude_events=holdout_event_ids(snap, now))


@needs_telemetry
@pytest.mark.integration
def test_mexico_city_segments_and_explanation(now_view):
    from f1sim.estimation.explain import explain
    from f1sim.estimation.profiles import event_traces

    seg = sg.load(2026, "rodriguez")
    assert seg.event_id == "2026-19-rodriguez" and len(seg.main_straights()) == 2
    assert sum(1 for s in seg.segments if s.kind == "corner") >= 8
    L_mex = float(now_view.table("events", event_id="2026-19-rodriguez").iloc[0]["lap_length_m"])
    et = event_traces(now_view, "2026-19-rodriguez", L_mex)
    assert sum(len(v) for v in et.quali.values()) >= 40
    assert sum(len(v) for v in et.race.values()) >= 0.9 * et.candidates["R"]
    assert max(abs(tr.offset_s) for v in et.race.values() for tr in v) < 2.0
    text = explain(now_view, "2026-19-rodriguez", "ferrari", seg, et)
    assert "## Findings" in text and "### Clipping index" in text and "vs field median" in text


@needs_telemetry
@pytest.mark.integration
def test_stale_hungary_race_telemetry_is_rejected(now_view):
    from f1sim.estimation.profiles import event_traces

    L_hun = float(now_view.table("events", event_id="2026-11-hungaroring").iloc[0]["lap_length_m"])
    et = event_traces(now_view, "2026-11-hungaroring", L_hun)
    assert sum(len(v) for v in et.quali.values()) >= 40
    assert sum(len(v) for v in et.race.values()) < 0.15 * et.candidates["R"]   # OpenF1 held stale values (D-047)
