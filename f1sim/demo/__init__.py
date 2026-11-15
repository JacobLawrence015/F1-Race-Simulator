"""The labelled synthetic demo dataset (brief rule 2). SYNTHETIC DATA — NOT REAL F1 RESULTS.

`load_demo` turns `synthetic_demo.yaml` into a race template and the three parameter layers. Every
demo parameter has status and origin `synthetic`; every report built from it carries the banner.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from f1sim.config.layers import LayeredParameters, Settings, param_from_entry, read_yaml
from f1sim.config.regulations_loader import RegulationSet, load_regulations, scheduled_laps
from f1sim.errors import ConfigError
from f1sim.models.params import Layer, Origin, Param, Status, canonical_json, parse_utc, sha256_text
from f1sim.models.template import Entry, RaceTemplate, StintSpec, StrategySpec

DEMO_PATH = Path(__file__).resolve().with_name("synthetic_demo.yaml")
BANNER = "SYNTHETIC DATA — NOT REAL F1 RESULTS"


@dataclass(frozen=True)
class DemoInputs:
    template: RaceTemplate
    layers: LayeredParameters
    regulations: RegulationSet
    content_hash: str


def load_demo(settings: Settings, default_params: Iterable[Param] = (), *,
              primary_driver_ids: tuple[str, ...] | None = None, path: Path | None = None) -> DemoInputs:
    path = path or DEMO_PATH
    raw = read_yaml(path)
    meta = raw.get("meta") or {}
    if meta.get("status") != "synthetic":
        raise ConfigError(f"{path.name}: the demo dataset must be labelled status: synthetic")
    content_hash = sha256_text(canonical_json(raw))
    ev = raw["event"]
    race_start = parse_utc(ev["race_start"])
    regs = load_regulations(int(ev["season"]), race_start.date(), ev["event_id"])

    source = f"synthetic:demo v{meta['version']} ({path.name})"
    demo_params = [
        param_from_entry(e, layer=Layer.ESTIMATED, source=source,
                         default_status=Status.SYNTHETIC, default_origin=Origin.SYNTHETIC)
        for e in raw["params"]
    ]
    for p in demo_params:
        if p.status != Status.SYNTHETIC or p.origin != Origin.SYNTHETIC:
            raise ConfigError(f"{path.name}: demo parameter {p.name} is not labelled synthetic")

    by_name = {p.name: p for p in demo_params}
    lap_length = by_name["circuit.lap_length_m"].value
    n_laps = scheduled_laps(lap_length, regs.params["reg.race_distance_min"].value)
    if n_laps != ev["scheduled_laps"]:
        raise ConfigError(f"{path.name}: scheduled_laps {ev['scheduled_laps']} disagrees with the regulations ({n_laps})")

    entries = tuple(sorted(
        (Entry(f"{e['team_id']}:{e['driver_id']}", e["team_id"], e["driver_id"], e["driver_code"]) for e in raw["entries"]),
        key=lambda e: e.car_id,
    ))
    teams = {e.team_id for e in entries}
    if settings.primary_team_id not in teams:
        raise ConfigError(f"primary team {settings.primary_team_id!r} is not in the demo entry list")
    strategies = {
        s["car_id"]: StrategySpec(s["car_id"], s["strategy_id"], int(s["start_tyre_age_laps"]),
                                  tuple(StintSpec(t["compound"], t["end_lap"]) for t in s["stints"]))
        for s in raw["strategies"]
    }
    missing = [e.car_id for e in entries if e.car_id not in strategies]
    if missing:
        raise ConfigError(f"{path.name}: no strategy for {', '.join(missing)}")

    template = RaceTemplate(
        event_id=ev["event_id"], event_name=ev["name"], season=int(ev["season"]), round=int(ev["round"]),
        circuit_id=ev["circuit_id"], race_start=race_start, n_laps=n_laps, entries=entries,
        grid=tuple(raw["grid"]), grid_kind="synthetic", compounds=tuple(ev["compounds"]),
        compound_is_dry=tuple(True for _ in ev["compounds"]),
        strategies=tuple(strategies[e.car_id] for e in entries),
        primary_team_id=settings.primary_team_id,
        primary_driver_ids=tuple(primary_driver_ids or settings.primary_driver_ids),
        synthetic=True, dataset_id=f"synthetic-demo-v{meta['version']}@{content_hash[:8]}",
    )
    from f1sim.config.energy import energy_params

    layers = LayeredParameters(
        defaults=tuple(default_params) + tuple(regs.params.values()) + tuple(energy_params()),
        estimated=tuple(demo_params),
    )
    return DemoInputs(template=template, layers=layers, regulations=regs, content_hash=content_hash)
