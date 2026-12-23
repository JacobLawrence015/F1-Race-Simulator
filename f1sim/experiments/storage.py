"""Experiment storage (brief section 12; CONTRACTS.md 6.2 and 6.3).

Layout: `<data dir>/experiments/<experiment_id>/` holding `manifest.json`, `inputs.json` (template, all
three parameter layers and the resolved set) and one Parquet file per table. A folder is written as
`<id>.partial` and renamed when complete, so a crash never leaves a half-written experiment that looks
finished. Missing values are stored as nullable NA, never as 0 or -1.
"""
from __future__ import annotations

import json
import os
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from f1sim.errors import ConfigError
from f1sim.models.params import ResolvedParameterSet
from f1sim.paths import default_data_dir  # noqa: F401  (re-exported for callers of this module)

SCHEMA_VERSION = 4
MANIFEST = "manifest.json"
INPUTS = "inputs.json"
_NULLABLE_INT = {("classification", "position"), ("events", "car_index"), ("events", "other_car_index")}

# Columns added after schema 1, each approved by you. Reading an older experiment adds them as missing, never 0.
#   Schema 2 (Stage 4c, 2026-11-13; D-048): laps soc_mj, energy_mode, overtake; attribution energy.
#   Schema 3 (Stage 5a, 2026-11-15; D-050): attribution neutralisation.
_ADDED_IN_2 = {"laps": {"soc_mj": "Float64", "energy_mode": "Int16", "overtake": "boolean"},
               "attribution": {"energy": "Float64", "neutralisation": "Float64"}}

# Schema 4 (Stage 7a, 2026-12-23; D-059): the manifest names the estimation model, and `laps` leaves out four columns
# that follow exactly from the others. `read_table` puts them back, so readers see the same table as before.
SECTORS = ("s1_s", "s2_s", "s3_s")
_LAPS_ORDER = ("sim", "car_index", "lap", "lap_time_s", *SECTORS, "cumulative_time_s", "position", "gap_to_leader_s")


def _derived_laps(laps: pd.DataFrame, params: dict[str, Any]) -> dict[str, pd.Series]:
    """The left-out columns, computed as the engine does: a fixed split of the lap, and the time behind the first car
    to complete that lap. The frame must hold every car of each of its simulations."""
    fraction = ResolvedParameterSet.from_dict(params).get("circuit.sector_fraction").value
    out = {name: laps["lap_time_s"] * float(f) for name, f in zip(SECTORS, fraction)}
    out["gap_to_leader_s"] = laps["cumulative_time_s"] - laps.groupby(["sim", "lap"])["cumulative_time_s"].transform("min")
    return out


def _slim_laps(laps: pd.DataFrame, params: dict[str, Any]) -> pd.DataFrame:
    """Drop the derived columns, but only those that come back exactly, bit for bit."""
    return laps.drop(columns=[name for name, x in _derived_laps(laps, params).items() if np.array_equal(x.to_numpy(), laps[name].to_numpy())])


def _full_laps(laps: pd.DataFrame, params: dict[str, Any]) -> pd.DataFrame:
    laps = laps.assign(**{name: x for name, x in _derived_laps(laps, params).items() if name not in laps.columns})
    return laps[[*_LAPS_ORDER, *(c for c in laps.columns if c not in _LAPS_ORDER)]]


def experiments_root(data_dir: Path) -> Path:
    return Path(data_dir) / "experiments"


def make_experiment_id(created: datetime, name: str, config_hash: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "experiment"
    return f"{created:%Y%m%dT%H%M%SZ}-{slug}-{config_hash[:8]}"


def columns_to_frame(table: str, cols: dict[str, np.ndarray]) -> pd.DataFrame:
    frame = pd.DataFrame(cols)
    for col in frame.columns:
        if (table, col) in (("laps", "soc_mj"),):
            frame[col] = frame[col].astype("Float64")                     # NaN -> <NA>: missing, not a number
        elif (table, col) in _NULLABLE_INT:
            values = frame[col]
            if values.dtype == object:
                frame[col] = pd.array(list(values), dtype="Int16")
            else:
                frame[col] = values.round().astype("Int16")  # NaN -> <NA>
        elif frame[col].dtype == object:
            frame[col] = frame[col].astype("string")
    return frame


def new_partial(root: Path, record_id: str) -> Path:
    """An empty `<id>.partial` folder under `root`; `finalize` completes it."""
    root.mkdir(parents=True, exist_ok=True)
    final, partial = root / record_id, root / f"{record_id}.partial"
    if final.exists():
        raise ConfigError(f"{record_id} already exists at {final}")
    if partial.exists():
        shutil.rmtree(partial)
    partial.mkdir()
    return partial


def write_tables(root: Path, experiment_id: str, inputs: dict[str, Any], frames: dict[str, pd.DataFrame]) -> Path:
    """Write inputs and tables into `<id>.partial`; return that folder. `finalize` completes it."""
    partial = new_partial(root, experiment_id)
    (partial / INPUTS).write_text(json.dumps(inputs, indent=1, ensure_ascii=False), encoding="utf-8")
    for name, frame in frames.items():
        if name == "laps":
            frame = _slim_laps(frame, inputs["params"])
        frame.to_parquet(partial / f"{name}.parquet", engine="pyarrow", index=False)
    return partial


def finalize(partial: Path, manifest: dict[str, Any]) -> Path:
    (partial / MANIFEST).write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    final = partial.with_name(partial.name.removesuffix(".partial"))
    partial.rename(final)
    return final


def _exp_dir(path: Path) -> Path:
    path = Path(path)
    return path.parent if path.name == MANIFEST else path


def read_manifest(path: Path) -> dict[str, Any]:
    file = _exp_dir(path) / MANIFEST
    if not file.exists():
        raise ConfigError(f"no manifest at {file}")
    return json.loads(file.read_text(encoding="utf-8"))


def read_inputs(path: Path) -> dict[str, Any]:
    file = _exp_dir(path) / INPUTS
    if not file.exists():
        raise ConfigError(f"no inputs file at {file}")
    return json.loads(file.read_text(encoding="utf-8"))


def read_table(path: Path, name: str, *, sim: int | None = None) -> pd.DataFrame:
    """One table; with `sim`, only that simulation's rows (read without loading the rest)."""
    file = _exp_dir(path) / f"{name}.parquet"
    if not file.exists():
        raise ConfigError(f"experiment has no table {name!r} ({file})")
    frame = pd.read_parquet(file, engine="pyarrow", filters=None if sim is None else [("sim", "==", sim)])
    for col, dtype in _ADDED_IN_2.get(name, {}).items():
        if col not in frame.columns:                       # a schema 1 experiment: the column is missing, not 0
            frame[col] = pd.Series(pd.NA, index=frame.index, dtype=dtype)
    if name == "laps" and not {*SECTORS, "gap_to_leader_s"} <= set(frame.columns):
        frame = _full_laps(frame, read_inputs(path)["params"])
    return frame


def list_folders(root: Path) -> list[dict[str, Any]]:
    """The manifests of the finished records under `root`, oldest first, each with its folder as `_path`."""
    if not root.is_dir():
        return []
    found = []
    for folder in sorted(root.iterdir()):
        if folder.is_dir() and (folder / MANIFEST).exists():
            manifest = read_manifest(folder)
            manifest["_path"] = str(folder)
            found.append(manifest)
    return sorted(found, key=lambda m: m.get("created", ""))


def list_experiments(data_dir: Path) -> list[dict[str, Any]]:
    return list_folders(experiments_root(data_dir))


def find_folder(root: Path, ref: str, what: str, id_key: str) -> Path:
    """A record's folder from a path, an exact id, or a unique id prefix."""
    as_path = Path(ref)
    if (as_path / MANIFEST).exists() or (as_path.name == MANIFEST and as_path.exists()):
        return _exp_dir(as_path)
    exact = root / ref
    if ref and (exact / MANIFEST).exists():
        return exact
    matches = [m for m in list_folders(root) if str(m.get(id_key, "")).startswith(ref)]
    if len(matches) == 1:
        return Path(matches[0]["_path"])
    if not matches:
        raise ConfigError(f"no {what} matches {ref!r} under {root}")
    raise ConfigError(f"{len(matches)} {what}s match {ref!r}; give more of the id")


def find_experiment(data_dir: Path, ref: str) -> Path:
    return find_folder(experiments_root(data_dir), ref, "experiment", "experiment_id")
