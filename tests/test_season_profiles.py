"""Stage 4c: driver traits and the team profile (season_profiles), on invented data with known answers.

Every number here is invented test input, except the real-data smoke test, which reads the local snapshot
and is skipped with a reason when it is absent.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from f1sim.estimation import season_profiles as sp
from f1sim.estimation.history import RaceFacts
from f1sim.estimation.laps import RepresentativeLaps
from f1sim.estimation.racepace import fit_race

ROOT = Path(__file__).resolve().parent.parent


def _race(seed, wear):
    """Representative laps where each driver's degradation is the field rate x their wear multiplier."""
    rng = np.random.default_rng(seed)
    rows = []
    team = {"a": "t1", "b": "t1", "c": "t2", "d": "t2", "e": "t3", "f": "t3"}
    for k, d in enumerate(team):
        for stint, (c, a0, a1) in enumerate((("C3", 1, 25), ("C4", 26, 50)), start=1):
            for lap in range(a0, a1 + 1):
                age = lap - a0
                rate = {"C3": 0.06, "C4": 0.09}[c] * wear.get(d, 1.0)
                rows.append({"driver_id": d, "stint_number": stint, "compound": c, "tyre_age": float(age),
                             "lap_number": lap, "lap_time_s": 90 + 0.1 * k + rate * age - 0.05 * lap + rng.normal(0, 0.05)})
    laps = pd.DataFrame(rows)
    facts = RaceFacts(f"2026-0{seed}-x", seed, datetime(2026, 7, seed, tzinfo=timezone.utc), team, {}, {},
                      RepresentativeLaps("x:R", laps, {}, len(laps)))
    facts.fits["linear"] = fit_race("x:R", laps, team)
    return facts


def test_tyre_multiplier_recovers_planted_wear():
    wear = {"a": 0.7, "b": 1.3}
    facts = {f"r{i}": _race(i + 1, wear) for i in range(4)}
    season = SimpleNamespace(facts=facts)
    m = sp.deg_multipliers(season)
    assert m.loc["a", "raw"] < 0.85 and m.loc["b", "raw"] > 1.15            # the planted direction, clearly
    assert m.loc["a", "multiplier"] < m.loc["c", "multiplier"] < m.loc["b", "multiplier"]
    assert abs(m.loc["c", "raw"] - m.loc["d", "raw"]) < 0.15                 # untouched drivers stay alike
    # shrinkage pulls toward 1, never past it
    assert m.loc["a", "raw"] < m.loc["a", "multiplier"] < 1 < m.loc["b", "multiplier"] < m.loc["b", "raw"]
    teams = sp.deg_multipliers(season, by="team_id")
    assert set(teams.index) == {"t1", "t2", "t3"}


class _View:
    def __init__(self, tables):
        self.tables = tables
        self.snapshot_id = "test"

    def table(self, name, session_id=None, event_id=None):
        df = self.tables[name]
        if session_id is not None:
            df = df[df["session_id"] == session_id]
        if event_id is not None:
            df = df[df["event_id"] == event_id]
        return df.reset_index(drop=True)


def test_start_gains_are_measured_against_the_grid_slot_average():
    grids, lp = [], []
    for e in ("e1", "e2"):
        for slot, drv, lap1 in ((1, "a", 1), (2, "b", 3), (3, "c", 2), (4, "d", 4)):
            grids.append({"event_id": e, "session_code": "R", "grid_kind": "official", "driver_id": drv, "position": slot})
            lp.append({"session_id": f"{e}:R", "driver_id": drv, "lap_number": 1, "position": lap1})
    view = _View({"grids": pd.DataFrame(grids), "lap_positions": pd.DataFrame(lp)})
    season = SimpleNamespace(view=view, events=("e1", "e2"))
    st = sp.start_gains(season)
    # every slot has one driver, so the slot average is that driver's own gain: no excess anywhere
    assert st["start_excess"].abs().max() == 0.0 and st.loc["c", "starts"] == 2
    lp2 = pd.DataFrame(lp)
    lp2.loc[(lp2["session_id"] == "e2:R") & (lp2["driver_id"] == "c"), "position"] = 1    # c gains 2 in e2 instead of 1
    lp2.loc[(lp2["session_id"] == "e2:R") & (lp2["driver_id"] == "a"), "position"] = 2
    st2 = sp.start_gains(SimpleNamespace(view=_View({"grids": pd.DataFrame(grids), "lap_positions": lp2}), events=("e1", "e2")))
    assert st2.loc["c", "start_excess"] == pytest.approx(0.0)                          # +1 and +2 against a mean of +1.5
    assert st2.loc["a", "start_excess"] == pytest.approx(0.0)


def test_qualifying_gap_uses_the_last_segment_both_reached():
    q = pd.DataFrame([
        {"session_id": "e1:Q", "driver_id": "a", "team_id": "t", "q1_s": 80.0, "q2_s": 79.5, "q3_s": 79.0},
        {"session_id": "e1:Q", "driver_id": "b", "team_id": "t", "q1_s": 80.2, "q2_s": 79.9, "q3_s": None},
        {"session_id": "e2:Q", "driver_id": "a", "team_id": "t", "q1_s": 80.0, "q2_s": None, "q3_s": None},
        {"session_id": "e2:Q", "driver_id": "b", "team_id": "t", "q1_s": 99.0, "q2_s": None, "q3_s": None},  # > 107%
    ])
    season = SimpleNamespace(view=_View({"qualifying": q}), events=("e1", "e2"))
    g = sp.quali_gap_to_teammate(season)
    assert g.loc["a", "quali_gap_frac"] == pytest.approx((79.5 - 79.9) / 79.9) and g.loc["a", "events"] == 1


@pytest.mark.skipif(not (ROOT / "data" / "processed" / "snapshots" / "2026").is_dir(), reason="no local 2026 snapshot")
@pytest.mark.integration
def test_driver_table_on_the_real_season():
    from f1sim.data.asof import DataView
    from f1sim.data.snapshot import latest_snapshot
    from f1sim.validation.backtest import holdout_event_ids

    snap = latest_snapshot(ROOT / "data", 2026)
    now = datetime.now(timezone.utc)
    hold = holdout_event_ids(snap, now)
    season = sp.load_season(DataView(snap, now, exclude_events=hold), hold)
    assert len(season.events) == 17 and not set(season.events) & hold
    df = sp.driver_table(season)
    assert {"leclerc", "hamilton"} <= set(df.index)
    assert (df.loc[["leclerc", "hamilton"], "pace_races"] >= 10).all()
    pairs = df.groupby("team_id")["within_team_frac"].sum()
    assert pairs.abs().max() < 0.005                       # within-team effects roughly cancel in each team
    text = sp.render_drivers(df, season)
    assert "| leclerc | ferrari |" in text and "Not estimated" in text
