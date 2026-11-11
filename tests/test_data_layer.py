"""Stage 2a data layer: parsing, crosswalk, schema checks, DataView and leakage (brief 7.3, 16).

Two kinds of test:
- unit tests on small invented inputs (always run);
- integration tests on the local raw cache from `f1sim data freeze` (skipped, with the reason printed,
  where that cache is absent). They use round 20 (São Paulo) and round 4 (Miami) only: neither is a
  holdout race (P-005).
"""
from __future__ import annotations

import ast
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import pytest

from f1sim.data import normalise as nz
from f1sim.data import schema
from f1sim.data.asof import DataView
from f1sim.data.crosswalk import DriverMap, match_events
from f1sim.data.snapshot import Snapshot, build_snapshot
from f1sim.errors import ConfigError, CrosswalkError, LeakageError, ValidationError

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
UTC = timezone.utc


# --- parsing ---------------------------------------------------------------------------------------

def test_time_and_gap_parsing():
    assert nz.lap_time_s("1:31.953") == pytest.approx(91.953)
    assert nz.lap_time_s("24.394") == pytest.approx(24.394)
    assert nz.lap_time_s("1:00:02.5") == pytest.approx(3602.5)
    assert nz.lap_time_s("") is None and nz.lap_time_s(None) is None
    with pytest.raises(ValidationError):
        nz.lap_time_s("DNF")
    assert nz.gap(1.234) == (1.234, 0)
    assert nz.gap("+1 LAP") == (None, 1) and nz.gap("+3 LAPS") == (None, 3)
    assert nz.gap(None) == (None, None)


@pytest.mark.parametrize("message, flag, kind", [
    ("SAFETY CAR DEPLOYED", None, "SC_DEPLOYED"), ("SAFETY CAR IN THIS LAP", None, "SC_IN"),
    ("VSC DEPLOYED", None, "VSC_DEPLOYED"), ("VSC ENDING", None, "VSC_ENDING"),
    ("RED FLAG - RACE SUSPENDED", None, "RED_FLAG"), ("CHEQUERED FLAG", "CHEQUERED", "CHEQUERED"),
    ("LOW GRIP CONDITIONS", None, "LOW_GRIP_ON"), ("NORMAL GRIP CONDITIONS", None, "LOW_GRIP_OFF"),
    ("OVERTAKE ENABLED", None, "OVERTAKE_ENABLED"), ("RISK OF RAIN FOR THE F1 RACE IS 80%", None, "RAIN_RISK"),
    ("FIA STEWARDS: 5 SECOND TIME PENALTY FOR CAR 23 (ALB)", None, "PENALTY"),
    ("CLEAR IN TRACK SECTOR 1", "CLEAR", "OTHER"),
])
def test_race_control_messages_are_classified(message, flag, kind):
    assert nz.rc_kind(message, "Other", flag) == kind


@pytest.mark.parametrize("text, status, expected", [
    ("1", "Finished", (True, "FINISHED")), ("12", "Lapped", (True, "LAPPED")), ("13", "+2 Laps", (True, "LAPPED")),
    ("18", "Retired", (True, "RETIRED")), ("R", "Retired", (False, "RETIRED")), ("W", "Did not start", (False, "DNS")),
    ("D", "Disqualified", (False, "DSQ")), ("N", "Not classified", (False, "NOT_CLASSIFIED")),
])
def test_finish_status(text, status, expected):
    assert nz.finish_status(text, status) == expected


# --- crosswalk -------------------------------------------------------------------------------------

def test_driver_mapping_steps_and_refusal():
    season = [{"driverId": "leclerc", "familyName": "Leclerc", "permanentNumber": "16", "code": "LEC"},
              {"driverId": "ocon", "familyName": "Ocon", "permanentNumber": "31", "code": "OCO"},
              {"driverId": "dino_beganovic", "familyName": "Beganović"},
              {"driverId": "a_smith", "familyName": "Smith"}, {"driverId": "b_smith", "familyName": "Smith"}]
    dm = DriverMap(season)
    assert dm.resolve(16, "Leclerc", {16: "leclerc"}, "x") == ("leclerc", "weekend_number")
    assert dm.resolve(31, "OCON", {}, "x") == ("ocon", "permanent_number")
    assert dm.resolve(38, "BEGANOVIC", {}, "x") == ("dino_beganovic", "family_name")   # accents ignored
    with pytest.raises(CrosswalkError, match="2 family-name matches"):
        dm.resolve(99, "Smith", {}, "x")
    with pytest.raises(CrosswalkError, match="0 family-name"):
        dm.resolve(7, "Nobody", {}, "x")


def _meeting(key, name, start, end, cancelled=False):
    return {"meeting_key": key, "meeting_name": name, "date_start": start, "date_end": end,
            "is_cancelled": cancelled, "circuit_key": 1}


def test_events_match_by_date_and_the_earlier_start_wins():
    meetings = [_meeting(1, "Alpha Grand Prix", "2026-05-01T16:00:00+00:00", "2026-05-03T19:00:00+00:00"),
                _meeting(2, "Pre-Season Testing", "2026-02-20T08:00:00+00:00", "2026-02-22T17:00:00+00:00"),
                _meeting(3, "Gone Grand Prix", "2026-04-10T08:00:00+00:00", "2026-04-12T17:00:00+00:00", True)]
    sessions = [{"session_key": 10, "meeting_key": 1, "session_name": "Race", "session_type": "Race",
                 "date_start": "2026-05-03T17:00:00+00:00", "date_end": "2026-05-03T19:00:00+00:00", "is_cancelled": False}]
    races = [{"season": "2026", "round": "4", "raceName": "Alpha Grand Prix", "date": "2026-05-03", "time": "20:00:00Z",
              "Circuit": {"circuitId": "alpha"}}]
    [m] = match_events(meetings, sessions, races)
    assert m.event_id == "2026-04-alpha"
    assert m.race_start == datetime(2026, 5, 3, 17, 0, tzinfo=UTC)          # OpenF1's earlier time
    assert m.discrepancies and m.discrepancies[0]["field"] == "race_start"
    with pytest.raises(CrosswalkError, match="matches 0"):
        match_events(meetings, sessions, [{**races[0], "date": "2026-06-30"}])


# --- schema ----------------------------------------------------------------------------------------

def _laps(rows):
    frame = pd.DataFrame(rows)
    for col in schema.TABLES["laps"].columns:
        if col not in frame:
            frame[col] = None
    frame["source"], frame["retrieved_at"], frame["status"], frame["snapshot_id"] = "test", "2026-11-11T00:00:00Z", "measured", None
    frame["available_from"] = "2026-11-08T19:00:00Z"
    return schema.conform("laps", frame[list(schema.TABLES["laps"].columns) + list(schema.PROVENANCE)])


def test_duplicate_keys_and_missing_keys_are_refused_with_row_numbers():
    base = {"session_id": "e:R", "driver_id": "leclerc", "lap_number": 1, "lap_time_s": 91.2}
    with pytest.raises(ValidationError) as err:
        schema.validate("laps", _laps([base, base]))
    assert "share a key" in err.value.problems[0]
    with pytest.raises(ValidationError) as err:
        schema.validate("laps", _laps([{**base, "driver_id": None}]))
    assert "driver_id is missing in 1 row(s), first rows [0]" in err.value.problems[0]
    missing_lap_time = _laps([{**base, "lap_time_s": None}])
    schema.validate("laps", missing_lap_time)                         # a missing measurement is allowed ...
    assert missing_lap_time["lap_time_s"].isna().iloc[0]              # ... and stays missing, never 0


def test_a_wrongly_typed_column_is_refused():
    frame = _laps([{"session_id": "e:R", "driver_id": "x", "lap_number": 1}]).astype({"lap_number": object})
    frame.loc[0, "lap_number"] = "one"
    with pytest.raises(ValidationError, match="lap_number is not Int16"):
        schema.conform("laps", frame)


# --- DataView on an invented snapshot ---------------------------------------------------------------

RACE_START = datetime(2026, 11, 8, 17, 0, tzinfo=UTC)
RACE_END = datetime(2026, 11, 8, 18, 50, tzinfo=UTC)


def _frame(name, rows):
    frame = pd.DataFrame(rows)
    cols = schema.TABLES[name].columns
    for col in cols:
        if col not in frame:
            frame[col] = None
    for col, val in (("source", "test"), ("retrieved_at", "2026-11-10T00:00:00Z"), ("status", "measured"), ("snapshot_id", "t")):
        frame[col] = val
    return schema.conform(name, frame[list(cols) + list(schema.PROVENANCE)])


@pytest.fixture
def tiny_snapshot(tmp_path):
    frames = {
        "events": _frame("events", [{"event_id": "2026-20-x", "season": 2026, "round": 20, "name": "X", "circuit_id": "x",
                                     "format": "standard", "race_start": RACE_START, "completed": True, "holdout": False,
                                     "available_from": RACE_START - timedelta(days=9)}]),
        "sessions": _frame("sessions", [
            {"session_id": "2026-20-x:Q", "event_id": "2026-20-x", "session_code": "Q", "scheduled_start": RACE_START - timedelta(days=1),
             "scheduled_end": RACE_START - timedelta(hours=23), "actual_end": RACE_START - timedelta(hours=22), "has_data": True,
             "available_from": RACE_START - timedelta(days=9)},
            {"session_id": "2026-20-x:R", "event_id": "2026-20-x", "session_code": "R", "scheduled_start": RACE_START,
             "scheduled_end": RACE_START + timedelta(hours=2), "actual_start": RACE_START + timedelta(minutes=4),
             "actual_end": RACE_END, "has_data": True, "available_from": RACE_START - timedelta(days=9)}]),
        "laps": _frame("laps", [
            {"session_id": "2026-20-x:Q", "driver_id": "leclerc", "lap_number": 3, "lap_time_s": 70.1,
             "available_from": RACE_START - timedelta(hours=22)},
            {"session_id": "2026-20-x:R", "driver_id": "leclerc", "lap_number": 1, "lap_time_s": 91.0,
             "available_from": RACE_END}]),
        "race_control": _frame("race_control", [
            {"session_id": "2026-20-x:R", "sequence": 0, "time": RACE_START - timedelta(minutes=12), "message": "RISK OF RAIN",
             "kind": "RAIN_RISK", "available_from": RACE_START - timedelta(minutes=12)},
            {"session_id": "2026-20-x:R", "sequence": 1, "time": RACE_START + timedelta(minutes=30), "message": "SAFETY CAR DEPLOYED",
             "kind": "SC_DEPLOYED", "available_from": RACE_START + timedelta(minutes=30)}]),
        "discrepancies": schema.empty("discrepancies"),
    }
    for name, frame in frames.items():
        frame.to_parquet(tmp_path / f"{name}.parquet", index=False)
    manifest = {"snapshot_id": "2026@test", "tables": {n: len(f) for n, f in frames.items()}}
    return Snapshot(tmp_path, manifest)


def test_race_data_cannot_be_read_before_the_race_ends(tiny_snapshot):
    view = DataView(tiny_snapshot, RACE_START)
    with pytest.raises(LeakageError, match="becomes available"):
        view.table("laps", session_id="2026-20-x:R")
    assert view.table("laps", session_id="2026-20-x:Q")["lap_time_s"].tolist() == [70.1]
    assert view.table("laps", event_id="2026-20-x")["session_id"].tolist() == ["2026-20-x:Q"]
    after = DataView(tiny_snapshot, RACE_END)
    assert len(after.table("laps", session_id="2026-20-x:R")) == 1


def test_pre_start_notices_are_readable_and_nothing_later(tiny_snapshot):
    view = DataView(tiny_snapshot, RACE_START)
    assert view.pre_start_notices("2026-20-x")["message"].tolist() == ["RISK OF RAIN"]
    assert view.table("race_control", session_id="2026-20-x:R")["kind"].tolist() == ["RAIN_RISK"]


def test_outcome_hints_are_masked_until_the_race_has_ended(tiny_snapshot):
    before = DataView(tiny_snapshot, RACE_START)
    assert before.table("events")["completed"].isna().all()
    race = before.table("sessions", session_id="2026-20-x:R").iloc[0]
    assert pd.isna(race["actual_end"]) and pd.isna(race["actual_start"]) and pd.isna(race["has_data"])
    assert not pd.isna(before.table("sessions", session_id="2026-20-x:Q").iloc[0]["actual_end"])
    after = DataView(tiny_snapshot, RACE_END + timedelta(minutes=1))
    assert bool(after.table("events")["completed"].iloc[0]) is True


def test_audit_tables_and_naive_times_are_refused(tiny_snapshot):
    with pytest.raises(ConfigError, match="audit"):
        DataView(tiny_snapshot, RACE_START).table("discrepancies")
    with pytest.raises(ConfigError, match="time-zone"):
        DataView(tiny_snapshot, datetime(2026, 11, 8, 17, 0))


def test_only_the_snapshot_module_reads_processed_data():
    readers = []
    for path in sorted((ROOT / "f1sim").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and node.attr == "read_parquet":
                readers.append(path.relative_to(ROOT).as_posix())
            if isinstance(node, ast.Constant) and node.value == "processed":
                readers.append(path.relative_to(ROOT).as_posix() + " (processed path)")
    # Allowed: the snapshot module; the importer, which reads files you supply and its own stored imports
    # (inputs, like the raw cache); and experiment storage, which reads experiment tables only.
    assert sorted(set(readers)) == ["f1sim/data/importer.py", "f1sim/data/snapshot.py",
                                    "f1sim/data/snapshot.py (processed path)", "f1sim/experiments/storage.py"]


# --- integration: the real frozen 2026 data --------------------------------------------------------

needs_raw = pytest.mark.skipif(not (RAW / "freeze").is_dir(),
                               reason="no local raw cache (run `uv run f1sim data freeze` to create it)")


@pytest.fixture(scope="module")
def real(tmp_path_factory):
    """A snapshot of the real raw cache, written to a temporary folder (never into ./data)."""
    out = tmp_path_factory.mktemp("snap")
    return build_snapshot(out, 2026, raw_root=RAW), out


@needs_raw
@pytest.mark.integration
def test_real_snapshot_sao_paulo_matches_the_stage0_cross_checks(real):
    snap, _ = real
    view = DataView(snap, datetime(2026, 11, 11, tzinfo=UTC))
    sid = "2026-20-interlagos:R"
    results = view.table("results", session_id=sid)
    assert len(results) == 22 and results["classified"].sum() == 20
    d = snap.audit("discrepancies")
    assert not ((d["table"] == "results") & d["key"].str.startswith(sid)).any()   # Jolpica and OpenF1 agree
    lec_lap1 = d[(d["table"] == "laps") & (d["key"] == f"{sid} leclerc lap 1")]
    assert lec_lap1[["value_a", "value_b"]].values.tolist() == [["101.035", "100.662"]]   # as found in Stage 0
    pit = view.table("pit_stops", session_id=sid)
    ham = pit[(pit["driver_id"] == "hamilton") & (pit["lap_number"] == 14)]
    assert ham["lane_time_s"].tolist() == [24.394] and ham["jolpica_lane_time_s"].tolist() == [24.394]
    laps = view.table("laps", session_id=sid)
    assert laps["speed_trap_mps"].dropna().between(40, 100).all()               # km/h converted to m/s
    assert view.table("weather", session_id=sid)["humidity"].dropna().between(0, 1).all()


@needs_raw
@pytest.mark.integration
def test_real_backtest_view_cannot_read_the_race(real):
    snap, _ = real
    event, sid = "2026-20-interlagos", "2026-20-interlagos:R"
    view = DataView(snap, datetime(2026, 11, 8, 17, 0, tzinfo=UTC))           # the race start
    for name in ("laps", "stints", "pit_stops", "results", "lap_positions", "positions", "intervals", "overtakes"):
        with pytest.raises(LeakageError):
            view.table(name, session_id=sid)
    assert len(view.table("laps", session_id="2026-20-interlagos:Q")) > 300
    assert len(view.table("qualifying", session_id="2026-20-interlagos:Q")) == 22
    notices = view.pre_start_notices(event)["message"].tolist()
    assert "RISK OF RAIN FOR THE F1 RACE IS 80%" in notices
    assert (view.table("race_control", session_id=sid)["time"] <= view.as_of).all()
    assert pd.isna(view.table("events", event_id=event)["completed"].iloc[0])


@needs_raw
@pytest.mark.integration
def test_real_miami_start_uses_the_earlier_time(real):
    snap, _ = real
    ev = DataView(snap, datetime(2026, 11, 11, tzinfo=UTC)).table("events", event_id="2026-04-miami").iloc[0]
    assert ev["race_start"] == pd.Timestamp("2026-05-03T17:00:00Z")
    assert ev["race_start_jolpica"] == pd.Timestamp("2026-05-03T20:00:00Z")


@needs_raw
@pytest.mark.integration
def test_rebuilding_offline_gives_the_same_content(real):
    snap, out = real
    again = build_snapshot(out / "second", 2026, raw_root=RAW)
    assert again.manifest["content_hash"] == snap.manifest["content_hash"]
    assert again.manifest["raw_inputs"] == snap.manifest["raw_inputs"]
