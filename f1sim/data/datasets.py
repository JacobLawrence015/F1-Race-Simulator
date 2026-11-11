"""Dataset types you can import (brief 7.5): fields, units, ranges and keys, and their templates.

Each dataset has internal fields in SI units (CONTRACTS.md 1.1). A mapping file says which of your
columns holds which field and in what units; the importer converts and checks. Templates in
`templates/` are generated from these definitions:

    uv run python -m f1sim.data.datasets      # rewrites templates/ (a test checks they match)
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

TEMPLATES = Path(__file__).resolve().parent.parent.parent / "templates"
SESSION_CODES = ("FP1", "FP2", "FP3", "SQ", "S", "Q", "R")
ROLES = ("SOFT", "MEDIUM", "HARD", "INTERMEDIATE", "WET")
EVENT_ID = r"^\d{4}-\d{2}-[a-z0-9_]+$"
DRIVER_ID = r"^[a-z0-9_]+$"


@dataclass(frozen=True)
class Field:
    name: str
    kind: str                   # string, choice, int, float, bool, time
    unit: str | None = None     # internal unit of a float field
    required: bool = False
    minimum: float | None = None
    maximum: float | None = None
    choices: tuple[str, ...] | None = None
    pattern: str | None = None
    help: str = ""


@dataclass(frozen=True)
class Dataset:
    name: str
    description: str
    fields: tuple[Field, ...]
    key: tuple[str, ...]

    def field(self, name: str) -> Field:
        return next(f for f in self.fields if f.name == name)

    @property
    def has_session(self) -> bool:
        return any(f.name == "session_code" for f in self.fields)


def _event() -> Field:
    return Field("event_id", "string", required=True, pattern=EVENT_ID, help="e.g. 2026-20-interlagos (see `f1sim event list`)")


def _driver() -> Field:
    return Field("driver_id", "string", required=True, pattern=DRIVER_ID, help="Jolpica driver id, e.g. leclerc")


def _session() -> Field:
    return Field("session_code", "choice", required=True, choices=SESSION_CODES)


DATASETS: dict[str, Dataset] = {d.name: d for d in (
    Dataset("laps", "Lap times you hold (for example your own timing or a team file)", (
        _event(), _session(), _driver(),
        Field("lap_number", "int", required=True, minimum=1, maximum=200),
        Field("lap_time_s", "float", "s", minimum=30, maximum=600),
        Field("s1_s", "float", "s", minimum=5, maximum=300), Field("s2_s", "float", "s", minimum=5, maximum=300),
        Field("s3_s", "float", "s", minimum=5, maximum=300),
        Field("compound_role", "choice", choices=ROLES), Field("tyre_age_laps", "int", minimum=0, maximum=100),
        Field("fuel_kg", "float", "kg", minimum=0, maximum=150), Field("lap_start", "time"),
    ), ("event_id", "session_code", "driver_id", "lap_number")),
    Dataset("stints", "Stints: compound, laps and set state", (
        _event(), _session(), _driver(),
        Field("stint_number", "int", required=True, minimum=1, maximum=20),
        Field("compound_role", "choice", required=True, choices=ROLES),
        Field("lap_start", "int", required=True, minimum=1, maximum=200), Field("lap_end", "int", minimum=1, maximum=200),
        Field("tyre_age_at_start_laps", "int", minimum=0, maximum=100), Field("new_set", "bool"),
    ), ("event_id", "session_code", "driver_id", "stint_number")),
    Dataset("pit_stops", "Pit stops: pit-lane and stationary times", (
        _event(), _session(), _driver(),
        Field("lap_number", "int", required=True, minimum=1, maximum=200),
        Field("lane_time_s", "float", "s", minimum=5, maximum=180),
        Field("stationary_time_s", "float", "s", minimum=0.5, maximum=120),
    ), ("event_id", "session_code", "driver_id", "lap_number")),
    Dataset("weather_forecast", "A forecast published before the race: rain probability over time", (
        _event(), Field("issued_at", "time", required=True, help="when the forecast was published"),
        Field("valid_from", "time", required=True), Field("valid_to", "time"),
        Field("rain_probability", "float", "fraction", required=True, minimum=0, maximum=1),
        Field("air_temp_c", "float", "degC", minimum=-20, maximum=60),
        Field("track_temp_c", "float", "degC", minimum=-20, maximum=80),
    ), ("event_id", "issued_at", "valid_from")),
    Dataset("tyre_sets", "Tyre sets each driver has for the race (brief 9.7)", (
        _event(), _driver(), Field("set_number", "int", required=True, minimum=1, maximum=30),
        Field("compound_role", "choice", required=True, choices=ROLES), Field("new", "bool", required=True),
        Field("laps_used", "int", required=True, minimum=0, maximum=100),
    ), ("event_id", "driver_id", "set_number")),
    Dataset("compound_nominations", "Pirelli's choice of C1 to C5 for an event", (
        _event(), Field("hard", "choice", required=True, choices=("C1", "C2", "C3", "C4", "C5")),
        Field("medium", "choice", required=True, choices=("C1", "C2", "C3", "C4", "C5")),
        Field("soft", "choice", required=True, choices=("C1", "C2", "C3", "C4", "C5")),
    ), ("event_id",)),
    Dataset("bookmaker_odds", "Bookmaker odds, for the Stage 3 baseline (brief 15)", (
        _event(), _driver(), Field("market", "choice", required=True, choices=("WIN", "PODIUM", "POINTS")),
        Field("bookmaker", "string", required=True), Field("captured_at", "time", required=True),
        Field("decimal_odds", "float", "ratio", required=True, minimum=1.0001, maximum=10000),
    ), ("event_id", "driver_id", "market", "bookmaker", "captured_at")),
    Dataset("grid", "A starting grid you set (kept apart from the official and computed grids)", (
        _event(), _driver(), Field("position", "int", required=True, minimum=1, maximum=30),
        Field("pit_lane_start", "bool"),
    ), ("event_id", "driver_id")),
)}


def render_template_csv(ds: Dataset) -> str:
    return ",".join(f.name for f in ds.fields) + "\n"


def render_template_mapping(ds: Dataset) -> str:
    lines = [
        f"# Mapping for a `{ds.name}` file: {ds.description}.",
        "# Copy this file and the matching CSV, put your data in the CSV, then edit the lines marked EDIT.",
        "# Import with:  uv run f1sim data import <your file> --mapping <this file>",
        "# Each entry under `columns` is: <column name in your file>: {field: <internal field>, units: <your units>}.",
        "# Leave `units` out when the column is already in the internal unit shown.",
        "# `values` translates codes, for example {S: SOFT, M: MEDIUM, H: HARD}.",
        f"dataset: {ds.name}",
        "file_format: csv                       # csv, xlsx, json or parquet",
        "available_from: REPLACE-WITH-UTC-TIME  # EDIT: when this information became public, e.g. 2026-11-07T19:00:00Z",
        "status: measured                       # EDIT if needed: measured, estimated or assumed",
        "timezone: UTC                          # EDIT: time zone of any timestamps written without an offset",
        "columns:",
    ]
    for f in ds.fields:
        notes = [f.kind + (f", {f.unit}" if f.unit else "")]
        if f.required:
            notes.append("required")
        if f.minimum is not None or f.maximum is not None:
            notes.append(f"range {f.minimum:g} to {f.maximum:g}")
        if f.choices:
            notes.append("one of " + "/".join(f.choices))
        if f.help:
            notes.append(f.help)
        lines.append(f"  {f.name}: {{field: {f.name}}}".ljust(44) + "# " + "; ".join(notes))
    return "\n".join(lines) + "\n"


def write_templates(folder: Path = TEMPLATES) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    for ds in DATASETS.values():
        for name, text in ((f"{ds.name}.csv", render_template_csv(ds)), (f"{ds.name}.mapping.yaml", render_template_mapping(ds))):
            path = folder / name
            path.write_text(text, encoding="utf-8", newline="\n")
            written.append(path)
    return written


if __name__ == "__main__":
    for p in write_templates():
        print(f"wrote {p}")
