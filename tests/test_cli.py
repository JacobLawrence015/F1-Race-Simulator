"""Command line (brief Stage 1 done-criterion: `f1sim simulate --demo -n 1000` runs end to end)."""
from __future__ import annotations

import pytest

from f1sim.cli.main import auto_workers, main
from f1sim.demo import BANNER

pytestmark = pytest.mark.integration


def test_simulate_demo_end_to_end(tmp_path, capsys):
    code = main(["simulate", "--demo", "-n", "6", "--seed", "11", "--data-dir", str(tmp_path)])
    out = capsys.readouterr().out
    assert code == 0
    assert out.startswith("=" * 100 + f"\n  {BANNER}")
    assert "Seed         11" in out and "6/6 races passed every check" in out
    assert "LEC leclerc" in out and "HAM hamilton" in out and "ferrari combined" in out
    assert "not modelled here" in out and "Next: f1sim report" in out
    assert len(list((tmp_path / "experiments").iterdir())) == 1


def test_list_and_reproduce_from_the_cli(tmp_path, capsys):
    assert main(["simulate", "--demo", "-n", "3", "--seed", "5", "--data-dir", str(tmp_path)]) == 0
    capsys.readouterr()
    assert main(["experiments", "list", "--data-dir", str(tmp_path)]) == 0
    listing = capsys.readouterr().out
    exp_id = listing.splitlines()[1].split()[0]
    assert main(["experiments", "reproduce", exp_id[:20], "--sim", "2", "--data-dir", str(tmp_path)]) == 0
    assert "match: the race was reproduced exactly" in capsys.readouterr().out


def test_overrides_show_in_params_diff(capsys):
    assert main(["params", "diff", "--demo", "--set", "pit.lane_loss_s=25"]) == 0
    out = capsys.readouterr().out
    assert "changed  pit.lane_loss_s: 21.5 (synthetic, estimated) -> 25 (user_override, override)" in out


def test_params_show_lists_provenance(capsys):
    assert main(["params", "show", "--demo", "--filter", "reg.points"]) == 0
    out = capsys.readouterr().out
    assert "reg.points_full_distance" in out and "measured" in out and "regulations/2026/points.yaml#PTS-01" in out


@pytest.mark.parametrize("argv, code, text", [
    (["simulate", "-n", "2"], 2, "--demo"),
    (["simulate", "--demo", "-n", "2", "--set", "pit.lane_loss=3", "--no-store"], 2, "Did you mean: pit.lane_loss_s"),
    (["simulate", "--demo", "-n", "2", "--workers", "0", "--no-store"], 2, "at least 1"),
    (["simulate", "--demo", "--grid", "user", "--no-store"], 2, "--grid user needs --event"),
    (["simulate", "--event", "2026-19-rodriguez", "--model", "v5b", "--tyres", "lap-time", "--no-store"], 2, "give one of them"),
    (["simulate", "--demo", "--model", "v5b", "--no-store"], 2, "need --event"),
    (["inspect", "nothing-like-this"], 2, "--sim N, or with --pick"),
])
def test_errors(argv, code, text, capsys):
    assert main(argv) == code
    assert text in capsys.readouterr().err


def test_auto_workers():
    assert auto_workers(10) == 1
    assert 1 <= auto_workers(1000) <= 4


def test_scenario_option(tmp_path, capsys):
    import json

    assert main(["simulate", "--demo", "-n", "2", "--seed", "3", "--scenario", "high-risk", "--data-dir", str(tmp_path)]) == 0
    out = capsys.readouterr()
    assert "Scenario     high_risk:" in out.out and "changes nothing here" in out.err     # the demo has no incidents
    manifest = next(tmp_path.glob("experiments/*/manifest.json"))
    assert json.loads(manifest.read_text(encoding="utf-8"))["scenario"].startswith("high_risk:")
    assert main(["simulate", "--demo", "-n", "1", "--scenario", "nonsense", "--no-store"]) != 0
