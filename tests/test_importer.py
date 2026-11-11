"""File importer (brief 7.5; Stage 2 done-criterion: invalid files are rejected with row-level errors).

Every file here is invented test input written to a temporary folder.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

import pandas as pd
import pytest
import yaml

from f1sim.cli.main import main
from f1sim.data import importer
from f1sim.data.asof import DataView
from f1sim.data.datasets import DATASETS, TEMPLATES, render_template_csv, render_template_mapping
from f1sim.data.snapshot import build_snapshot
from f1sim.errors import ConfigError, LeakageError

UTC = timezone.utc
HEADER = "Event,Session,Driver,Lap,LapTime,Tyre,Age,Start\n"
GOOD = HEADER + ("2026-20-interlagos,R,leclerc,1,92347,S,0,2026-11-08 14:03:21\n"
                 "2026-20-interlagos,R,leclerc,2,91172,S,1,2026-11-08 14:04:53\n"
                 "2026-20-interlagos,R,hamilton,1,NA,M,3,2026-11-08 14:03:22\n")


def mapping(tmp_path, fmt="csv", **changes) -> importer.Mapping:
    raw = {
        "dataset": "laps", "file_format": fmt, "available_from": "2026-11-08T21:00:00Z", "status": "measured",
        "timezone": "America/Sao_Paulo",
        "columns": {"Event": {"field": "event_id"}, "Session": {"field": "session_code"},
                    "Driver": {"field": "driver_id"}, "Lap": {"field": "lap_number"},
                    "LapTime": {"field": "lap_time_s", "units": "ms"},
                    "Tyre": {"field": "compound_role", "values": {"S": "SOFT", "M": "MEDIUM", "H": "HARD"}},
                    "Age": {"field": "tyre_age_laps"}, "Start": {"field": "lap_start"}},
    }
    raw.update(changes)
    path = tmp_path / "laps.mapping.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    return importer.load_mapping(path)


def run(tmp_path, text, **changes):
    f = tmp_path / "laps.csv"
    f.write_text(text, encoding="utf-8")
    return importer.import_file(f, mapping(tmp_path, **changes))


def test_a_good_file_is_converted_to_si_and_utc(tmp_path):
    result = run(tmp_path, GOOD)
    assert result.accepted, result.report()
    f = result.frame
    assert f["lap_time_s"].tolist()[:2] == [92.347, 91.172]                     # ms -> s
    assert pd.isna(f["lap_time_s"].iloc[2])                                     # "NA" is missing, not 0
    assert f["compound_role"].tolist() == ["SOFT", "SOFT", "MEDIUM"]            # codes translated
    assert f["tyre_age_laps"].tolist() == [0, 1, 3]                             # 0 is a real value
    assert f["lap_start"].iloc[0] == pd.Timestamp("2026-11-08T17:03:21Z")       # local São Paulo time -> UTC


@pytest.mark.parametrize("bad_row, column, rule", [
    ("2026-20-interlagos,R,leclerc,3,abc,S,2,2026-11-08 14:06:00", "LapTime", "must be a number"),
    ("2026-20-interlagos,R,leclerc,3,5000,S,2,2026-11-08 14:06:00", "LapTime", "out of range 30 to 600 s"),
    ("2026-20-interlagos,R,leclerc,3,0,S,2,2026-11-08 14:06:00", "LapTime", "out of range"),     # 0 is checked, not missing
    ("2026-20-interlagos,R,leclerc,3,91000,X,2,2026-11-08 14:06:00", "Tyre", "must be one of SOFT"),
    ("2026-20-interlagos,R,leclerc,3.5,91000,S,2,2026-11-08 14:06:00", "Lap", "whole number"),
    ("2026-20-interlagos,R,,3,91000,S,2,2026-11-08 14:06:00", "Driver", "required value is missing"),
    ("2026-20-interlagos,FP4,leclerc,3,91000,S,2,2026-11-08 14:06:00", "Session", "must be one of FP1"),
    ("Interlagos 2026,R,leclerc,3,91000,S,2,2026-11-08 14:06:00", "Event", "valid event_id"),
    ("2026-20-interlagos,R,leclerc,3,91000,S,2,yesterday", "Start", "date and time"),
])
def test_each_defect_is_reported_with_its_row_and_column(tmp_path, bad_row, column, rule):
    result = run(tmp_path, GOOD + bad_row + "\n")
    assert not result.accepted and result.frame is None
    [problem] = result.problems
    assert problem.row == 4 and problem.column == column and rule in problem.rule


def test_duplicate_keys_name_both_rows(tmp_path):
    result = run(tmp_path, GOOD + "2026-20-interlagos,R,leclerc,2,91500,S,1,2026-11-08 14:04:55\n")
    assert not result.accepted
    assert [(p.row, "same as row 2" in p.rule) for p in result.problems] == [(4, True)]


def test_timestamps_without_a_zone_need_one(tmp_path):
    result = run(tmp_path, GOOD, timezone=None)
    assert not result.accepted
    assert {p.row for p in result.problems} == {1, 2, 3} and all("no time zone" in p.rule for p in result.problems)
    with_offset = GOOD.replace("2026-11-08 14:03:21", "2026-11-08T17:03:21Z")
    assert len(run(tmp_path, with_offset, timezone=None).problems) == 2   # only the rows still lacking a zone


def test_whole_file_problems(tmp_path):
    result = run(tmp_path, GOOD.replace("LapTime", "Time"))
    assert not result.accepted and result.problems[0].row is None and result.problems[0].column == "LapTime"
    assert "no data rows" in run(tmp_path, HEADER).problems[0].rule


@pytest.mark.parametrize("changes, message", [
    (dict(available_from="REPLACE-WITH-UTC-TIME"), "available_from must be a time with a zone"),
    (dict(available_from="2026-11-08T21:00:00"), "available_from must be a time with a zone"),
    (dict(origin="fia_document"), "origin user_supplied"),
    (dict(dataset="telemetry"), "unknown dataset"),
    (dict(timezone="Mars/Olympus"), "unknown time zone"),
    (dict(missing_values=["", "0"]), "0 cannot be a missing-value marker"),
    (dict(columns={"Event": {"field": "event_id"}}), "required field(s) not mapped"),
    (dict(columns={"LapTime": {"field": "lap_time_s", "units": "furlongs"}, "Event": {"field": "event_id"}}), "units 'furlongs'"),
])
def test_bad_mapping_files_are_refused(tmp_path, changes, message):
    with pytest.raises(ConfigError, match=message.replace("(", r"\(").replace(")", r"\)")):
        mapping(tmp_path, **changes)


def test_unknown_events_and_drivers_are_rejected_when_a_snapshot_is_known(tmp_path):
    f = tmp_path / "laps.csv"
    f.write_text(GOOD + "2026-99-nowhere,R,leclerc,1,91000,S,0,2026-11-08 14:03:21\n", encoding="utf-8")
    result = importer.import_file(f, mapping(tmp_path), known_events={"2026-20-interlagos"},
                                  known_drivers={"2026-20-interlagos": {"leclerc"}})
    rules = sorted((p.row, p.rule.split(" is ")[0]) for p in result.problems)
    assert rules == [(3, "driver_id"), (4, "event_id")]


def test_xlsx_json_and_parquet_files(tmp_path):
    rows = pd.read_csv(pd.io.common.StringIO(GOOD), dtype=str, keep_default_na=False)
    rows.to_excel(tmp_path / "laps.xlsx", index=False)
    (tmp_path / "laps.json").write_text(json.dumps({"rows": rows.to_dict("records")}), encoding="utf-8")
    typed = rows.replace({"NA": None}).astype({"Lap": int, "Age": int})
    typed["LapTime"] = pd.to_numeric(typed["LapTime"])
    typed.to_parquet(tmp_path / "laps.parquet", index=False)
    for fmt in ("xlsx", "json", "parquet"):
        result = importer.import_file(tmp_path / f"laps.{fmt}", mapping(tmp_path, fmt))
        assert result.accepted, (fmt, result.report())
        assert result.frame["lap_time_s"].tolist()[:2] == [92.347, 91.172]


def test_units_convert(tmp_path):
    m = importer.parse_mapping({
        "dataset": "weather_forecast", "file_format": "csv", "available_from": "2026-11-08T12:00:00Z",
        "columns": {"e": {"field": "event_id"}, "i": {"field": "issued_at"}, "v": {"field": "valid_from"},
                    "p": {"field": "rain_probability", "units": "%"}, "t": {"field": "air_temp_c", "units": "degF"}}})
    f = tmp_path / "wx.csv"
    f.write_text("e,i,v,p,t\n2026-20-interlagos,2026-11-08T12:00:00Z,2026-11-08T17:00:00Z,80,68\n", encoding="utf-8")
    r = importer.import_file(f, m)
    assert r.accepted and r.frame["rain_probability"].iloc[0] == pytest.approx(0.8)
    assert r.frame["air_temp_c"].iloc[0] == pytest.approx(20.0)


def test_templates_match_the_dataset_definitions():
    for ds in DATASETS.values():
        assert (TEMPLATES / f"{ds.name}.csv").read_text(encoding="utf-8").replace("\r\n", "\n") == render_template_csv(ds)
        assert (TEMPLATES / f"{ds.name}.mapping.yaml").read_text(encoding="utf-8").replace("\r\n", "\n") == render_template_mapping(ds)
        with pytest.raises(ConfigError, match="available_from"):   # an unedited template cannot be used by accident
            importer.load_mapping(TEMPLATES / f"{ds.name}.mapping.yaml")


def test_cli_rejects_with_a_report_and_stores_good_files_once(tmp_path, capsys):
    data = tmp_path / "data"
    bad = tmp_path / "bad.csv"
    bad.write_text(GOOD + "2026-20-interlagos,R,leclerc,3,abc,S,2,2026-11-08 14:06:00\n", encoding="utf-8")
    m = mapping(tmp_path).path
    assert main(["data", "import", str(bad), "--mapping", str(m), "--data-dir", str(data)]) == 3
    out = capsys.readouterr().out
    assert "REJECTED" in out and "row 4, column LapTime, value 'abc'" in out
    report = next((data / "imports" / "rejected").glob("*.errors.csv"))
    assert pd.read_csv(report)["row"].tolist() == [4]
    good = tmp_path / "good.csv"
    good.write_text(GOOD, encoding="utf-8")
    assert main(["data", "import", str(good), "--mapping", str(m), "--data-dir", str(data)]) == 0
    assert main(["data", "import", str(good), "--mapping", str(m), "--data-dir", str(data)]) == 2   # already imported
    assert "already imported" in capsys.readouterr().err
    stored = importer.list_imports(data)
    assert len(stored) == 1 and stored[0]["origin"] == "user_supplied" and stored[0]["rows"] == 3


def test_imports_reach_snapshots_and_obey_as_of(tmp_path):
    """An imported table joins the snapshot as user_laps and is invisible before its declared time."""
    raw = TEMPLATES.parent / "data" / "raw"
    if not (raw / "freeze").is_dir():
        pytest.skip("no local raw cache (run `uv run f1sim data freeze` to create it)")
    data = tmp_path / "data"
    f = tmp_path / "laps.csv"
    f.write_text(GOOD, encoding="utf-8")
    m = mapping(tmp_path)
    importer.store_import(data, f, m, importer.import_file(f, m))
    snap = build_snapshot(data, 2026, raw_root=raw)
    assert snap.manifest["tables"]["user_laps"] == 3
    after = DataView(snap, datetime(2026, 11, 8, 21, 0, tzinfo=UTC))
    rows = after.table("user_laps", session_id="2026-20-interlagos:R")
    assert len(rows) == 3 and set(rows["source"]) == {"user:laps.csv"}
    with pytest.raises(LeakageError):
        DataView(snap, datetime(2026, 11, 8, 20, 59, tzinfo=UTC)).table("user_laps", session_id="2026-20-interlagos:R")
