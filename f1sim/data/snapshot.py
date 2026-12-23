"""Dataset snapshots (brief 7.2, 7.7; CONTRACTS.md 3).

A snapshot is the processed tables of one season, built from the raw cache alone (no network), with a
manifest naming every raw entry it read. Snapshots are season-wide so that estimating race k can use
earlier races; `DataView(as_of)` makes the cut in time (D-027). They are written once and never edited.

Layout: `<data dir>/processed/snapshots/<season>/<snapshot_id>/` with `manifest.json` and one Parquet
file per table. `snapshot_id` = `<season>@<UTC build time>-<first 8 of content hash>`. The content hash
covers every table's contents, so rebuilding from the same raw cache gives the same hash.

Only this module and `data.asof` read these files (a test checks it).
"""
from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from f1sim.data import importer, normalise, schema
from f1sim.data.raw_cache import RawCache, utc_now
from f1sim.errors import MissingDataError
from f1sim.models.params import format_utc
from f1sim.paths import code_version

SCHEMA_VERSION = 1
HOLDOUT_FILE = Path(__file__).resolve().parent.parent / "config" / "holdout.yaml"


def snapshots_root(data_dir: Path, season: int) -> Path:
    return Path(data_dir) / "processed" / "snapshots" / str(season)


def holdout_rounds(season: int) -> set[int]:
    raw = yaml.safe_load(HOLDOUT_FILE.read_text(encoding="utf-8"))
    return set(raw["rounds"]) if int(raw["season"]) == season else set()


def holdout_opened(season: int) -> bool:
    """Whether the commands may forecast the season's holdout races (D-069)."""
    raw = yaml.safe_load(HOLDOUT_FILE.read_text(encoding="utf-8"))
    return int(raw["season"]) == season and bool(raw.get("opened"))


def _content_hash(frames: dict[str, pd.DataFrame]) -> str:
    h = hashlib.sha256()
    for name in sorted(frames):
        frame = frames[name].drop(columns=["snapshot_id"], errors="ignore")
        h.update(name.encode())
        h.update(",".join(frame.columns).encode())
        h.update(pd.util.hash_pandas_object(frame, index=False).to_numpy().tobytes())
    return h.hexdigest()


@dataclass
class Snapshot:
    path: Path
    manifest: dict[str, Any]
    _cache: dict[str, pd.DataFrame] = field(default_factory=dict, repr=False)
    _events: dict[str, pd.Series | None] = field(default_factory=dict, repr=False)      # each table's event per row (event_of)

    @property
    def snapshot_id(self) -> str:
        return self.manifest["snapshot_id"]

    def _load(self, name: str) -> pd.DataFrame:
        """Read one table. Called by DataView; other modules go through DataView."""
        if name not in self.manifest["tables"]:
            raise MissingDataError(f"snapshot {self.snapshot_id} has no table {name!r}")
        if name not in self._cache:
            self._cache[name] = pd.read_parquet(self.path / f"{name}.parquet", engine="pyarrow")
        return self._cache[name]

    def _event_of(self, name: str) -> pd.Series | None:
        """The event id of each row of a table, worked out once (a table is read many times and never changed), or None if it
        has no event."""
        if name not in self._events:
            frame = self._load(name)
            if "event_id" in frame.columns:
                self._events[name] = frame["event_id"]
            else:
                self._events[name] = frame["session_id"].str.rsplit(":", n=1).str[0] if "session_id" in frame.columns else None
        return self._events[name]

    def audit(self, name: str) -> pd.DataFrame:
        """The bookkeeping tables (crosswalk, discrepancies, issues). Not for estimation or backtests."""
        if name not in schema.META_TABLES:
            raise MissingDataError(f"{name!r} is not an audit table; read data tables through DataView")
        return self._load(name)


def open_snapshot(path: Path) -> Snapshot:
    return Snapshot(Path(path), json.loads((Path(path) / "manifest.json").read_text(encoding="utf-8")))


def list_snapshots(data_dir: Path, season: int) -> list[Snapshot]:
    root = snapshots_root(data_dir, season)
    if not root.is_dir():
        return []
    found = [open_snapshot(p) for p in root.iterdir() if (p / "manifest.json").exists()]
    return sorted(found, key=lambda s: s.manifest["created"])


def latest_snapshot(data_dir: Path, season: int) -> Snapshot:
    found = list_snapshots(data_dir, season)
    if not found:
        raise MissingDataError(f"no {season} snapshot under {snapshots_root(data_dir, season)}; "
                               "run `f1sim data snapshot` (or `f1sim data fetch <event_id>`) first")
    return found[-1]


def snapshot_by_id(data_dir: Path, snapshot_id: str) -> Snapshot:
    """A particular snapshot, for repeating work that names it."""
    path = snapshots_root(data_dir, int(snapshot_id.split("@")[0])) / snapshot_id
    if not (path / "manifest.json").exists():
        raise MissingDataError(f"snapshot {snapshot_id} is not at {path}")
    return open_snapshot(path)


def build_snapshot(data_dir: Path, season: int, *, lag_hours: float = 0.0, raw_root: Path | None = None,
                   progress=lambda line: None) -> Snapshot:
    """Build and store a snapshot from the raw cache (`<data_dir>/raw` unless `raw_root` is given).
    Raises ValidationError or CrosswalkError on bad data."""
    cache = RawCache(Path(raw_root) if raw_root is not None else Path(data_dir) / "raw")
    progress("reading the raw cache and building tables ...")
    built = normalise.build_tables(cache, season, holdout_rounds(season), lag_hours=lag_hours)
    for name, frame in importer.accepted_tables(data_dir).items():
        season_rows = frame[frame["event_id"].str.startswith(f"{season}-")]
        if len(season_rows):
            built.tables[name].append(season_rows)
    frames: dict[str, pd.DataFrame] = {}
    for name in schema.TABLES:
        parts = [f for f in built.tables.get(name, []) if len(f)]
        frame = pd.concat(parts, ignore_index=True) if parts else schema.empty(name)
        frame = schema.conform(name, frame)
        schema.validate(name, frame)
        frames[name] = frame.sort_values(list(schema.TABLES[name].key), kind="stable").reset_index(drop=True)
    for name, rows in (("crosswalk", built.crosswalk), ("discrepancies", built.discrepancies), ("issues", built.issues)):
        frame = pd.DataFrame(rows) if rows else schema.empty(name)
        frames[name] = schema.conform(name, frame)
    digest = _content_hash(frames)
    created = utc_now()
    snapshot_id = f"{season}@{created:%Y%m%dT%H%M%SZ}-{digest[:8]}"
    for name in schema.TABLES:
        frames[name]["snapshot_id"] = pd.Series(snapshot_id, index=frames[name].index, dtype="string")
    root = snapshots_root(data_dir, season)
    final, partial = root / snapshot_id, root / f"{snapshot_id}.partial"
    if partial.exists():
        shutil.rmtree(partial)
    partial.mkdir(parents=True)
    for name, frame in frames.items():
        frame.to_parquet(partial / f"{name}.parquet", engine="pyarrow", index=False)
    commit, dirty = code_version()
    raw_lines = sorted(f"{k} {v}" for k, v in built.raw_used.items())
    manifest = {
        "schema_version": SCHEMA_VERSION, "snapshot_id": snapshot_id, "season": season,
        "created": format_utc(created), "content_hash": digest, "publishing_lag_hours": lag_hours,
        "holdout_rounds": sorted(holdout_rounds(season)),
        "raw_inputs": {"entries": len(raw_lines),
                       "hash": hashlib.sha256("\n".join(raw_lines).encode()).hexdigest()},
        "code_version": commit, "code_dirty": dirty,
        "tables": {name: int(len(frame)) for name, frame in frames.items()},
    }
    (partial / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (partial / "raw_inputs.txt").write_text("\n".join(raw_lines) + "\n", encoding="utf-8")
    partial.rename(final)
    return open_snapshot(final)
