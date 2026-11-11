"""Race template: what an experiment simulates, apart from the parameter values (CONTRACTS.md 6.4).

The template names the event, the entry list, the grid and each car's strategy. Together with a
`ResolvedParameterSet`, a master seed and a simulation index it fully determines one `RaceConfig`.
It is plain data and round-trips through JSON, which is how a stored experiment can rebuild any race.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Mapping

from f1sim.errors import ConfigError
from f1sim.models.params import canonical_json, format_utc, parse_utc, sha256_text


@dataclass(frozen=True)
class Entry:
    car_id: str        # "<team_id>:<driver_id>"
    team_id: str
    driver_id: str
    driver_code: str

    def __post_init__(self) -> None:
        if self.car_id != f"{self.team_id}:{self.driver_id}":
            raise ConfigError(f"car_id {self.car_id!r} must be '<team_id>:<driver_id>'")


@dataclass(frozen=True)
class StintSpec:
    compound: str              # compound role in Stage 1: SOFT, MEDIUM or HARD
    end_lap: int | None        # lap at the end of which the car pits; None for the final stint


@dataclass(frozen=True)
class StrategySpec:
    car_id: str
    strategy_id: str
    start_tyre_age_laps: int
    stints: tuple[StintSpec, ...]

    def __post_init__(self) -> None:
        stints = tuple(self.stints)
        if not stints:
            raise ConfigError(f"{self.car_id}: a strategy needs at least one stint")
        if stints[-1].end_lap is not None or any(s.end_lap is None for s in stints[:-1]):
            raise ConfigError(f"{self.car_id}: every stint but the last needs an end lap; the last has none")
        object.__setattr__(self, "stints", stints)


@dataclass(frozen=True)
class RaceTemplate:
    event_id: str
    event_name: str
    season: int
    round: int
    circuit_id: str
    race_start: datetime        # UTC; selects the regulations in force
    n_laps: int
    entries: tuple[Entry, ...]  # sorted by car_id: position = car_index
    grid: tuple[str, ...]       # car_ids, pole first
    grid_kind: str              # official, computed, user or synthetic
    compounds: tuple[str, ...]  # compound roles available, index = compound index in the engine
    compound_is_dry: tuple[bool, ...]
    strategies: tuple[StrategySpec, ...]   # one per entry, same order
    primary_team_id: str
    primary_driver_ids: tuple[str, ...]
    synthetic: bool
    dataset_id: str             # what the inputs came from, e.g. "synthetic-demo-v1@1a2b3c4d"

    def __post_init__(self) -> None:
        entries = tuple(self.entries)
        ids = [e.car_id for e in entries]
        if not entries:
            raise ConfigError("a race template needs at least one entry")
        if ids != sorted(set(ids)):
            raise ConfigError("entries must be unique and sorted by car_id")
        if sorted(self.grid) != sorted(ids):
            raise ConfigError("the grid must place every entry exactly once")
        strategies = tuple(self.strategies)
        if [s.car_id for s in strategies] != ids:
            raise ConfigError("there must be one strategy per entry, in entry order")
        if len(self.compounds) != len(self.compound_is_dry):
            raise ConfigError("compounds and compound_is_dry differ in length")
        for s in strategies:
            for stint in s.stints:
                if stint.compound not in self.compounds:
                    raise ConfigError(f"{s.car_id}: compound {stint.compound!r} is not available ({', '.join(self.compounds)})")
        if self.race_start.tzinfo is None:
            raise ConfigError("race_start must be time-zone aware (UTC)")
        drivers = {e.driver_id for e in entries}
        missing = [d for d in self.primary_driver_ids if d not in drivers]
        if missing:
            raise ConfigError(f"primary driver(s) not in the entry list: {', '.join(missing)}")
        for name in ("entries", "grid", "compounds", "compound_is_dry", "strategies", "primary_driver_ids"):
            object.__setattr__(self, name, tuple(getattr(self, name)))

    @property
    def car_ids(self) -> tuple[str, ...]:
        return tuple(e.car_id for e in self.entries)

    def primary_car_indices(self) -> tuple[int, ...]:
        """Car indices of the primary drivers, in the order the drivers are listed."""
        index = {e.driver_id: i for i, e in enumerate(self.entries)}
        return tuple(index[d] for d in self.primary_driver_ids)

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id, "event_name": self.event_name, "season": self.season, "round": self.round,
            "circuit_id": self.circuit_id, "race_start": format_utc(self.race_start), "n_laps": self.n_laps,
            "entries": [vars(e) for e in self.entries], "grid": list(self.grid), "grid_kind": self.grid_kind,
            "compounds": list(self.compounds), "compound_is_dry": list(self.compound_is_dry),
            "strategies": [
                {"car_id": s.car_id, "strategy_id": s.strategy_id, "start_tyre_age_laps": s.start_tyre_age_laps,
                 "stints": [{"compound": t.compound, "end_lap": t.end_lap} for t in s.stints]}
                for s in self.strategies
            ],
            "primary_team_id": self.primary_team_id, "primary_driver_ids": list(self.primary_driver_ids),
            "synthetic": self.synthetic, "dataset_id": self.dataset_id,
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> RaceTemplate:
        return cls(
            event_id=d["event_id"], event_name=d["event_name"], season=d["season"], round=d["round"],
            circuit_id=d["circuit_id"], race_start=parse_utc(d["race_start"]), n_laps=d["n_laps"],
            entries=tuple(Entry(**e) for e in d["entries"]), grid=tuple(d["grid"]), grid_kind=d["grid_kind"],
            compounds=tuple(d["compounds"]), compound_is_dry=tuple(d["compound_is_dry"]),
            strategies=tuple(
                StrategySpec(s["car_id"], s["strategy_id"], s["start_tyre_age_laps"],
                             tuple(StintSpec(t["compound"], t["end_lap"]) for t in s["stints"]))
                for s in d["strategies"]
            ),
            primary_team_id=d["primary_team_id"], primary_driver_ids=tuple(d["primary_driver_ids"]),
            synthetic=d["synthetic"], dataset_id=d["dataset_id"],
        )

    def content_hash(self) -> str:
        return sha256_text(canonical_json(self.to_dict()))
