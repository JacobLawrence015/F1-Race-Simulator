"""Generator of the synthetic demo dataset. SYNTHETIC DATA — NOT REAL F1 RESULTS.

    uv run python -m f1sim.demo.build      # rewrites f1sim/demo/synthetic_demo.yaml

The committed YAML file must equal this generator's output; a test checks it, so the file cannot be
hand-edited silently. Decision D-020 records why the demo looks the way it does.

What is real and what is not:
- Real: the 22 team and driver identifiers, copied from Jolpica's 2026 round 20 results (retrieved
  2026-11-10), so that output is readable and the default primary drivers exist. Nothing else.
- Synthetic, drawn at random from a fixed seed: each team's pace offset, degradation multiplier and
  stationary time; each driver's pace offset and lap-time noise; the grid; every strategy. The draws
  are deliberately NOT tuned to resemble any real team's form.
- Synthetic, hand-picked to make a plausible-looking demo: the circuit (5 km, 90 s reference lap),
  compound offsets and degradation rates, fuel figures, pit-lane loss and overtaking settings.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np
import yaml

from f1sim.config.regulations_loader import load_regulations, scheduled_laps
from f1sim.demo import BANNER, DEMO_PATH

GENERATOR_SEED = 20261110
DATASET_VERSION = 1
OUTPUT = DEMO_PATH

# (team_id, driver_id, driver_code): identifiers only, from Jolpica 2026/20/results.json.
ENTRIES = [
    ("alpine", "colapinto", "COL"), ("alpine", "gasly", "GAS"),
    ("aston_martin", "alonso", "ALO"), ("aston_martin", "stroll", "STR"),
    ("audi", "bortoleto", "BOR"), ("audi", "hulkenberg", "HUL"),
    ("cadillac", "bottas", "BOT"), ("cadillac", "perez", "PER"),
    ("ferrari", "hamilton", "HAM"), ("ferrari", "leclerc", "LEC"),
    ("haas", "bearman", "BEA"), ("haas", "rafael_camara", "CAM"),
    ("mclaren", "norris", "NOR"), ("mclaren", "piastri", "PIA"),
    ("mercedes", "antonelli", "ANT"), ("mercedes", "russell", "RUS"),
    ("rb", "arvid_lindblad", "LIN"), ("rb", "lawson", "LAW"),
    ("red_bull", "hadjar", "HAD"), ("red_bull", "max_verstappen", "VER"),
    ("williams", "albon", "ALB"), ("williams", "sainz", "SAI"),
]

EVENT = {
    "event_id": "2026-00-synthetic",
    "name": "Synthetic Demo Grand Prix",
    "season": 2026,
    "round": 0,
    "circuit_id": "synthetic_demo",
    "race_start": "2026-11-15T14:00:00Z",   # chosen so the regulation issues current on 2026-11-11 apply
    "compounds": ["SOFT", "MEDIUM", "HARD"],
}
LAP_LENGTH_M = 5000.0
MEDIAN_TEAM = "ferrari"   # the default primary team (config/defaults.yaml); see the median rule below

# Hand-picked synthetic values: (name, value, units, sd or None).
FIXED = [
    ("circuit.lap_length_m", LAP_LENGTH_M, "m", None),
    ("circuit.sector_fraction", [0.31, 0.37, 0.32], "fraction", None),
    ("pace.reference_lap_s", 90.0, "s", None),
    ("tyre.SOFT.offset_s", 0.0, "s", None),
    ("tyre.MEDIUM.offset_s", 0.45, "s", 0.05),
    ("tyre.HARD.offset_s", 0.85, "s", 0.08),
    ("tyre.SOFT.deg_s_per_lap", 0.085, "s/lap", 0.004),
    ("tyre.MEDIUM.deg_s_per_lap", 0.055, "s/lap", 0.003),
    ("tyre.HARD.deg_s_per_lap", 0.035, "s/lap", 0.002),
    ("fuel.start_mass_kg", 100.0, "kg", None),
    ("fuel.burn_kg_per_lap", 1.55, "kg/lap", None),
    ("fuel.time_per_kg_s", 0.03, "s/kg", 0.003),
    ("pit.lane_loss_s", 21.5, "s", 0.5),
    ("traffic.min_gap_s", 0.5, "s", None),
    ("overtake.p_max", 0.5, "probability", None),
    ("overtake.steepness_per_s", 4.0, "1/s", None),
    ("overtake.threshold_s", 0.3, "s", None),
    ("start.grid_slot_gap_s", 0.25, "s", None),
]


def _r(x: float, digits: int = 3) -> float:
    return float(round(float(x), digits))


def _strategy(rng: np.random.Generator, n_laps: int) -> tuple[str, list[dict]]:
    kind = int(rng.integers(0, 4))
    if kind == 0:
        lap = int(rng.integers(18, 29))
        return "medium-hard", [{"compound": "MEDIUM", "end_lap": lap}, {"compound": "HARD", "end_lap": None}]
    if kind == 1:
        lap = int(rng.integers(30, 41))
        return "hard-medium", [{"compound": "HARD", "end_lap": lap}, {"compound": "MEDIUM", "end_lap": None}]
    if kind == 2:
        lap = int(rng.integers(12, 21))
        return "soft-hard", [{"compound": "SOFT", "end_lap": lap}, {"compound": "HARD", "end_lap": None}]
    first, second = int(rng.integers(10, 17)), int(rng.integers(30, 39))
    return "soft-medium-hard", [{"compound": "SOFT", "end_lap": first}, {"compound": "MEDIUM", "end_lap": second},
                                {"compound": "HARD", "end_lap": None}]


def build_demo_dataset() -> dict:
    """The demo dataset as plain data (deterministic: same output every time)."""
    rng = np.random.default_rng(GENERATOR_SEED)
    regs = load_regulations(EVENT["season"], date.fromisoformat(EVENT["race_start"][:10]), EVENT["event_id"])
    n_laps = scheduled_laps(LAP_LENGTH_M, regs.params["reg.race_distance_min"].value)

    entries = sorted(ENTRIES, key=lambda e: f"{e[0]}:{e[1]}")
    teams = sorted({team for team, _, _ in entries})
    params: list[dict] = []
    for name, value, units, sd in FIXED:
        p = {"name": name, "value": value, "units": units}
        if sd is not None:
            p["sd"] = sd
        p["evidence"] = "hand-picked synthetic value"
        params.append(p)

    draws = {team: (_r(rng.uniform(0.0, 1.6)), _r(rng.uniform(0.85, 1.15)), _r(rng.uniform(2.2, 3.2), 2))
             for team in teams}
    # Median rule (D-020): the primary team's pace offset is swapped with the field-median value, so the
    # demo neither flatters nor buries it. Every other value stays exactly as drawn.
    car_offset = {team: d[0] for team, d in draws.items()}
    ranked = sorted(teams, key=lambda t: (car_offset[t], t))
    median_team = ranked[(len(ranked) - 1) // 2]
    car_offset[MEDIAN_TEAM], car_offset[median_team] = car_offset[median_team], car_offset[MEDIAN_TEAM]
    for team in teams:
        evidence = "synthetic draw: uniform(0, 1.6)"
        if MEDIAN_TEAM != median_team and team in (MEDIAN_TEAM, median_team):
            evidence += f"; swapped under the median rule ({MEDIAN_TEAM} <-> {median_team})"
        params.append({"name": f"pace.car_offset_s.{team}", "value": car_offset[team], "units": "s", "sd": 0.08,
                       "evidence": evidence})
        params.append({"name": f"tyre.deg_multiplier.{team}", "value": draws[team][1], "units": "ratio",
                       "sd": 0.03, "evidence": "synthetic draw: uniform(0.85, 1.15)"})
        params.append({"name": f"pit.stationary_s.{team}", "value": draws[team][2], "units": "s",
                       "evidence": "synthetic draw: uniform(2.2, 3.2); fixed in Stage 1"})
    driver_offset = {}
    for team, driver, _ in entries:
        driver_offset[driver] = _r(rng.normal(0.0, 0.12))
        params.append({"name": f"pace.driver_offset_s.{driver}", "value": driver_offset[driver], "units": "s",
                       "sd": 0.05, "evidence": "synthetic draw: normal(0, 0.12)"})
        params.append({"name": f"pace.lap_noise_sd_s.{driver}", "value": _r(rng.uniform(0.25, 0.45)), "units": "s",
                       "evidence": "synthetic draw: uniform(0.25, 0.45)"})

    quali = {f"{t}:{d}": car_offset[t] + driver_offset[d] + float(rng.normal(0.0, 0.15)) for t, d, _ in entries}
    grid = sorted(quali, key=lambda car: (quali[car], car))

    strategies = []
    for team, driver, _ in entries:
        strategy_id, stints = _strategy(rng, n_laps)
        strategies.append({"car_id": f"{team}:{driver}", "strategy_id": strategy_id, "start_tyre_age_laps": 0,
                           "stints": stints})

    return {
        "meta": {
            "dataset": "synthetic-demo",
            "version": DATASET_VERSION,
            "status": "synthetic",
            "banner": BANNER,
            "generator": "f1sim.demo.build",
            "generator_seed": GENERATOR_SEED,
            "real_content": "team and driver identifiers only, from Jolpica 2026/20/results.json (retrieved 2026-11-10)",
        },
        "event": {**EVENT, "scheduled_laps": n_laps,
                  "scheduled_laps_basis": "fewest complete laps exceeding reg.race_distance_min (B2.5.2)"},
        "entries": [{"team_id": t, "driver_id": d, "driver_code": c} for t, d, c in entries],
        "grid": grid,
        "strategies": strategies,
        "params": params,
    }


def render_yaml(data: dict) -> str:
    header = (
        f"# {BANNER}\n"
        "# Generated by f1sim/demo/build.py. Do not edit by hand: change the generator and rerun\n"
        "#   uv run python -m f1sim.demo.build\n"
        "# Only the team and driver identifiers are real. Every number is synthetic (DECISIONS.md D-020).\n"
    )
    return header + yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=120)


def main() -> None:
    OUTPUT.write_text(render_yaml(build_demo_dataset()), encoding="utf-8", newline="\n")
    print(f"wrote {OUTPUT}")


if __name__ == "__main__":
    main()
