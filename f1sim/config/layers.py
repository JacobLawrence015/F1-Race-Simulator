"""Layered configuration (brief 5.2): defaults, then imported or estimated values, then user overrides.

Every layer is kept, so an experiment can store all three and `params diff` can show what an override
changed. The resolved set takes, for each parameter name, the value from the highest layer present.
"""
from __future__ import annotations

import difflib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping

import yaml

from f1sim.errors import ConfigError
from f1sim.models.params import (
    LAYER_RANK, Layer, Missing, Origin, Param, ResolvedParameterSet, Status, Uncertainty,
)

DEFAULTS_PATH = Path(__file__).resolve().parent / "defaults.yaml"


@dataclass(frozen=True)
class Settings:
    primary_team_id: str
    primary_driver_ids: tuple[str, ...]
    n_simulations: int
    confidence_level: float


def read_yaml(path: Path) -> Any:
    try:
        with Path(path).open(encoding="utf-8") as fh:
            return yaml.safe_load(fh)
    except FileNotFoundError:
        raise ConfigError(f"file not found: {path}") from None
    except yaml.YAMLError as exc:
        raise ConfigError(f"{Path(path).name}: not valid YAML: {exc}") from None


def param_from_entry(entry: Mapping[str, Any], *, layer: Layer, source: str,
                     default_status: Status | None = None, default_origin: Origin | None = None) -> Param:
    """Build a Param from a YAML mapping: name, value, units, and optionally status, origin, sd, evidence."""
    if not isinstance(entry, Mapping):
        raise ConfigError(f"{source}: each parameter must be a mapping")
    for key in ("name", "value", "units"):
        if key not in entry:
            raise ConfigError(f"{source}: parameter {entry.get('name', '?')} lacks {key!r}")
    value = entry["value"]
    if isinstance(value, Mapping):
        if set(value) != {"missing"}:
            raise ConfigError(f"{source}: {entry['name']}: a mapping value must be {{missing: <reason>}}")
        value = Missing(str(value["missing"]))
    uncertainty = None
    if entry.get("sd") is not None:
        uncertainty = Uncertainty("normal", sd=entry["sd"])
    elif entry.get("uncertainty") is not None:
        uncertainty = Uncertainty.from_dict(entry["uncertainty"])
    status = entry.get("status", default_status)
    origin = entry.get("origin", default_origin)
    if status is None or origin is None:
        raise ConfigError(f"{source}: {entry['name']} needs a status and an origin")
    return Param(
        name=str(entry["name"]), value=value, units=str(entry["units"]), status=status, origin=origin,
        layer=layer, source=source, uncertainty=uncertainty, sample_size=entry.get("sample_size"),
        evidence=entry.get("evidence"),
    )


def load_defaults(path: Path | None = None) -> tuple[Settings, list[Param]]:
    path = path or DEFAULTS_PATH
    raw = read_yaml(path) or {}
    s = raw.get("settings") or {}
    try:
        settings = Settings(
            primary_team_id=str(s["primary_team_id"]),
            primary_driver_ids=tuple(str(d) for d in s["primary_driver_ids"]),
            n_simulations=int(s["n_simulations"]),
            confidence_level=float(s["confidence_level"]),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ConfigError(f"{path.name}: settings incomplete or malformed ({exc})") from None
    if settings.n_simulations < 1 or not 0 < settings.confidence_level < 1:
        raise ConfigError(f"{path.name}: n_simulations must be >= 1 and confidence_level between 0 and 1")
    params = [
        param_from_entry(e, layer=Layer.DEFAULT, source=f"config:{path.name}", default_origin=Origin.DEFAULT)
        for e in (raw.get("params") or [])
    ]
    return settings, params


@dataclass(frozen=True)
class LayeredParameters:
    """The three configuration layers of one experiment."""

    defaults: tuple[Param, ...]
    estimated: tuple[Param, ...]
    overrides: tuple[Param, ...] = ()

    def __post_init__(self) -> None:
        for expected, params in ((Layer.DEFAULT, self.defaults), (Layer.ESTIMATED, self.estimated),
                                 (Layer.OVERRIDE, self.overrides)):
            names = [p.name for p in params]
            if len(names) != len(set(names)):
                raise ConfigError(f"a parameter appears twice in the {expected.value} layer")
            for p in params:
                if p.layer != expected:
                    raise ConfigError(f"{p.name} is labelled layer {p.layer.value} but sits in the {expected.value} layer")
            object.__setattr__(self, {Layer.DEFAULT: "defaults", Layer.ESTIMATED: "estimated",
                                      Layer.OVERRIDE: "overrides"}[expected], tuple(params))

    def resolve(self, *, include_overrides: bool = True) -> ResolvedParameterSet:
        chosen: dict[str, Param] = {}
        layers = [self.defaults, self.estimated] + ([self.overrides] if include_overrides else [])
        for params in layers:
            for p in params:
                if p.name not in chosen or LAYER_RANK[p.layer] >= LAYER_RANK[chosen[p.name].layer]:
                    chosen[p.name] = p
        return ResolvedParameterSet.from_params(chosen.values())

    def baseline(self) -> ResolvedParameterSet:
        """The resolved set without user overrides: what `params diff` compares against."""
        return self.resolve(include_overrides=False)

    def with_overrides(self, overrides: Iterable[Param]) -> LayeredParameters:
        return LayeredParameters(self.defaults, self.estimated, tuple(overrides))

    def to_dict(self) -> dict[str, Any]:
        return {name: [p.to_dict() for p in getattr(self, name)] for name in ("defaults", "estimated", "overrides")}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> LayeredParameters:
        return cls(*(tuple(Param.from_dict(d) for d in data[name]) for name in ("defaults", "estimated", "overrides")))


def _is_number(x: object) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def parse_override(text: str, baseline: ResolvedParameterSet) -> Param:
    """`NAME=VALUE` from the command line -> a user_override Param. Unknown names are refused."""
    if "=" not in text:
        raise ConfigError(f"--set expects NAME=VALUE, got {text!r}")
    name, raw = (part.strip() for part in text.split("=", 1))
    if name not in baseline:
        close = difflib.get_close_matches(name, list(baseline.params), n=3)
        hint = f" Did you mean: {', '.join(close)}?" if close else ""
        raise ConfigError(f"--set {name}: no such parameter.{hint} (`f1sim params show` lists them)")
    base = baseline.get(name)
    try:
        value = yaml.safe_load(raw)
    except yaml.YAMLError:
        raise ConfigError(f"--set {name}: cannot read value {raw!r}") from None
    if isinstance(value, list):
        value = tuple(value)
    old = base.value
    if not isinstance(old, Missing):
        if _is_number(old) and not _is_number(value):
            raise ConfigError(f"--set {name}: expected a number, got {raw!r}")
        if isinstance(old, tuple) and not isinstance(value, tuple):
            raise ConfigError(f"--set {name}: expected a list like [1, 2, 3], got {raw!r}")
        if isinstance(old, (bool, str)) and type(value) is not type(old):
            raise ConfigError(f"--set {name}: expected {type(old).__name__}, got {raw!r}")
        if isinstance(old, float) and isinstance(value, int):
            value = float(value)
    return Param(
        name=name, value=value, units=base.units, status=Status.USER_OVERRIDE, origin=Origin.USER_SUPPLIED,
        layer=Layer.OVERRIDE, source=f"cli:--set {name}", evidence=f"set on the command line as {raw!r}",
    )
