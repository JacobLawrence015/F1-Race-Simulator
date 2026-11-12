"""Regulations as effective-dated data (brief 5.2 and 6; TESTING.md section 5)."""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pytest
import yaml

from f1sim.config.regulations_loader import (
    REGULATIONS_DIR, load_issue_history, load_regulations, load_rules, scheduled_laps,
)
from f1sim.errors import ConfigError, RegulationLookupError
from f1sim.models.params import Origin, Status

SEASON_DAYS = [date(2026, 3, 1) + timedelta(days=d) for d in range((date(2026, 12, 31) - date(2026, 3, 1)).days + 1)]


def test_exactly_one_version_in_force_every_day_of_the_season():
    for day in SEASON_DAYS:
        load_regulations(2026, day)  # raises RegulationLookupError on none or several


def test_energy_rule_changes_at_miami():
    assert load_regulations(2026, date(2026, 3, 29)).params["reg.recharge_limit_designated"].value == 8
    assert load_regulations(2026, date(2026, 4, 27)).params["reg.recharge_limit_designated"].value == 8
    assert load_regulations(2026, date(2026, 4, 28)).params["reg.recharge_limit_designated"].value == 7
    assert load_regulations(2026, date(2026, 5, 3)).params["reg.recharge_limit_designated"].value == 7


def test_issues_in_force_match_the_digest_table():
    # REGULATIONS.md section 2: rounds 1-3 used A02 B05 C16 F06; Miami A02 B06 C17 F07; round 20 A03 B09 C21 F11.
    assert load_regulations(2026, date(2026, 3, 8)).issues_in_force == {"A": 2, "B": 5, "C": 16, "F": 6}
    assert load_regulations(2026, date(2026, 5, 3)).issues_in_force == {"A": 2, "B": 6, "C": 17, "F": 7}
    assert load_regulations(2026, date(2026, 11, 8)).issues_in_force == {"A": 3, "B": 9, "C": 21, "F": 11}


def test_units_are_converted_to_si_and_status_is_mapped():
    regs = load_regulations(2026, date(2026, 11, 8)).params
    distance = regs["reg.race_distance_min"]
    assert distance.value == 305000.0 and distance.units == "m" and distance.transformations
    assert regs["reg.race_time_limit"].value == 7200.0 and regs["reg.race_time_limit"].units == "s"
    assert regs["reg.classification_min_share"].value == pytest.approx(0.9)
    assert distance.status == Status.MEASURED and distance.origin == Origin.FIA_DOCUMENT
    assert "B2.5.2" in distance.evidence and "Issue 05" in distance.evidence   # first 2026 issue in force (D-034)


def test_points_table_sums_as_expected():
    regs = load_regulations(2026, date(2026, 11, 8)).params
    assert regs["reg.points_full_distance"].value == (25, 18, 15, 12, 10, 8, 6, 4, 2, 1)
    assert sum(regs["reg.points_full_distance"].value) == 101


def test_no_version_before_the_first_effective_date():
    with pytest.raises(RegulationLookupError, match="0 versions"):
        load_regulations(2026, date(2026, 1, 15))


def _copy_regs(tmp_path: Path) -> Path:
    target = tmp_path / "2026"
    target.mkdir()
    for f in (REGULATIONS_DIR / "2026").glob("*.yaml"):
        (target / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
    return target


def test_overlapping_versions_are_refused(tmp_path):
    target = _copy_regs(tmp_path)
    rules = yaml.safe_load((target / "energy.yaml").read_text(encoding="utf-8"))
    rules[2]["versions"][0]["effective_to"] = date(2026, 5, 1)  # runs into the version from 2026-04-28
    (target / "energy.yaml").write_text(yaml.safe_dump(rules), encoding="utf-8")
    with pytest.raises(ConfigError, match="overlap"):
        load_rules(2026, tmp_path)


def test_event_override_replaces_only_its_own_parameter(tmp_path):
    target = _copy_regs(tmp_path)
    rules = yaml.safe_load((target / "energy.yaml").read_text(encoding="utf-8"))
    rules[2]["event_overrides"] = {"2026-99-test": {"value": 6.5, "status": "unverified", "source": "test document"}}
    (target / "energy.yaml").write_text(yaml.safe_dump(rules), encoding="utf-8")
    plain = load_regulations(2026, date(2026, 11, 8), "2026-20-interlagos", directory=tmp_path).params
    over = load_regulations(2026, date(2026, 11, 8), "2026-99-test", directory=tmp_path).params
    assert plain["reg.recharge_limit_designated"].value == 7
    assert over["reg.recharge_limit_designated"].value == 6.5
    assert over["reg.recharge_limit_designated"].status == Status.ASSUMED  # unverified -> assumed (D-015)
    assert "event override" in over["reg.recharge_limit_designated"].evidence
    changed = [k for k in plain if plain[k].to_dict() != over[k].to_dict()]
    assert changed == ["reg.recharge_limit_designated"]


def test_issue_history_is_ordered_and_complete():
    history = load_issue_history(2026)
    assert set(history) == {"A", "B", "C", "F"}
    assert history["C"][-1][0] == 21 and history["B"][-1][0] == 9


def test_scheduled_laps_is_the_fewest_laps_exceeding_the_distance():
    assert scheduled_laps(5000.0, 305000.0) == 62      # 61 laps is exactly 305 km: not "exceeding"
    assert scheduled_laps(4361.0, 305000.0) == 70      # Canada (FIA circuit map length)
    assert scheduled_laps(5001.0, 305000.0) == 61
