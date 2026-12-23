"""Parameters with provenance (CONTRACTS.md section 2).

Every number that reaches the engine starts life as a `Param`: its value plus where it came from, its
status, its uncertainty and its evidence. `ResolvedParameterSet` is the frozen collection used for one
experiment; `to_engine_values` is the only route by which its numbers reach a `RaceConfig`.
"""
from __future__ import annotations

import hashlib
import json
import math
import numbers
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any, Iterable, Iterator, Mapping

from f1sim.errors import ConfigError, MissingDataError


class Status(StrEnum):
    """How much a value can be trusted (brief rule 3, section 7.6)."""

    MEASURED = "measured"
    ESTIMATED = "estimated"
    ASSUMED = "assumed"
    USER_OVERRIDE = "user_override"
    SYNTHETIC = "synthetic"


class Origin(StrEnum):
    """Where a value came from."""

    PUBLIC_API = "public_api"
    FIA_DOCUMENT = "fia_document"
    SECONDARY_SOURCE = "secondary_source"  # e.g. formula1.com, press releases: below FIA documents in priority
    USER_SUPPLIED = "user_supplied"  # files the user supplies; never called Ferrari data (brief rule 4)
    DERIVED = "derived"
    DEFAULT = "default"
    SYNTHETIC = "synthetic"


class Layer(StrEnum):
    """Configuration layer, lowest first: defaults, then imported or estimated values, then user overrides."""

    DEFAULT = "default"
    ESTIMATED = "estimated"
    OVERRIDE = "override"


LAYER_RANK = {Layer.DEFAULT: 0, Layer.ESTIMATED: 1, Layer.OVERRIDE: 2}

# Uncertainty kinds supported so far. The others named in CONTRACTS.md (lognormal, beta, interval,
# empirical) are added with the estimators that need them.
UNCERTAINTY_KINDS = ("normal", "t4")


def t4_deviate(z: float) -> float:
    """The Student-t deviate, 4 degrees of freedom, at the same probability as the standard normal deviate `z`."""
    u = 0.5 * math.erfc(abs(z) / math.sqrt(2.0))
    if u == 0.0:
        raise ConfigError(f"normal deviate {z!r} is out of range")
    a = math.sqrt(4.0 * u * (1.0 - u))
    return math.copysign(2.0 * math.sqrt(max(0.0, math.cos(math.acos(min(1.0, a)) / 3.0) / a - 1.0)), z)


@dataclass(frozen=True)
class Missing:
    """An explicitly missing value. Never replaced by zero (brief rule 5)."""

    reason: str

    def __post_init__(self) -> None:
        if not isinstance(self.reason, str) or not self.reason.strip():
            raise ConfigError("Missing(reason) needs a non-empty reason")


@dataclass(frozen=True)
class Uncertainty:
    """Uncertainty of a numeric parameter. `normal`: value + sd * standard normal deviate.
    `t4`: value + sd * Student-t deviate with 4 degrees of freedom; `sd` is then its scale (D-062)."""

    kind: str
    sd: float | None = None
    low: float | None = None
    high: float | None = None

    def __post_init__(self) -> None:
        if self.kind not in UNCERTAINTY_KINDS:
            raise ConfigError(
                f"uncertainty kind {self.kind!r} is not supported yet (supported: {', '.join(UNCERTAINTY_KINDS)})"
            )
        if self.kind in ("normal", "t4"):
            if not _is_real(self.sd) or not math.isfinite(self.sd) or self.sd < 0:
                raise ConfigError(f"{self.kind} uncertainty needs a finite sd >= 0, got {self.sd!r}")
            if self.low is not None or self.high is not None:
                raise ConfigError(f"{self.kind} uncertainty takes sd only, not low/high")
            object.__setattr__(self, "sd", float(self.sd))

    def to_dict(self) -> dict[str, Any]:
        return {"kind": self.kind, "sd": self.sd, "low": self.low, "high": self.high}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Uncertainty:
        return cls(kind=data["kind"], sd=data.get("sd"), low=data.get("low"), high=data.get("high"))


def _is_real(x: object) -> bool:
    return isinstance(x, numbers.Real) and not isinstance(x, bool)


def _clean_value(name: str, value: object, *, nested: bool = False) -> object:
    """Validate a parameter value and convert it to a plain Python type."""
    if isinstance(value, Missing):
        if nested:
            raise ConfigError(f"{name}: Missing is not allowed inside a tuple value")
        return value
    if isinstance(value, (bool, str)):
        return value
    if isinstance(value, numbers.Integral):
        return int(value)
    if isinstance(value, numbers.Real):
        value = float(value)
        if not math.isfinite(value):
            raise ConfigError(f"{name}: value {value!r} is not finite; use Missing(reason) for a missing value")
        return value
    if isinstance(value, (list, tuple)):
        return tuple(_clean_value(name, item, nested=True) for item in value)
    if value is None:
        raise ConfigError(f"{name}: value is None; use Missing(reason) for a missing value")
    raise ConfigError(f"{name}: unsupported value type {type(value).__name__}")


def _encode_value(value: object) -> object:
    if isinstance(value, Missing):
        return {"missing": value.reason}
    if isinstance(value, tuple):
        return [_encode_value(item) for item in value]
    return value


def _decode_value(value: object) -> object:
    if isinstance(value, dict):
        if set(value) != {"missing"}:
            raise ConfigError(f"cannot decode parameter value {value!r}")
        return Missing(value["missing"])
    if isinstance(value, list):
        return tuple(_decode_value(item) for item in value)
    return value


def format_utc(moment: datetime) -> str:
    """ISO 8601 in UTC with a trailing Z (CONTRACTS.md 1.1)."""
    if moment.tzinfo is None:
        raise ConfigError(f"timestamp {moment!r} has no time zone")
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ").replace(".000000Z", "Z")


def parse_utc(text: str) -> datetime:
    moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if moment.tzinfo is None:
        raise ConfigError(f"timestamp {text!r} has no time zone")
    return moment.astimezone(timezone.utc)


@dataclass(frozen=True)
class Param:
    """One parameter value with its provenance (CONTRACTS.md section 2)."""

    name: str
    value: Any
    units: str
    status: Status
    origin: Origin
    layer: Layer
    source: str
    retrieved_at: datetime | None = None
    uncertainty: Uncertainty | None = None
    sample_size: int | None = None
    evidence: str | None = None
    transformations: tuple[str, ...] = ()
    snapshot_id: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name or any(ch.isspace() for ch in self.name):
            raise ConfigError(f"invalid parameter name {self.name!r}")
        try:
            object.__setattr__(self, "status", Status(self.status))
            object.__setattr__(self, "origin", Origin(self.origin))
            object.__setattr__(self, "layer", Layer(self.layer))
        except ValueError as exc:
            raise ConfigError(f"{self.name}: {exc}") from None
        value = _clean_value(self.name, self.value)
        if self.uncertainty is not None:
            if not isinstance(self.uncertainty, Uncertainty):
                raise ConfigError(f"{self.name}: uncertainty must be an Uncertainty")
            if not _is_real(value):
                raise ConfigError(f"{self.name}: uncertainty is allowed only on a numeric value")
            value = float(value)
        object.__setattr__(self, "value", value)
        if not isinstance(self.units, str):
            raise ConfigError(f"{self.name}: units must be text")
        if not isinstance(self.source, str) or not self.source:
            raise ConfigError(f"{self.name}: every parameter needs a source")
        if self.retrieved_at is not None and self.retrieved_at.tzinfo is None:
            raise ConfigError(f"{self.name}: retrieved_at must be time-zone aware (UTC)")
        if self.sample_size is not None and (not isinstance(self.sample_size, int) or self.sample_size < 0):
            raise ConfigError(f"{self.name}: sample_size must be a whole number >= 0")
        object.__setattr__(self, "transformations", tuple(self.transformations))

    @property
    def is_missing(self) -> bool:
        return isinstance(self.value, Missing)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "value": _encode_value(self.value),
            "units": self.units,
            "status": self.status.value,
            "origin": self.origin.value,
            "layer": self.layer.value,
            "source": self.source,
            "retrieved_at": format_utc(self.retrieved_at) if self.retrieved_at else None,
            "uncertainty": self.uncertainty.to_dict() if self.uncertainty else None,
            "sample_size": self.sample_size,
            "evidence": self.evidence,
            "transformations": list(self.transformations),
            "snapshot_id": self.snapshot_id,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Param:
        return cls(
            name=data["name"],
            value=_decode_value(data["value"]),
            units=data["units"],
            status=Status(data["status"]),
            origin=Origin(data["origin"]),
            layer=Layer(data["layer"]),
            source=data["source"],
            retrieved_at=parse_utc(data["retrieved_at"]) if data.get("retrieved_at") else None,
            uncertainty=Uncertainty.from_dict(data["uncertainty"]) if data.get("uncertainty") else None,
            sample_size=data.get("sample_size"),
            evidence=data.get("evidence"),
            transformations=tuple(data.get("transformations") or ()),
            snapshot_id=data.get("snapshot_id"),
        )


class EngineValues:
    """Plain values handed to the race-config builder. Asking for a missing value raises; it never returns 0."""

    __slots__ = ("_values", "_missing")

    def __init__(self, values: Mapping[str, object], missing: Mapping[str, str]) -> None:
        self._values = dict(values)
        self._missing = dict(missing)

    def __getitem__(self, name: str) -> Any:
        try:
            return self._values[name]
        except KeyError:
            if name in self._missing:
                raise MissingDataError(f"parameter {name!r} is missing: {self._missing[name]}") from None
            raise MissingDataError(f"parameter {name!r} is not in the resolved parameter set") from None

    def __contains__(self, name: object) -> bool:
        return name in self._values

    def names(self) -> tuple[str, ...]:
        return tuple(sorted(self._values))


@dataclass(frozen=True)
class ParamDiff:
    """One difference between two parameter sets: `changed`, `added` or `removed`."""

    name: str
    kind: str
    baseline: Param | None
    current: Param | None


def canonical_json(data: object) -> str:
    """Deterministic JSON used for every content hash: sorted keys, no whitespace, exact float repr."""
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _params_hash(params: Mapping[str, Param]) -> str:
    return sha256_text(canonical_json([params[name].to_dict() for name in sorted(params)]))


@dataclass(frozen=True)
class ResolvedParameterSet:
    """The resolved parameters of one experiment, keyed by name, with a content hash.

    Build it with `from_params`. The constructor recomputes the hash and refuses a mismatch, so a stored
    set that was edited after the fact cannot be loaded silently. Treat `params` as read-only.
    """

    params: Mapping[str, Param]
    content_hash: str

    def __post_init__(self) -> None:
        for name, param in self.params.items():
            if name != param.name:
                raise ConfigError(f"parameter stored under {name!r} is named {param.name!r}")
        expected = _params_hash(self.params)
        if self.content_hash != expected:
            raise ConfigError("parameter set content hash does not match its contents")

    @classmethod
    def from_params(cls, params: Iterable[Param]) -> ResolvedParameterSet:
        collected: dict[str, Param] = {}
        for param in params:
            if param.name in collected:
                raise ConfigError(f"parameter {param.name!r} appears twice")
            collected[param.name] = param
        ordered = {name: collected[name] for name in sorted(collected)}
        return cls(ordered, _params_hash(ordered))

    def __len__(self) -> int:
        return len(self.params)

    def __contains__(self, name: object) -> bool:
        return name in self.params

    def __iter__(self) -> Iterator[Param]:
        return iter(self.params.values())

    def get(self, name: str) -> Param:
        try:
            return self.params[name]
        except KeyError:
            raise MissingDataError(f"parameter {name!r} is not in the resolved parameter set") from None

    def uncertain_names(self) -> tuple[str, ...]:
        """Names of parameters that are sampled in each simulation (normal uncertainty with sd > 0)."""
        return tuple(
            name for name, p in self.params.items()
            if not p.is_missing and p.uncertainty is not None and p.uncertainty.sd and p.uncertainty.sd > 0
        )

    def to_engine_values(self, draw: Mapping[str, float] | None = None) -> EngineValues:
        """Point values (`draw=None`), or one sample: value + sd * deviate for each uncertain parameter.
        `draw` holds standard normal deviates; a `t4` parameter turns its own into a Student-t deviate."""
        values: dict[str, object] = {}
        missing: dict[str, str] = {}
        uncertain = set(self.uncertain_names()) if draw is not None else set()
        for name, param in self.params.items():
            if param.is_missing:
                missing[name] = param.value.reason
                continue
            value = param.value
            if name in uncertain:
                if name not in draw:
                    raise ConfigError(f"parameter draw has no deviate for {name!r}")
                z = float(draw[name])
                value = float(value) + param.uncertainty.sd * (t4_deviate(z) if param.uncertainty.kind == "t4" else z)
            values[name] = value
        return EngineValues(values, missing)

    def status_counts(self) -> dict[str, int]:
        counts = {status.value: 0 for status in Status}
        for param in self.params.values():
            counts[param.status.value] += 1
        return counts

    def share_estimated_or_assumed(self) -> float:
        """Share of parameters whose status is `estimated` or `assumed` (shown in every report header)."""
        if not self.params:
            return 0.0
        counts = self.status_counts()
        return (counts[Status.ESTIMATED.value] + counts[Status.ASSUMED.value]) / len(self.params)

    def diff(self, baseline: ResolvedParameterSet) -> list[ParamDiff]:
        """What differs from `baseline`: value, units, status, layer, source or uncertainty."""
        out: list[ParamDiff] = []
        for name in sorted(set(self.params) | set(baseline.params)):
            mine, theirs = self.params.get(name), baseline.params.get(name)
            if theirs is None:
                out.append(ParamDiff(name, "added", None, mine))
            elif mine is None:
                out.append(ParamDiff(name, "removed", theirs, None))
            elif mine.to_dict() != theirs.to_dict():
                out.append(ParamDiff(name, "changed", theirs, mine))
        return out

    def to_dict(self) -> dict[str, Any]:
        return {"content_hash": self.content_hash, "params": [p.to_dict() for p in self.params.values()]}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> ResolvedParameterSet:
        params = {d["name"]: Param.from_dict(d) for d in data["params"]}
        return cls({name: params[name] for name in sorted(params)}, data["content_hash"])

    def to_frame(self):  # -> pandas.DataFrame (pandas imported lazily: the engine never needs it)
        import pandas as pd

        rows = []
        for p in self.params.values():
            rows.append({
                "name": p.name,
                "value_json": canonical_json(_encode_value(p.value)),
                "units": p.units,
                "status": p.status.value,
                "origin": p.origin.value,
                "layer": p.layer.value,
                "source": p.source,
                "retrieved_at": format_utc(p.retrieved_at) if p.retrieved_at else None,
                "uncertainty_kind": p.uncertainty.kind if p.uncertainty else None,
                "uncertainty_sd": p.uncertainty.sd if p.uncertainty else None,
                "sample_size": p.sample_size,
                "evidence": p.evidence,
                "transformations": "; ".join(p.transformations),
                "snapshot_id": p.snapshot_id,
            })
        frame = pd.DataFrame(rows)
        dtypes = {c: "string" for c in ("name", "value_json", "units", "status", "origin", "layer", "source",
                                        "retrieved_at", "uncertainty_kind", "evidence", "transformations",
                                        "snapshot_id")}
        dtypes.update({"uncertainty_sd": "Float64", "sample_size": "Int64"})
        return frame.astype(dtypes) if rows else frame
