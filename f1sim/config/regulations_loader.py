"""Regulations as versioned data (brief 5.2 and 6; CONTRACTS.md 4.1; DECISIONS.md D-004).

Files: `f1sim/config/regulations/<season>/<group>.yaml`, one list of rules per file, plus `issues.yaml`
with the issue history of each section. Each rule lists its versions with section, issue, effective
dates and status, and may carry per-event overrides. `load_regulations` picks the version in force on
the event date, applies any override for the event, converts the value to SI units and returns it as a
`Param` named `reg.<name>`.

Status mapping (D-015): `verified from FIA document` -> measured; `from secondary source` and
`unverified` -> assumed. The regulation's own status and article are kept in `evidence`.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from f1sim.errors import ConfigError, RegulationLookupError
from f1sim.models.params import Layer, Origin, Param, Status

REGULATIONS_DIR = Path(__file__).resolve().parent / "regulations"

REG_STATUSES = {
    "verified from FIA document": (Status.MEASURED, Origin.FIA_DOCUMENT),
    "unverified": (Status.ASSUMED, Origin.FIA_DOCUMENT),
    "from secondary source": (Status.ASSUMED, Origin.SECONDARY_SOURCE),
}
SECTIONS = ("A", "B", "C", "D", "E", "F")

# Published unit -> (SI unit, factor). Units not listed are kept as they are (points, laps, MJ, ...).
TO_SI = {
    "km": ("m", 1000.0),
    "km/h": ("m/s", 1.0 / 3.6),
    "h": ("s", 3600.0),
    "min": ("s", 60.0),
    "ms": ("s", 0.001),
    "%": ("fraction", 0.01),
}
_REQUIRED_RULE_KEYS = ("id", "name", "description", "units", "article", "versions")
_REQUIRED_VERSION_KEYS = ("value", "section", "issue", "effective_from", "status")


@dataclass(frozen=True)
class RegulationSet:
    """The regulation values in force for one event."""

    season: int
    on_date: date
    event_id: str | None
    params: dict[str, Param]
    issues_in_force: dict[str, int]       # section -> issue in force on `on_date` (assumption A-01)
    issues_read: dict[str, list[int]]     # section -> issues the values in `params` were read from


def _load_yaml(path: Path) -> Any:
    try:
        with path.open(encoding="utf-8") as fh:
            return yaml.safe_load(fh)
    except yaml.YAMLError as exc:
        raise ConfigError(f"{path.name}: not valid YAML: {exc}") from None


def _check_date(value: object, where: str) -> date:
    if not isinstance(value, date):
        raise ConfigError(f"{where}: expected a date (YYYY-MM-DD), got {value!r}")
    return value


def _validate_rule(rule: object, where: str) -> dict:
    if not isinstance(rule, dict):
        raise ConfigError(f"{where}: each rule must be a mapping")
    for key in _REQUIRED_RULE_KEYS:
        if key not in rule:
            raise ConfigError(f"{where}: rule {rule.get('id', '?')} lacks {key!r}")
    where = f"{where}#{rule['id']}"
    versions = rule["versions"]
    if not isinstance(versions, list) or not versions:
        raise ConfigError(f"{where}: needs at least one version")
    spans = []
    for v in versions:
        for key in _REQUIRED_VERSION_KEYS:
            if key not in v:
                raise ConfigError(f"{where}: a version lacks {key!r}")
        if v["status"] not in REG_STATUSES:
            raise ConfigError(f"{where}: unknown status {v['status']!r}")
        if v["section"] not in SECTIONS or not isinstance(v["issue"], int) or v["issue"] < 1:
            raise ConfigError(f"{where}: bad section or issue")
        start = _check_date(v["effective_from"], where)
        end = _check_date(v["effective_to"], where) if v.get("effective_to") is not None else None
        if end is not None and end < start:
            raise ConfigError(f"{where}: effective_to is before effective_from")
        spans.append((start, end))
    spans.sort(key=lambda s: s[0])
    for (s1, e1), (s2, _) in zip(spans[:-1], spans[1:]):
        if e1 is None or e1 >= s2:
            raise ConfigError(f"{where}: versions overlap (one starting {s1} runs into one starting {s2})")
    overrides = rule.get("event_overrides") or {}
    if not isinstance(overrides, dict):
        raise ConfigError(f"{where}: event_overrides must be a mapping")
    for event_id, ov in overrides.items():
        if not isinstance(ov, dict) or "value" not in ov or "status" not in ov or "source" not in ov:
            raise ConfigError(f"{where}: override for {event_id} needs value, status and source")
        if ov["status"] not in REG_STATUSES:
            raise ConfigError(f"{where}: override for {event_id} has unknown status {ov['status']!r}")
    return rule


def _to_si(value: object, units: str, where: str) -> tuple[object, str, tuple[str, ...]]:
    if units not in TO_SI:
        return value, units, ()
    si, factor = TO_SI[units]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(f"{where}: a value in {units} must be a number")
    return float(value) * factor, si, (f"converted {units} -> {si} (x {factor:g})",)


def load_issue_history(season: int, directory: Path | None = None) -> dict[str, list[tuple[int, date]]]:
    path = (directory or REGULATIONS_DIR) / str(season) / "issues.yaml"
    if not path.exists():
        raise ConfigError(f"no issue history for season {season} at {path}")
    raw = _load_yaml(path) or {}
    history: dict[str, list[tuple[int, date]]] = {}
    for section, items in raw.items():
        if section not in SECTIONS:
            raise ConfigError(f"issues.yaml: unknown section {section!r}")
        history[section] = sorted((int(i["issue"]), _check_date(i["date"], "issues.yaml")) for i in items)
    return history


def issues_in_force(history: dict[str, list[tuple[int, date]]], on_date: date) -> dict[str, int]:
    """The latest issue of each section published on or before `on_date` (assumption A-01)."""
    out = {}
    for section, items in history.items():
        published = [issue for issue, day in items if day <= on_date]
        if published:
            out[section] = max(published)
    return out


def load_rules(season: int, directory: Path | None = None) -> dict[str, tuple[str, dict]]:
    """All rules of a season, validated: id -> (file name, rule)."""
    folder = (directory or REGULATIONS_DIR) / str(season)
    if not folder.is_dir():
        raise ConfigError(f"no regulation files for season {season} at {folder}")
    rules: dict[str, tuple[str, dict]] = {}
    names: set[str] = set()
    for path in sorted(folder.glob("*.yaml")):
        if path.name == "issues.yaml":
            continue
        content = _load_yaml(path) or []
        if not isinstance(content, list):
            raise ConfigError(f"{path.name}: expected a list of rules")
        for rule in content:
            rule = _validate_rule(rule, path.name)
            if rule["id"] in rules or rule["name"] in names:
                raise ConfigError(f"{path.name}: rule id {rule['id']} or name {rule['name']} is defined twice")
            rules[rule["id"]] = (path.name, rule)
            names.add(rule["name"])
    return rules


def load_regulations(season: int, on_date: date, event_id: str | None = None,
                     *, directory: Path | None = None) -> RegulationSet:
    """The regulation values in force on `on_date`, with any override for `event_id` applied.

    Raises RegulationLookupError if a rule has no version, or more than one, in force on that date.
    """
    rules = load_rules(season, directory)
    params: dict[str, Param] = {}
    read: dict[str, set[int]] = {}
    for rule_id, (file_name, rule) in rules.items():
        in_force = [v for v in rule["versions"]
                    if v["effective_from"] <= on_date and (v.get("effective_to") is None or on_date <= v["effective_to"])]
        if len(in_force) != 1:
            raise RegulationLookupError(f"{rule_id} ({rule['name']}): {len(in_force)} versions in force on {on_date}")
        version = in_force[0]
        value, status_text, source = version["value"], version["status"], f"regulations/{season}/{file_name}#{rule_id}"
        override = (rule.get("event_overrides") or {}).get(event_id) if event_id else None
        span = f"effective {version['effective_from']} to {version.get('effective_to') or 'open'}"
        evidence = f"{rule['article']}; Section {version['section']} Issue {version['issue']:02d}; {status_text}; {span}"
        if version.get("note"):
            evidence += f"; {version['note']}"
        if override is not None:
            value, status_text = override["value"], override["status"]
            evidence = f"event override for {event_id} from {override['source']}; {status_text}; base rule: {evidence}"
        value, units, transformations = _to_si(value, rule["units"], f"{file_name}#{rule_id}")
        status, origin = REG_STATUSES[status_text]
        params[f"reg.{rule['name']}"] = Param(
            name=f"reg.{rule['name']}", value=value, units=units, status=status, origin=origin,
            layer=Layer.DEFAULT, source=source, evidence=evidence, transformations=transformations,
        )
        read.setdefault(version["section"], set()).add(int(version["issue"]))
    history = load_issue_history(season, directory)
    return RegulationSet(
        season=season, on_date=on_date, event_id=event_id, params=params,
        issues_in_force=issues_in_force(history, on_date),
        issues_read={s: sorted(v) for s, v in sorted(read.items())},
    )


def scheduled_laps(lap_length_m: float, race_distance_min_m: float) -> int:
    """Fewest complete laps whose distance exceeds the minimum race distance (B2.5.2)."""
    if lap_length_m <= 0 or race_distance_min_m <= 0:
        raise ConfigError("lap length and race distance must be positive")
    return int(race_distance_min_m // lap_length_m) + 1
