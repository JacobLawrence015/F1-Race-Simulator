"""File importer (brief 7.5; CONTRACTS.md 4.4): CSV, XLSX, JSON and Parquet files you supply.

A mapping file names the dataset, the columns and their units, the time zone of local timestamps and
when the information became public (`available_from`, required). The importer:

- converts units to SI (seconds, m/s, kg, fraction, °C, Pa);
- checks types, ranges, allowed values, timestamps and time zones, required values and duplicate keys,
  and, when a snapshot exists, that each event and driver is known;
- treats a blank cell or a missing marker ("NA", "N/A", "null") as missing; never "0";
- rejects the whole file if anything is wrong, with one line per problem: row, column, value, rule.
  Row 1 is the first data row after the header.

Accepted imports are stored under `<data dir>/imports/<dataset>/<import_id>/` with a copy of the
original file; snapshots carry them as `user_<dataset>` tables with origin `user_supplied` (rule 4).
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pandas as pd
import yaml

from f1sim.data.datasets import DATASETS, Dataset
from f1sim.data.raw_cache import utc_now
from f1sim.errors import ConfigError, ValidationError
from f1sim.models.params import format_utc, parse_utc

FORMATS = ("csv", "xlsx", "json", "parquet")
STATUSES = ("measured", "estimated", "assumed")
DEFAULT_MISSING = ("", "NA", "N/A", "null", "NULL", "None")
MAX_REPORTED = 1000

# Internal unit -> {declared unit: (multiply, divide) or a named conversion}. Values are converted,
# then range-checked. Dividing (92347 / 1000) rather than multiplying by 0.001 keeps exact decimals exact.
UNITS: dict[str, dict[str, Any]] = {
    "s": {"s": (1, 1), "ms": (1, 1000), "min": (60, 1), "h": (3600, 1), "laptime": "laptime"},
    "m/s": {"m/s": (1, 1), "km/h": (1, 3.6), "mph": (0.44704, 1)},
    "kg": {"kg": (1, 1), "lb": (0.45359237, 1)},
    "fraction": {"fraction": (1, 1), "%": (1, 100)},
    "degC": {"degC": (1, 1), "°C": (1, 1), "degF": "fahrenheit", "°F": "fahrenheit"},
    "Pa": {"Pa": (1, 1), "hPa": (100, 1), "mbar": (100, 1), "kPa": (1000, 1)},
    "ratio": {"ratio": (1, 1)},
}
TRUE, FALSE = {"true", "yes", "y", "1"}, {"false", "no", "n", "0"}


@dataclass(frozen=True)
class ColumnMap:
    column: str
    field: str
    units: str | None
    values: dict[str, str] | None


@dataclass(frozen=True)
class Mapping:
    dataset: Dataset
    file_format: str
    available_from: datetime
    status: str
    timezone: str | None
    columns: tuple[ColumnMap, ...]
    sheet: str | int | None
    missing_values: tuple[str, ...]
    path: Path | None = None


@dataclass(frozen=True)
class ImportProblem:
    row: int | None          # 1 = first data row; None for a problem with the whole file
    column: str | None
    value: str | None
    rule: str


@dataclass
class ImportResult:
    dataset: str
    accepted: bool
    rows_read: int
    problems: list[ImportProblem]
    frame: pd.DataFrame | None
    ignored_columns: list[str] = field(default_factory=list)
    file_sha256: str = ""

    def report(self, limit: int = 20) -> str:
        lines = [f"{self.dataset}: {'accepted' if self.accepted else 'REJECTED'}, {self.rows_read} rows read, "
                 f"{len(self.problems)} problem(s)"]
        for p in self.problems[:limit]:
            where = "file" if p.row is None else f"row {p.row}"
            lines.append(f"  {where}, column {p.column or '-'}, value {p.value!r}: {p.rule}")
        if len(self.problems) > limit:
            lines.append(f"  ... and {len(self.problems) - limit} more (all are in the error report file)")
        if self.ignored_columns:
            lines.append(f"  columns not in the mapping, ignored: {', '.join(self.ignored_columns)}")
        return "\n".join(lines)


def load_mapping(path: Path) -> Mapping:
    try:
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, yaml.YAMLError) as exc:
        raise ConfigError(f"cannot read mapping {path}: {exc}") from None
    return parse_mapping(raw, Path(path))


def parse_mapping(raw: Any, path: Path | None = None) -> Mapping:
    where = f"mapping {path.name}" if path else "mapping"
    if not isinstance(raw, dict):
        raise ConfigError(f"{where}: expected a YAML mapping")
    ds = DATASETS.get(raw.get("dataset"))
    if ds is None:
        raise ConfigError(f"{where}: unknown dataset {raw.get('dataset')!r} (known: {', '.join(DATASETS)})")
    fmt = raw.get("file_format")
    if fmt not in FORMATS:
        raise ConfigError(f"{where}: file_format must be one of {', '.join(FORMATS)}")
    if raw.get("origin", "user_supplied") != "user_supplied":
        raise ConfigError(f"{where}: an imported file has origin user_supplied (brief rule 4), not {raw.get('origin')!r}")
    status = raw.get("status", "measured")
    if status not in STATUSES:
        raise ConfigError(f"{where}: status must be one of {', '.join(STATUSES)}")
    when = raw.get("available_from")
    try:
        available = parse_utc(when.isoformat() if isinstance(when, datetime) else str(when))
    except (ValueError, ConfigError):
        raise ConfigError(f"{where}: available_from must be a time with a zone, e.g. 2026-11-07T19:00:00Z, "
                          f"not {when!r}. It is required: it says when this information became public") from None
    tz = raw.get("timezone")
    if tz is not None:
        try:
            ZoneInfo(tz)
        except (ZoneInfoNotFoundError, ValueError):
            raise ConfigError(f"{where}: unknown time zone {tz!r} (use names like Europe/London or UTC)") from None
    cols = raw.get("columns")
    if not isinstance(cols, dict) or not cols:
        raise ConfigError(f"{where}: `columns` must map your column names to fields")
    maps, used = [], set()
    for column, spec in cols.items():
        if not isinstance(spec, dict) or "field" not in spec:
            raise ConfigError(f"{where}: column {column!r} needs {{field: ...}}")
        name = spec["field"]
        if name not in {f.name for f in ds.fields}:
            raise ConfigError(f"{where}: column {column!r} maps to unknown field {name!r} of {ds.name}")
        if name in used:
            raise ConfigError(f"{where}: field {name!r} is mapped twice")
        used.add(name)
        f = ds.field(name)
        units = spec.get("units")
        if units is not None:
            if f.unit is None or units not in UNITS.get(f.unit, {}):
                allowed = ", ".join(UNITS.get(f.unit or "", {})) or "none (this field has no units)"
                raise ConfigError(f"{where}: column {column!r}: units {units!r} not accepted for {name} (accepted: {allowed})")
        values = spec.get("values")
        if values is not None and not isinstance(values, dict):
            raise ConfigError(f"{where}: column {column!r}: `values` must be a mapping")
        maps.append(ColumnMap(str(column), name, units, {str(k): str(v) for k, v in (values or {}).items()} or None))
    missing = [f.name for f in ds.fields if f.required and f.name not in used]
    if missing:
        raise ConfigError(f"{where}: required field(s) not mapped: {', '.join(missing)}")
    marks = tuple(str(m) for m in raw.get("missing_values", DEFAULT_MISSING))
    if "0" in marks:
        raise ConfigError(f"{where}: 0 cannot be a missing-value marker (brief rule 5)")
    return Mapping(ds, fmt, available, status, tz, tuple(maps), raw.get("sheet"), marks, path)


def read_file(path: Path, mapping: Mapping) -> pd.DataFrame:
    fmt = mapping.file_format
    suffix = Path(path).suffix.lower().lstrip(".")
    if suffix != fmt and not (fmt == "xlsx" and suffix in ("xlsx", "xlsm")):
        raise ConfigError(f"the mapping says {fmt} but the file is .{suffix}")
    try:
        if fmt == "csv":
            return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
        if fmt == "xlsx":
            return pd.read_excel(path, sheet_name=mapping.sheet or 0, dtype=object, engine="openpyxl")
        if fmt == "json":
            data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
            rows = data.get("rows") if isinstance(data, dict) else data
            if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
                raise ValidationError("JSON must be a list of records, or {\"rows\": [records]}")
            return pd.DataFrame(rows)
        return pd.read_parquet(path, engine="pyarrow")
    except (ValidationError, ConfigError):
        raise
    except Exception as exc:
        raise ValidationError(f"cannot read {path}: {type(exc).__name__}: {exc}",
                              [f"file: {type(exc).__name__}: {exc}"]) from None


def _is_missing(value: Any, marks: tuple[str, ...]) -> bool:
    if value is None or value is pd.NA or value is pd.NaT:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    return isinstance(value, str) and value.strip() in marks


def _laptime(text: str) -> float:
    parts = text.strip().split(":")
    seconds = float(parts[-1])
    for i, p in enumerate(reversed(parts[:-1]), start=1):
        seconds += int(p) * 60 ** i
    return seconds


def _convert(value: Any, f, cm: ColumnMap, tz: str | None) -> Any:
    """One cell -> internal value. Raises ValueError with the rule broken."""
    if cm.values:
        key = str(value).strip()
        if key in cm.values:
            value = cm.values[key]
    if f.kind in ("string", "choice"):
        text = str(value).strip()
        if f.kind == "choice":
            text = text.upper()
            if text not in f.choices:
                raise ValueError(f"must be one of {', '.join(f.choices)}")
        if f.pattern and not re.match(f.pattern, text):
            raise ValueError(f"does not look like a valid {f.name}")
        return text
    if f.kind == "bool":
        if isinstance(value, bool):
            return value
        text = str(value).strip().lower()
        if text in TRUE:
            return True
        if text in FALSE:
            return False
        raise ValueError("must be true or false (yes/no, 1/0)")
    if f.kind == "int":
        try:
            number = float(value)
        except (TypeError, ValueError):
            raise ValueError("must be a whole number") from None
        if not number.is_integer():
            raise ValueError("must be a whole number")
        number = int(number)
    elif f.kind == "float":
        factor = UNITS[f.unit][cm.units] if cm.units else (1, 1)
        if factor == "laptime":
            try:
                number = _laptime(str(value))
            except ValueError:
                raise ValueError("must be a time like 1:31.953") from None
        else:
            try:
                number = float(value)
            except (TypeError, ValueError):
                raise ValueError("must be a number") from None
            if not math.isfinite(number):
                raise ValueError("must be a finite number")
            number = (number - 32) * 5 / 9 if factor == "fahrenheit" else number * factor[0] / factor[1]
    elif f.kind == "time":
        moment = value if isinstance(value, datetime) else None
        if moment is None:
            try:
                moment = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
            except ValueError:
                raise ValueError("must be a date and time like 2026-11-08T17:00:00Z") from None
        if moment.tzinfo is None:
            if tz is None:
                raise ValueError("has no time zone: write it with an offset (…Z or …+01:00) or set `timezone` in the mapping")
            moment = moment.replace(tzinfo=ZoneInfo(tz))
        return pd.Timestamp(moment).tz_convert("UTC")
    else:
        raise ValueError(f"unsupported field kind {f.kind}")
    if f.minimum is not None and number < f.minimum or f.maximum is not None and number > f.maximum:
        unit = f" {f.unit}" if f.unit else ""
        raise ValueError(f"out of range {f.minimum:g} to {f.maximum:g}{unit} (after unit conversion: {number:g})")
    return number


def import_file(path: Path, mapping: Mapping, *, known_events: set[str] | None = None,
                known_drivers: dict[str, set[str]] | None = None) -> ImportResult:
    """Validate and convert one file. Never raises for bad data: problems go in the result."""
    path = Path(path)
    ds = mapping.dataset
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    try:
        raw = read_file(path, mapping)
    except ValidationError as exc:
        return ImportResult(ds.name, False, 0, [ImportProblem(None, None, None, str(exc))], None, file_sha256=digest)
    problems: list[ImportProblem] = []
    columns = [str(c) for c in raw.columns]
    absent = [cm.column for cm in mapping.columns if cm.column not in columns]
    for col in absent:
        problems.append(ImportProblem(None, col, None, "column named in the mapping is not in the file"))
    if len(raw) == 0:
        problems.append(ImportProblem(None, None, None, "the file has no data rows"))
    if problems:
        return ImportResult(ds.name, False, len(raw), problems, None, file_sha256=digest)
    raw.columns = columns
    ignored = [c for c in columns if c not in {cm.column for cm in mapping.columns}]
    out: dict[str, list] = {f.name: [] for f in ds.fields}
    for i, record in enumerate(raw.to_dict("records"), start=1):
        for cm in mapping.columns:
            f = ds.field(cm.field)
            value = record[cm.column]
            if _is_missing(value, mapping.missing_values):
                if f.required:
                    problems.append(ImportProblem(i, cm.column, "" if value is None else str(value), "required value is missing"))
                out[f.name].append(None)
                continue
            try:
                out[f.name].append(_convert(value, f, cm, mapping.timezone))
            except ValueError as exc:
                problems.append(ImportProblem(i, cm.column, str(value), f"{f.name} {exc}"))
                out[f.name].append(None)
        for f in ds.fields:
            if f.name not in {cm.field for cm in mapping.columns}:
                out[f.name].append(None)
        if len(problems) >= MAX_REPORTED:
            problems.append(ImportProblem(None, None, None, f"stopped after {MAX_REPORTED} problems"))
            break
    frame = pd.DataFrame(out)
    if len(problems) < MAX_REPORTED:
        problems += _row_checks(frame, ds, mapping, known_events, known_drivers)
    if problems:
        problems.sort(key=lambda p: (p.row is not None, p.row or 0, p.column or ""))
        return ImportResult(ds.name, False, len(raw), problems, None, ignored, digest)
    return ImportResult(ds.name, True, len(raw), [], frame, ignored, digest)


def _row_checks(frame: pd.DataFrame, ds: Dataset, mapping: Mapping, known_events, known_drivers) -> list[ImportProblem]:
    problems = []
    col_of = {cm.field: cm.column for cm in mapping.columns}
    keyed = frame.dropna(subset=list(ds.key))
    dup = keyed[keyed.duplicated(list(ds.key), keep=False)]
    first_row = {}
    for idx, key in zip(dup.index, dup[list(ds.key)].itertuples(index=False, name=None)):
        if key in first_row:
            problems.append(ImportProblem(idx + 1, ", ".join(col_of[k] for k in ds.key), str(key),
                                          f"duplicate key {ds.key}: same as row {first_row[key]}"))
        else:
            first_row[key] = idx + 1
    if ds.name == "laps":
        sums = frame[["s1_s", "s2_s", "s3_s"]].astype(float).sum(axis=1, min_count=3)
        lap = frame["lap_time_s"].astype(float)
        for idx in frame.index[(sums - lap).abs() > 0.05]:
            problems.append(ImportProblem(idx + 1, col_of.get("lap_time_s"), f"{lap[idx]:g}",
                                          f"sector times add up to {sums[idx]:.3f} s, not the lap time"))
    if ds.name == "stints" and "lap_end" in col_of:
        bad = frame.index[frame["lap_end"].notna() & (frame["lap_end"].astype(float) < frame["lap_start"].astype(float))]
        for idx in bad:
            problems.append(ImportProblem(idx + 1, col_of["lap_end"], str(frame.loc[idx, "lap_end"]), "lap_end is before lap_start"))
    if known_events is not None:
        for idx in frame.index[frame["event_id"].notna() & ~frame["event_id"].isin(known_events)]:
            problems.append(ImportProblem(idx + 1, col_of["event_id"], frame.loc[idx, "event_id"],
                                          "event_id is not in the latest snapshot (see `f1sim event list`)"))
    if known_drivers is not None and "driver_id" in frame.columns:
        for idx in frame.index:
            ev, drv = frame.loc[idx, "event_id"], frame.loc[idx, "driver_id"]
            if ev in known_drivers and drv is not None and drv not in known_drivers[ev]:
                problems.append(ImportProblem(idx + 1, col_of["driver_id"], drv, f"driver_id is not in the entry list of {ev}"))
    return sorted(problems, key=lambda p: (p.row or 0, p.column or ""))


# ------------------------------------------------------------------------------------------------
# Storage of accepted imports

def imports_root(data_dir: Path) -> Path:
    return Path(data_dir) / "imports"


def write_error_report(data_dir: Path, source: Path, result: ImportResult) -> Path:
    folder = imports_root(data_dir) / "rejected"
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / f"{utc_now():%Y%m%dT%H%M%SZ}-{Path(source).name}.errors.csv"
    pd.DataFrame([vars(p) for p in result.problems]).to_csv(out, index=False)
    return out


def store_import(data_dir: Path, source: Path, mapping: Mapping, result: ImportResult) -> Path:
    if not result.accepted:
        raise ValidationError("a rejected import cannot be stored")
    root = imports_root(data_dir) / mapping.dataset.name
    for existing in root.glob("*/manifest.json") if root.exists() else []:
        m = json.loads(existing.read_text(encoding="utf-8"))
        if m["file_sha256"] == result.file_sha256 and m["available_from"] == format_utc(mapping.available_from):
            raise ConfigError(f"this file was already imported as {m['import_id']}")
    created = utc_now()
    import_id = f"{created:%Y%m%dT%H%M%SZ}-{mapping.dataset.name}-{result.file_sha256[:8]}"
    folder = root / import_id
    folder.mkdir(parents=True)
    shutil.copy2(source, folder / f"original{Path(source).suffix.lower()}")
    if mapping.path is not None:
        shutil.copy2(mapping.path, folder / "mapping.yaml")
    result.frame.to_parquet(folder / "rows.parquet", index=False)
    manifest = {"import_id": import_id, "dataset": mapping.dataset.name, "imported_at": format_utc(created),
                "source_file": Path(source).name, "file_sha256": result.file_sha256, "rows": result.rows_read,
                "available_from": format_utc(mapping.available_from), "status": mapping.status,
                "origin": "user_supplied", "ignored_columns": result.ignored_columns}
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return folder


def list_imports(data_dir: Path) -> list[dict]:
    root = imports_root(data_dir)
    out = []
    for m in sorted(root.glob("*/*/manifest.json")) if root.exists() else []:
        out.append(json.loads(m.read_text(encoding="utf-8")) | {"_path": str(m.parent)})
    return sorted(out, key=lambda m: m["imported_at"])


def accepted_tables(data_dir: Path) -> dict[str, pd.DataFrame]:
    """All stored imports as `user_<dataset>` frames with provenance columns (read by the snapshot builder)."""
    parts: dict[str, list[pd.DataFrame]] = {}
    for m in list_imports(data_dir):
        frame = pd.read_parquet(Path(m["_path"]) / "rows.parquet")
        ds = DATASETS[m["dataset"]]
        if ds.has_session:
            frame.insert(0, "session_id", frame["event_id"] + ":" + frame["session_code"])
        frame["import_id"] = m["import_id"]
        frame["source"] = f"user:{m['source_file']}"
        frame["retrieved_at"] = m["imported_at"]
        frame["available_from"] = m["available_from"]
        frame["status"] = m["status"]
        frame["snapshot_id"] = None
        parts.setdefault(f"user_{m['dataset']}", []).append(frame)
    return {name: pd.concat(frames, ignore_index=True) for name, frames in parts.items()}
