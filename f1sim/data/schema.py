"""Processed data tables: columns, types, keys and how `available_from` is set (CONTRACTS.md section 3).

Every table also carries the provenance columns `source`, `retrieved_at`, `available_from`, `status` and
`snapshot_id`. Missing values are nullable NA, never 0 or an empty string (brief rule 5).
`validate` refuses a table with a missing column, a wrong type, a missing key value or a duplicate key
(brief rule 11); data quirks that are not errors go to the `issues` table instead.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from f1sim.errors import ValidationError

S, I16, I32, F, B, T = "string", "Int16", "Int32", "Float64", "boolean", "datetime64[ns, UTC]"
PROVENANCE = {"source": S, "retrieved_at": T, "available_from": T, "status": S, "snapshot_id": S}


@dataclass(frozen=True)
class Table:
    key: tuple[str, ...]
    columns: dict[str, str]
    availability: str          # "schedule", "session_start", "session_end" or "row_time"
    required: tuple[str, ...] = ()


TABLES: dict[str, Table] = {
    "events": Table(("event_id",), {
        "event_id": S, "season": I16, "round": I16, "name": S, "circuit_id": S, "circuit_name": S,
        "locality": S, "country": S, "format": S, "race_start": T, "race_start_jolpica": T,
        "first_session_start": T, "completed": B, "holdout": B, "openf1_meeting_key": I32,
        "scheduled_laps": I16, "lap_length_m": F,
    }, "schedule", ("season", "round", "name", "circuit_id", "format", "race_start")),
    "sessions": Table(("session_id",), {
        "session_id": S, "event_id": S, "session_code": S, "session_name": S, "openf1_session_key": I32,
        "scheduled_start": T, "scheduled_end": T, "actual_start": T, "actual_end": T, "has_data": B,
    }, "schedule", ("event_id", "session_code", "scheduled_start", "scheduled_end")),
    "entries": Table(("session_id", "car_id"), {
        "session_id": S, "car_id": S, "driver_id": S, "team_id": S, "driver_code": S, "car_number": I16,
        "openf1_team_name": S, "mapping_method": S,
    }, "session_start", ("driver_id", "team_id", "car_number")),
    "laps": Table(("session_id", "driver_id", "lap_number"), {
        "session_id": S, "driver_id": S, "lap_number": I16, "lap_start": T, "lap_time_s": F,
        "s1_s": F, "s2_s": F, "s3_s": F, "speed_i1_mps": F, "speed_i2_mps": F, "speed_trap_mps": F,
        "is_pit_out": B, "is_pit_in": B, "stint_number": I16, "compound_role": S, "tyre_age_laps": I16,
        "position": I16,
    }, "session_end"),
    "stints": Table(("session_id", "driver_id", "stint_number"), {
        "session_id": S, "driver_id": S, "stint_number": I16, "compound_role": S, "compound": S,
        "lap_start": I16, "lap_end": I16, "tyre_age_at_start_laps": I16,
    }, "session_end"),
    "pit_stops": Table(("session_id", "driver_id", "lap_number"), {
        "session_id": S, "driver_id": S, "lap_number": I16, "time": T, "lane_time_s": F,
        "stationary_time_s": F, "jolpica_lane_time_s": F,
    }, "session_end"),
    "race_control": Table(("session_id", "sequence"), {
        "session_id": S, "sequence": I32, "time": T, "lap_number": I16, "category": S, "flag": S,
        "scope": S, "sector": I16, "driver_id": S, "message": S, "kind": S,
    }, "row_time", ("time", "message", "kind")),
    "weather": Table(("session_id", "time"), {
        "session_id": S, "time": T, "air_temp_c": F, "track_temp_c": F, "humidity": F, "pressure_pa": F,
        "rain_flag": B, "wind_speed_mps": F, "wind_direction_deg": F,
    }, "row_time"),
    "results": Table(("session_id", "driver_id"), {
        "session_id": S, "driver_id": S, "team_id": S, "car_number": I16, "position": I16,
        "position_text": S, "classified": B, "finish_status": S, "status_text": S, "laps_completed": I16,
        "elapsed_time_s": F, "points": F, "grid_position": I16, "pit_lane_start": B,
    }, "session_end", ("team_id", "classified", "finish_status")),
    "qualifying": Table(("session_id", "driver_id"), {
        "session_id": S, "driver_id": S, "team_id": S, "car_number": I16, "position": I16,
        "q1_s": F, "q2_s": F, "q3_s": F,
    }, "session_end", ("team_id",)),
    "lap_positions": Table(("session_id", "driver_id", "lap_number"), {
        "session_id": S, "driver_id": S, "lap_number": I16, "lap_time_s": F, "position": I16,
    }, "session_end"),
    "positions": Table(("session_id", "driver_id", "time"), {
        "session_id": S, "driver_id": S, "time": T, "position": I16,
    }, "session_end"),
    "intervals": Table(("session_id", "driver_id", "time"), {
        "session_id": S, "driver_id": S, "time": T, "gap_to_leader_s": F, "interval_s": F,
        "laps_behind_leader": I16, "laps_behind_ahead": I16,
    }, "session_end"),
    "overtakes": Table(("session_id", "time", "overtaking_driver_id", "overtaken_driver_id"), {
        "session_id": S, "time": T, "overtaking_driver_id": S, "overtaken_driver_id": S, "position": I16,
    }, "session_end"),
}

# FIA documents (Stage 2c). available_from = the document's publication time on fia.com (D-031).
TABLES["grids"] = Table(("event_id", "session_code", "grid_kind", "driver_id"), {
    "event_id": S, "session_code": S, "grid_kind": S, "driver_id": S, "car_number": I16, "position": I16,
    "pit_lane_start": B, "document": S,
}, "document", ("car_number",))
TABLES["penalties"] = Table(("event_id", "session_code", "note_index", "car_number"), {
    "event_id": S, "session_code": S, "note_index": I16, "car_number": I16, "driver_id": S, "grid_places": I16,
    "back_of_grid": B, "pit_lane": B, "note": S, "document": S,
}, "document", ("driver_id", "note"))
TABLES["compound_nominations"] = Table(("event_id",), {
    "event_id": S, "hard": S, "medium": S, "soft": S, "document": S,
}, "document", ("hard", "medium", "soft"))
TABLES["circuits"] = Table(("event_id",), {
    "event_id": S, "lap_length_m": F, "sector1_m": F, "sector2_m": F, "sector3_m": F, "document": S,
}, "document", ("lap_length_m",))

# Imported datasets (Stage 2b): `user_<dataset>`, origin user_supplied, available from the time the mapping
# file declares. Two imports may hold the same rows; `import_id` keeps them apart.
from f1sim.data.datasets import DATASETS as _DATASETS  # noqa: E402

_KIND = {"string": S, "choice": S, "int": I16, "float": F, "bool": B, "time": T}
for _ds in _DATASETS.values():
    _cols = {"session_id": S} if _ds.has_session else {}
    _cols.update({_f.name: _KIND[_f.kind] for _f in _ds.fields})
    _cols["import_id"] = S
    TABLES[f"user_{_ds.name}"] = Table(_ds.key + ("import_id",), _cols, "declared")

# Bookkeeping tables: no availability rule of their own (they describe how the snapshot was built).
META_TABLES: dict[str, dict[str, str]] = {
    "crosswalk": {"kind": S, "canonical_id": S, "source": S, "source_id": S, "valid_for": S, "method": S},
    "discrepancies": {"table": S, "key": S, "field": S, "source_a": S, "value_a": S, "source_b": S,
                      "value_b": S, "chosen": S, "note": S},
    "issues": {"table": S, "key": S, "column": S, "value": S, "problem": S, "action": S},
}


def empty(name: str) -> pd.DataFrame:
    cols = {**TABLES[name].columns, **PROVENANCE} if name in TABLES else META_TABLES[name]
    return pd.DataFrame({c: pd.Series(dtype=t) for c, t in cols.items()})


def conform(name: str, frame: pd.DataFrame) -> pd.DataFrame:
    """Column order and types as declared. Raises ValidationError naming the column that does not fit."""
    cols = {**TABLES[name].columns, **PROVENANCE} if name in TABLES else META_TABLES[name]
    missing = [c for c in cols if c not in frame.columns]
    extra = [c for c in frame.columns if c not in cols]
    if missing or extra:
        raise ValidationError(f"table {name}: missing columns {missing}, unexpected columns {extra}")
    out = {}
    for col, dtype in cols.items():
        try:
            if dtype == T:
                out[col] = pd.to_datetime(frame[col], utc=True, format="ISO8601")
            else:
                out[col] = frame[col].astype(dtype)
        except (TypeError, ValueError) as exc:
            bad = frame[col].iloc[:3].tolist()
            raise ValidationError(f"table {name}: column {col} is not {dtype} ({exc}); first values {bad}") from None
    return pd.DataFrame(out, index=range(len(frame)))


def validate(name: str, frame: pd.DataFrame) -> None:
    """Key present and unique, required columns present (row-level report on failure)."""
    if name not in TABLES:
        return
    spec = TABLES[name]
    problems = []
    for col in spec.key + spec.required + ("source", "available_from", "status"):
        bad = frame.index[frame[col].isna()].tolist()
        if bad:
            problems.append(f"{name}: column {col} is missing in {len(bad)} row(s), first rows {bad[:5]}")
    dupes = frame[frame.duplicated(list(spec.key), keep=False)]
    if len(dupes):
        sample = dupes.head(4)[list(spec.key)].to_dict("records")
        problems.append(f"{name}: {len(dupes)} rows share a key {spec.key}; for example {sample}")
    if problems:
        raise ValidationError(f"table {name} failed validation", problems)
