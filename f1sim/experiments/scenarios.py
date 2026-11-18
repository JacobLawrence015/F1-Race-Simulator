"""Scenario profiles (brief 10.4; DECISIONS.md D-055): clean, normal, high-risk, or your own file.

A scenario is a YAML file (`config/scenarios/<name>.yaml`, or any path you give):

    name: ...
    description: ...
    evidence: ...          # what the numbers rest on
    scale:                 # multiply these values; a name ending in "." matches every parameter it starts
      incident.rate_per_race.: 2.05
    set:                   # replace these values (added if the model lacks them)
      weather.rain_prob: 0.02

Scaling applies to numbers and to lists of numbers, and to a value's uncertainty sd. A parameter in units
of probability is capped at 1. Parameters a model does not have are left alone, and the result says how many
were changed. The changed values go into the override layer, labelled with the scenario's name and the
SHA-256 of its file, so their provenance is kept. Your own `--set` overrides win over a scenario's.
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from pathlib import Path

from f1sim.config.layers import LayeredParameters, read_yaml
from f1sim.errors import ConfigError
from f1sim.models.params import Layer, Origin, Param, Status, sha256_text

SCENARIO_DIR = Path(__file__).resolve().parent.parent / "config" / "scenarios"
BUILT_IN = ("clean", "normal", "high_risk")


@dataclass(frozen=True)
class Scenario:
    name: str
    description: str
    evidence: str
    scale: dict[str, float]
    set: dict[str, object]
    path: str
    sha256: str
    built_in: bool

    @property
    def label(self) -> str:
        return f"{self.name}: {self.description} ({Path(self.path).name}, sha256 {self.sha256[:12]})"


def load_scenario(ref: str) -> Scenario:
    """A built-in name (clean, normal, high_risk; `high-risk` works too) or a path to a YAML file."""
    key = ref.replace("-", "_")
    built_in = key in BUILT_IN
    path = SCENARIO_DIR / f"{key}.yaml" if built_in else Path(ref)
    if not path.is_file():
        raise ConfigError(f"unknown scenario {ref!r}: not one of {', '.join(BUILT_IN)} and no such file")
    text = path.read_text(encoding="utf-8")
    raw = read_yaml(path)
    try:
        scale = {str(k): float(v) for k, v in (raw.get("scale") or {}).items()}
        sets = dict(raw.get("set") or {})
        sc = Scenario(str(raw["name"]), str(raw["description"]), str(raw["evidence"]), scale, sets, str(path),
                      sha256_text(text), built_in)
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise ConfigError(f"{path.name}: malformed scenario ({exc})") from None
    if any(v < 0 for v in scale.values()):
        raise ConfigError(f"{path.name}: scale factors must be at least 0")
    return sc


def _matches(name: str, key: str) -> bool:
    return name.startswith(key) if key.endswith(".") else name == key


def _scaled(value, factor: float, cap: float | None):
    def one(x):
        if isinstance(x, bool) or not isinstance(x, (int, float)):
            raise ConfigError(f"a scenario can scale only numbers, not {x!r}")
        y = float(x) * factor
        return min(cap, y) if cap is not None else y
    return tuple(one(x) for x in value) if isinstance(value, tuple) else one(value)


def apply_scenario(layers: LayeredParameters, scenario: Scenario) -> tuple[LayeredParameters, list[str]]:
    """(layers with the scenario's values in the override layer, the names changed)."""
    resolved = layers.resolve()
    taken = {p.name for p in layers.overrides}             # your own overrides win
    status = Status.ASSUMED if scenario.built_in else Status.USER_OVERRIDE
    origin = Origin.DEFAULT if scenario.built_in else Origin.USER_SUPPLIED
    source = f"scenario:{scenario.name} ({Path(scenario.path).name}, sha256 {scenario.sha256[:12]})"
    new: dict[str, Param] = {}
    for p in resolved:
        if p.name in taken or p.is_missing:
            continue
        factors = [f for k, f in scenario.scale.items() if _matches(p.name, k)]
        if not factors:
            continue
        factor = 1.0
        for f in factors:
            factor *= f
        cap = 1.0 if p.units == "probability" else None
        unc = p.uncertainty
        if unc is not None and unc.sd is not None:
            unc = dataclasses.replace(unc, sd=unc.sd * factor)
        new[p.name] = dataclasses.replace(
            p, value=_scaled(p.value, factor, cap), layer=Layer.OVERRIDE, status=status, origin=origin, source=source,
            uncertainty=unc, evidence=f"x {factor:g} ({scenario.name}): {scenario.evidence}",
            transformations=tuple(p.transformations) + (f"scenario {scenario.name}: x {factor:g}",))
    for name, value in scenario.set.items():
        if name in taken:
            continue
        units = resolved.get(name).units if name in {p.name for p in resolved} else "-"
        new[name] = Param(name, tuple(value) if isinstance(value, list) else value, units, status, origin,
                          Layer.OVERRIDE, source, evidence=f"set by scenario {scenario.name}: {scenario.evidence}")
    overrides = tuple(new.values()) + tuple(layers.overrides)
    return dataclasses.replace(layers, overrides=overrides), sorted(new)
