"""Manual strategies (brief 11.1; DECISIONS.md D-056): a YAML file, validated against the race.

A strategy gives some cars their own plan; every other car keeps the model's plan.

    name: one-stop-medium-hard
    description: Leclerc on a one-stop, Hamilton on the model's plan
    event: 2026-19-rodriguez          # optional; checked against the race it is run on
    cars:
      leclerc:                        # a driver id, or a car id such as ferrari:leclerc
        stints: MEDIUM@28,HARD        # or a list: [{compound: MEDIUM, laps: 28}, {compound: HARD}]
        start_tyre_age_laps: 0        # optional
        energy: [neutral, attack]     # optional, one per stint: save, neutral or attack
        contingency:                  # optional; without it the plan is followed exactly
          min_stint_laps: 8
          safety_car_min_stint_laps: 8
          vsc_window_laps: 5
          late_laps_left: 15
          late_min_age: 10
          late_compound: SOFT
          red_flag_change: true
        pace_mode: normal             # accepted, not modelled: a warning
        fuel_management: normal       # accepted, not modelled: a warning

In a list, a stint gives `laps` (its length) or `end_lap` (the lap at the end of which the car pits); the
last stint gives neither. `MEDIUM@28,HARD` means MEDIUM to the end of lap 28, then HARD.

**Validation** (`validate`), against the race's template and regulations:
- the cars and compounds exist; stops are on laps 1 to n - 1, in order; every stint has at least one lap;
- the two-dry-specification rule (TYR-05), unless a stint is on intermediates or wets (B6.3.6);
- the tyre sets you imported for the event (`user_tyre_sets`): a stint needs a set of its compound, new
  unless it is the first stint with a used start set. Without that data the sets are not checked (a warning);
- one energy mode per stint; known contingency fields; a stop the contingency rules may move is noted.

**Applying** (`apply_to`): the car's plan goes into the template; its contingency rules and energy modes go
in as override parameters (`policy.car.<car_id>.*`, `strategy.energy_modes.<car_id>`), with
`strategy.fixed.<car_id>` so that a plan menu never replaces it. Each parameter's source names the strategy
and the SHA-256 of its file.
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from pathlib import Path

from f1sim.config.layers import LayeredParameters, read_yaml
from f1sim.errors import ConfigError, LeakageError, MissingDataError
from f1sim.models.params import Layer, Origin, Param, Status, sha256_text
from f1sim.models.template import RaceTemplate, StintSpec, StrategySpec

ENERGY = {"save": -1, "neutral": 0, "attack": 1}
CONTINGENCY = {
    # file field: policy parameter field
    "min_stint_laps": "min_stint_laps",
    "safety_car_min_stint_laps": "sc_min_stint_laps",
    "vsc_window_laps": "vsc_window_laps",
    "late_laps_left": "late_laps_left",
    "late_min_age": "late_min_age",
    "late_compound": "late_compound",
    "red_flag_change": "red_flag_change",
}
NOT_MODELLED = ("pace_mode", "fuel_management")
CAR_FIELDS = {"stints", "start_tyre_age_laps", "energy", "contingency", *NOT_MODELLED}


@dataclass(frozen=True)
class CarStrategy:
    car: str                                   # as written: a driver id or a car id
    stints: tuple[tuple[str, int | None], ...]   # (compound, end lap); the last has None
    start_tyre_age_laps: int = 0
    energy: tuple[int, ...] = ()
    contingency: dict = field(default_factory=dict)
    not_modelled: dict = field(default_factory=dict)

    @property
    def text(self) -> str:
        return ",".join(c if e is None else f"{c}@{e}" for c, e in self.stints)


@dataclass(frozen=True)
class Strategy:
    name: str
    description: str
    event: str | None
    cars: tuple[CarStrategy, ...]
    path: str
    sha256: str


def parse_stints(raw, n_laps: int | None = None) -> tuple[tuple[str, int | None], ...]:
    """`MEDIUM@28,HARD`, or a list of {compound, laps | end_lap}. Lengths need `n_laps` only to check the last."""
    if isinstance(raw, str):
        out = []
        for part in raw.split(","):
            comp, _, end = part.strip().partition("@")
            out.append((comp.strip().upper(), int(end) if end else None))
    elif isinstance(raw, list):
        out, at = [], 0
        for k, item in enumerate(raw):
            if not isinstance(item, dict) or "compound" not in item:
                raise ConfigError(f"stint {k + 1}: give a compound, and laps or end_lap")
            last = k == len(raw) - 1
            if "end_lap" in item and "laps" in item:
                raise ConfigError(f"stint {k + 1}: give laps or end_lap, not both")
            if last:
                if "end_lap" in item or "laps" in item:
                    if n_laps is not None and int(item.get("end_lap", at + int(item.get("laps", 0)))) != n_laps:
                        raise ConfigError(f"the last stint must run to the flag (lap {n_laps})")
                end = None
            elif "end_lap" in item:
                end = int(item["end_lap"])
            elif "laps" in item:
                end = at + int(item["laps"])
            else:
                raise ConfigError(f"stint {k + 1}: give laps or end_lap")
            at = end if end is not None else at
            out.append((str(item["compound"]).upper(), end))
    else:
        raise ConfigError("stints must be text such as MEDIUM@28,HARD, or a list")
    if not out or out[-1][1] is not None or any(e is None for _, e in out[:-1]):
        raise ConfigError("every stint but the last needs an end lap; the last has none")
    return tuple(out)


def load_strategy(path: str | Path) -> Strategy:
    path = Path(path)
    if not path.is_file():
        raise ConfigError(f"no strategy file at {path}")
    text = path.read_text(encoding="utf-8")
    raw = read_yaml(path)
    try:
        cars_raw = raw["cars"]
        if not isinstance(cars_raw, dict) or not cars_raw:
            raise ValueError("cars must map each car to its plan")
        cars = []
        for car, spec in cars_raw.items():
            spec = dict(spec or {})
            unknown = set(spec) - CAR_FIELDS
            if unknown:
                raise ValueError(f"{car}: unknown field(s) {', '.join(sorted(unknown))}")
            energy = tuple(ENERGY[str(m).lower()] for m in spec.get("energy", ()))
            cont = dict(spec.get("contingency") or {})
            bad = set(cont) - set(CONTINGENCY)
            if bad:
                raise ValueError(f"{car}: unknown contingency field(s) {', '.join(sorted(bad))}")
            cars.append(CarStrategy(str(car), parse_stints(spec["stints"]), int(spec.get("start_tyre_age_laps", 0)),
                                    energy, cont, {k: spec[k] for k in NOT_MODELLED if k in spec}))
        return Strategy(str(raw["name"]), str(raw.get("description", "")), raw.get("event"), tuple(cars), str(path),
                        sha256_text(text))
    except (KeyError, TypeError, ValueError) as exc:
        raise ConfigError(f"{path.name}: malformed strategy ({exc})") from None


def car_id_of(template: RaceTemplate, car: str) -> str:
    ids = [e.car_id for e in template.entries]
    if car in ids:
        return car
    hits = [e.car_id for e in template.entries if e.driver_id == car]
    if len(hits) != 1:
        raise ConfigError(f"{car!r} is not a car or driver in {template.event_id}")
    return hits[0]


@dataclass(frozen=True)
class Validation:
    errors: tuple[str, ...]
    warnings: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return not self.errors


def _tyre_sets(view, event_id: str, driver_id: str):
    if view is None:
        return None
    try:
        sets = view.table("user_tyre_sets", event_id=event_id)
    except (LeakageError, MissingDataError, KeyError, ValueError):
        return None
    if not len(sets):
        return None
    return sets[sets["driver_id"] == driver_id]


def validate(strategy: Strategy, template: RaceTemplate, *, dry_specs_required: int, view=None) -> Validation:
    errors, warnings = [], []
    if strategy.event and strategy.event != template.event_id:
        errors.append(f"the strategy is for {strategy.event}, not {template.event_id}")
    comps = set(template.compounds)
    dry = {c for c, d in zip(template.compounds, template.compound_is_dry) if d}
    n = template.n_laps
    seen = set()
    for cs in strategy.cars:
        try:
            car = car_id_of(template, cs.car)
        except ConfigError as exc:
            errors.append(str(exc))
            continue
        if car in seen:
            errors.append(f"{car} is given two plans")
        seen.add(car)
        ends = [e for _, e in cs.stints[:-1]]
        for c, _ in cs.stints:
            if c not in comps:
                errors.append(f"{car}: compound {c} is not available at {template.event_id} ({', '.join(template.compounds)})")
        if ends != sorted(set(ends)) or any(e < 1 or e > n - 1 for e in ends):
            errors.append(f"{car}: stops must be on laps 1 to {n - 1}, in order, at most one per lap")
        used_dry = {c for c, _ in cs.stints if c in dry}
        wet = any(c in comps and c not in dry for c, _ in cs.stints)
        if not wet and len(used_dry) < dry_specs_required:
            errors.append(f"{car}: uses {len(used_dry)} dry specification(s); TYR-05 requires {dry_specs_required}")
        if cs.energy and len(cs.energy) != len(cs.stints):
            errors.append(f"{car}: {len(cs.energy)} energy mode(s) for {len(cs.stints)} stint(s)")
        if cs.contingency:
            if "min_stint_laps" not in cs.contingency:
                errors.append(f"{car}: contingency rules need min_stint_laps")
            late = cs.contingency.get("late_compound")
            if late is not None and str(late).upper() not in comps:
                errors.append(f"{car}: late_compound {late} is not available")
            warnings.append(f"{car}: with contingency rules, stops may move from the laps planned")
        for k, v in cs.not_modelled.items():
            warnings.append(f"{car}: {k} = {v} is not modelled by the engine and is ignored")
        driver = car.split(":", 1)[1]
        sets = _tyre_sets(view, template.event_id, driver)
        if sets is None:
            warnings.append(f"{car}: tyre sets not checked (no tyre-sets data imported for {template.event_id})")
        else:
            for c in {c for c, _ in cs.stints}:
                need = sum(1 for k, (cc, _) in enumerate(cs.stints) if cc == c and not (k == 0 and cs.start_tyre_age_laps > 0))
                have = int(((sets["compound_role"] == c) & sets["new"].astype(bool)).sum())
                if need > have:
                    errors.append(f"{car}: needs {need} new {c} set(s), {have} available")
    return Validation(tuple(errors), tuple(warnings))


def apply_to(strategy: Strategy, template: RaceTemplate, layers: LayeredParameters
             ) -> tuple[RaceTemplate, LayeredParameters]:
    """The template and layers with the strategy's cars on their plans (module docstring). Validate first."""
    source = f"strategy:{strategy.name} ({Path(strategy.path).name}, sha256 {strategy.sha256[:12]})"
    specs = {s.car_id: s for s in template.strategies}
    new_params: list[Param] = []

    def param(name, value, units):
        new_params.append(Param(name, value, units, Status.USER_OVERRIDE, Origin.USER_SUPPLIED, Layer.OVERRIDE, source,
                                evidence=f"manual strategy {strategy.name}"))

    for cs in strategy.cars:
        car = car_id_of(template, cs.car)
        specs[car] = StrategySpec(car, f"strategy:{strategy.name}", cs.start_tyre_age_laps,
                                  tuple(StintSpec(c, e) for c, e in cs.stints))
        param(f"strategy.fixed.{car}", True, "flag")
        if cs.energy:
            param(f"strategy.energy_modes.{car}", tuple(cs.energy), "mode")
        if not cs.contingency:                 # followed exactly, even where the race's own rules apply to the others
            param(f"policy.car.{car}.min_stint_laps", 1, "laps")
        for k, v in cs.contingency.items():
            field_ = CONTINGENCY[k]
            if field_ == "late_compound":
                v = str(v).upper()
            elif field_ == "red_flag_change":
                v = bool(v)
            else:
                v = int(v)
            param(f"policy.car.{car}.{field_}", v, "laps" if field_.endswith("laps") or field_.endswith("age") else "-")
    template = dataclasses.replace(template, strategies=tuple(specs[e.car_id] for e in template.entries))
    names = {p.name for p in new_params}
    overrides = tuple(p for p in layers.overrides if p.name not in names) + tuple(new_params)
    return template, dataclasses.replace(layers, overrides=overrides)


def strategy_yaml(name: str, cars: dict[str, str], *, event: str | None = None, description: str = "") -> str:
    """A strategy file's text, for `f1sim strategy create`."""
    lines = [f"name: {name}"]
    if description:
        lines.append(f"description: {description}")
    if event:
        lines.append(f"event: {event}")
    lines.append("cars:")
    for car, stints in cars.items():
        lines += [f"  {car}:", f"    stints: {stints}"]
    return "\n".join(lines) + "\n"


def to_yaml(strategy: Strategy) -> str:
    """The file text of a strategy built in code (the optimiser's), readable by `load_strategy`."""
    names = {v: k for k, v in ENERGY.items()}
    lines = [f"name: {strategy.name}", f"description: {strategy.description}"]
    if strategy.event:
        lines.append(f"event: {strategy.event}")
    lines.append("cars:")
    for cs in strategy.cars:
        lines += [f"  {cs.car}:", f"    stints: {cs.text}"]
        if cs.start_tyre_age_laps:
            lines.append(f"    start_tyre_age_laps: {cs.start_tyre_age_laps}")
        if cs.energy:
            lines.append(f"    energy: [{', '.join(names[m] for m in cs.energy)}]")
        if cs.contingency:
            lines.append("    contingency:")
            lines += [f"      {k}: {str(v).lower() if isinstance(v, bool) else v}" for k, v in cs.contingency.items()]
    return "\n".join(lines) + "\n"
