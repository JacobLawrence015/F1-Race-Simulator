"""Stage 7b: exported files hold the stored numbers, missing stays missing, and `f1sim plot` and `f1sim export` (D-060).
The labelled synthetic demo and invented forecasts; no number here is a real result."""
from __future__ import annotations

import json

import numpy as np
import openpyxl
import pandas as pd
import pytest

from f1sim.cli.main import main
from f1sim.demo import BANNER
from f1sim.errors import ConfigError
from f1sim.experiments import storage
from f1sim.experiments.experiment import run_experiment
from f1sim.reporting import export
from f1sim.reporting.stats import driver_stats
from f1sim.strategy.environment import REFERENCE
from f1sim.strategy.report import differences_frame, objectives_frame
from tests.test_charts import _backtest
from tests.test_optimiser import env  # noqa: F401
from tests.test_records import run  # noqa: F401  (a stored optimiser run)

AWKWARD = pd.DataFrame({"sim": [0, 1, 2, 3], "position": pd.array([1, None, 3, 0], dtype="Int16"), "time_s": [0.1 + 0.2, np.nan, 1e-17, np.inf],
                        "ok": [True, False, True, True], "name": pd.array(["=1+1", None, "Pérez, \"Checo\"", ""], dtype="string")})


def package(frame=AWKWARD, synthetic=False, **kw):
    return export.Package("the-record", "A title", synthetic, ["- **Event:** Test (`x`)", "- **Seed:** 7"], {"awkward": lambda: frame.copy()}, **kw)


def cells(path, sheet):
    rows = list(openpyxl.load_workbook(path)[sheet].iter_rows(values_only=True))
    return list(rows[0]), [list(r) for r in rows[1:]]


def test_numbers_come_back_and_missing_stays_missing(tmp_path):
    files, left = export.write(package(), tmp_path / "x", ["csv", "xlsx", "json", "parquet"])
    assert not left and [f.name for f in files] == ["about.json", "awkward.csv", "tables.xlsx", "awkward.json", "awkward.parquet"]
    raw = (tmp_path / "x" / "awkward.csv").read_text(encoding="utf-8").splitlines()
    assert raw[2] == "1,,,False,"                                       # missing: empty, not 0
    c = pd.read_csv(tmp_path / "x" / "awkward.csv")
    assert c["time_s"].tolist()[0] == 0.1 + 0.2 and c["time_s"].tolist()[2:] == [1e-17, np.inf] and c["position"].isna().tolist() == [False, True, False, False]
    j = json.loads((tmp_path / "x" / "awkward.json").read_text(encoding="utf-8"))
    assert j["columns"] == list(AWKWARD.columns) and j["facts"] == ["Event: Test (x)", "Seed: 7"] and "banner" not in j
    assert j["rows"] == [[0, 1, 0.1 + 0.2, True, "=1+1"], [1, None, None, False, None], [2, 3, 1e-17, True, "Pérez, \"Checo\""], [3, 0, "inf", True, ""]]
    pd.testing.assert_frame_equal(pd.read_parquet(tmp_path / "x" / "awkward.parquet"), AWKWARD)
    head, rows = cells(tmp_path / "x" / "tables.xlsx", "awkward")
    assert head == list(AWKWARD.columns) and rows[0] == [0, 1, pytest.approx(0.3), True, "=1+1"] and rows[1] == [1, None, None, False, None]
    assert openpyxl.load_workbook(tmp_path / "x" / "tables.xlsx")["awkward"]["E2"].data_type == "s"            # text, not a formula


def test_a_synthetic_record_says_so_in_every_file(tmp_path):
    files, _ = export.write(package(synthetic=True, report=lambda: BANNER), tmp_path, ["csv", "xlsx", "json", "parquet", "md"])
    assert [f.name for f in files[1:]] == [f"SYNTHETIC-{n}" for n in ("awkward.csv", "tables.xlsx", "awkward.json", "awkward.parquet", "report.md")]
    assert json.loads(files[0].read_text(encoding="utf-8"))["banner"] == json.loads(files[3].read_text(encoding="utf-8"))["banner"] == BANNER
    assert openpyxl.load_workbook(files[2])["About"]["A1"].value == BANNER and pd.read_parquet(files[4]).attrs["banner"] == BANNER


def test_other_peoples_files_are_not_written_over(tmp_path):
    mine = tmp_path / "awkward.csv"
    mine.write_text("my own file", encoding="utf-8")
    with pytest.raises(ConfigError, match="already holds other files"):
        export.write(package(), tmp_path, ["csv"])
    with pytest.raises(ConfigError, match="is a file"):
        export.write(package(), mine, ["csv"])
    assert mine.read_text(encoding="utf-8") == "my own file" and len(list(tmp_path.iterdir())) == 1
    out = tmp_path / "new"
    export.write(package(), out, ["csv"])
    export.write(package(), out, ["json"])                              # the same record may be written again
    other = export.Package("another", "t", False, [], {})
    with pytest.raises(ConfigError, match="already holds the-record"):
        export.write(other, out, ["csv"])


def test_large_tables_and_wrong_names(tmp_path, monkeypatch):
    monkeypatch.setattr(export, "LARGE", 3)
    files, left = export.write(package(), tmp_path / "a", ["csv", "parquet"])
    assert [f.name for f in files] == ["about.json", "awkward.parquet"] and "4 rows" in left["awkward"]
    files, left = export.write(package(), tmp_path / "b", ["csv"], ["awkward"])                              # asked for by name
    assert [f.name for f in files] == ["about.json", "awkward.csv"] and not left
    monkeypatch.setattr(export, "EXCEL_ROWS", 3)
    for formats, tables, words in ((["xlsx"], ["awkward"], "Excel sheet holds"), (["pdf"], None, "formats are"), ([], None, "nothing"),
                                   (["csv"], ["laps"], "no table laps")):
        with pytest.raises(ConfigError, match=words):
            export.write(package(), tmp_path / "c", formats, tables)
    assert not (tmp_path / "c").exists()                                # nothing is left behind by a refused export


# --- stored optimiser runs --------------------------------------------------------------------------------

def test_a_stored_run_gives_the_reports_statistics(run):  # noqa: F811
    o, _, rec = run
    ev, back = o.evaluations["lap_time"], rec.evaluation("lap_time")
    k = [i for i, f in enumerate(export_features()) if f != "time_s"]
    assert np.array_equal(back.data[..., k], ev.data[..., k], equal_nan=True) and back.labels == ev.labels
    a, b = objectives_frame({"lap_time": back}), objectives_frame({"lap_time": ev})
    pd.testing.assert_frame_equal(a, b, check_exact=True)
    d = differences_frame({"lap_time": back}, REFERENCE)
    pd.testing.assert_frame_equal(d, differences_frame({"lap_time": ev}, REFERENCE), check_exact=True)
    assert REFERENCE not in set(d["strategy"]) and set(d["strategy"]) | {REFERENCE} == set(ev.names)
    with pytest.raises(ConfigError, match="not plan_choice"):
        rec.evaluation("plan_choice")


def export_features():
    from f1sim.strategy.evaluate import FEATURES

    return FEATURES


# --- the commands -------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def data(demo, run, tmp_path_factory):  # noqa: F811
    """A data folder with an experiment, an optimiser run and a backtest."""
    folder = run[1]
    exp = run_experiment(demo.template, demo.layers, n_simulations=12, master_seed=3, name="exported", store_root=storage.experiments_root(folder),
                         regulation_versions=demo.regulations.issues_in_force).path
    f, o, _ = _backtest(races=4)
    f = pd.concat([f, f.assign(predictor="grid")], ignore_index=True)
    bt = folder / "backtests" / "20260101T000000Z-backtest-00000000"
    bt.mkdir(parents=True)
    for name, frame in {"forecasts": f, "outcomes": o, "metrics": pd.DataFrame({"value": [1.0]}), "params": pd.DataFrame({"name": ["x"]})}.items():
        frame.to_parquet(bt / f"{name}.parquet", index=False)
    (bt / "manifest.json").write_text(json.dumps({
        "backtest_id": bt.name, "snapshot_id": "s", "models": ["x"], "model_version": "x", "engine_version": "e", "events": ["r0", "r1", "r2", "r3"],
        "holdout_excluded": [], "n_simulations": 200, "master_seed": 1, "predictors": ["simulator_x", "grid"], "confidence": 0.95,
        "code_version": "c", "code_dirty": False}), encoding="utf-8")
    return folder, exp.name, run[2].path.name, bt.name


def names(folder):
    return sorted(f.name for f in folder.iterdir())


def test_plot_and_export_an_experiment(data, tmp_path, capsys):
    folder, exp, *_ = data
    where = ["--data-dir", str(folder)]
    assert main(["plot", exp, *where]) == 0
    assert names(folder / "exports" / exp) == ["SYNTHETIC-finish-all.png", "SYNTHETIC-finish.png", "about.json"]          # the default folder
    out = tmp_path / "x"
    assert main(["export", exp, *where, "--format", "csv,xlsx,md", "--out", str(out)]) == 0
    path = storage.experiments_root(folder) / exp
    e, c = storage.read_table(path, "entries"), storage.read_table(path, "classification")
    got = pd.read_csv(out / "SYNTHETIC-classification.csv")
    assert got["position"].isna().tolist() == c["position"].isna().tolist() and got["total_time_s"].tolist() == pytest.approx(c["total_time_s"].tolist(), rel=0, abs=0, nan_ok=True)
    codes = dict(zip(e["car_index"], e["driver_code"]))
    assert got["driver_code"].tolist() == [codes[i] for i in got["car_index"]]
    d = pd.read_csv(out / "SYNTHETIC-drivers.csv").set_index("driver_id").loc["leclerc"]
    want = next(x for x in driver_stats(c, e, 0.95) if x.driver_id == "leclerc")
    assert (d["p_win"], d["p_win_low"], d["expected_points_high"]) == (want.p_win.value, want.p_win.low, want.expected_points.high)
    assert BANNER in (out / "SYNTHETIC-report.md").read_text(encoding="utf-8")
    assert "Finishing" not in capsys.readouterr().err


def test_plot_and_export_one_race(data, tmp_path):
    folder, exp, opt, _ = data
    where = ["--data-dir", str(folder)]
    out = tmp_path / "race"
    assert main(["export", exp, *where, "--sim", "3", "--format", "csv,md,svg", "--out", str(out)]) == 0
    assert {"SYNTHETIC-positions.svg", "SYNTHETIC-gaps.svg", "SYNTHETIC-stints.svg", "SYNTHETIC-laps.csv", "SYNTHETIC-report.md"} <= set(names(out))
    laps = storage.read_table(storage.experiments_root(folder) / exp, "laps", sim=3)
    got = pd.read_csv(out / "SYNTHETIC-laps.csv")
    assert got["lap_time_s"].tolist() == laps["lap_time_s"].tolist() and len(got) == len(laps)
    s = pd.read_csv(out / "SYNTHETIC-stints.csv")
    assert (s["last"] - s["first"] + 1).sum() == len(laps)
    assert main(["plot", exp, *where, "--pick", "best", "--chart", "gaps", "--cars", "VER", "--out", str(tmp_path / "one")]) == 0
    assert names(tmp_path / "one") == ["SYNTHETIC-gaps.png", "about.json"]


def test_plot_and_export_optimiser_runs_and_backtests(data, tmp_path):
    folder, _, opt, bt = data
    where = ["--data-dir", str(folder)]
    assert main(["export", opt, *where, "--format", "csv,png", "--out", str(tmp_path / "o")]) == 0
    assert names(tmp_path / "o") == sorted(["about.json", *(f"SYNTHETIC-{n}" for n in ("objectives.csv", "differences.csv", "screening.csv", "final.csv", "strategies.png"))])
    assert main(["plot", bt, *where, "--predictor", "x", "--out", str(tmp_path / "b")]) == 0
    assert main(["export", bt, *where, "--format", "csv", "--tables", "calibration", "--out", str(tmp_path / "c")]) == 0
    assert set(pd.read_csv(tmp_path / "c" / "calibration.csv")["predictor"]) == {"simulator_x", "grid"}


@pytest.mark.parametrize("which, extra, words", [
    (1, ["--chart", "gaps"], "need --sim or --pick"), (1, ["--cars", "LEC"], "--cars is for one race"), (1, ["--predictor", "x"], "is for a backtest"),
    (1, ["--sim", "3", "--cars", "LEC,HAM,VER"], "at most two cars"), (3, ["--sim", "3"], "not races"), (3, ["--predictor", "v9"], "it has x, grid"),
    (2, ["--strategy", "L1"], "--strategy is for one race"), (2, ["--sim", "3"], "choose a finalist"),
])
def test_plot_says_what_is_wrong(data, capsys, which, extra, words):
    assert main(["plot", data[which], "--data-dir", str(data[0]), *extra]) == 2
    assert words in capsys.readouterr().err


def test_inspect_points_backtests_to_plot(data, capsys):
    path = data[0] / "backtests" / data[3]
    assert main(["report", str(path), "--data-dir", str(data[0])]) == 2
    assert "use `f1sim plot`" in capsys.readouterr().err
