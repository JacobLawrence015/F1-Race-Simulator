"""Raw download cache (brief 7.7; P-006).

Every response is kept exactly as it was received, so all processing can be redone from it offline.
One file per URL: the body gzip-compressed (`.json.gz`) plus a sidecar (`.meta.json`) with the URL,
retrieval time, HTTP status, size and the SHA-256 of the uncompressed body. Both are written to a
temporary name and then renamed, so an interrupted download never leaves a half-written entry; a rerun
simply resumes. Reading an entry re-checks its hash. Entries are never overwritten.

Layout: `<data dir>/raw/<source>/<URL path>/<sorted query>.json.gz`, for example
`raw/openf1/v1/laps/session_key=11412.json.gz`. The directory is git-ignored: raw data is never
redistributed (R-16).
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator
from urllib.parse import parse_qsl, quote, urlsplit

from f1sim.errors import ConfigError, ValidationError
from f1sim.models.params import format_utc

SAFE = "-._=&,"   # characters kept in file names; everything else is percent-encoded (injective, Windows-safe)


@dataclass(frozen=True)
class Response:
    status: int
    headers: dict[str, str]
    body: bytes


@dataclass(frozen=True)
class CacheEntry:
    source: str
    url: str
    retrieved_at: str
    http_status: int
    bytes: int
    sha256: str
    path: Path

    @property
    def has_data(self) -> bool:
        return self.http_status == 200


def canonical_url(url: str) -> str:
    """The URL with its query parameters sorted, so the same request always maps to the same entry."""
    parts = urlsplit(url)
    query = "&".join(f"{k}={v}" for k, v in sorted(parse_qsl(parts.query, keep_blank_values=True)))
    return f"{parts.scheme}://{parts.netloc}{parts.path}" + (f"?{query}" if query else "")


def _segment(text: str) -> str:
    # quote() also encodes "%" itself, so distinct texts always give distinct names.
    return quote(text, safe=SAFE) or "_"


class RawCache:
    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    def path_for(self, source: str, url: str) -> Path:
        if not source.isidentifier():
            raise ConfigError(f"bad source name {source!r}")
        parts = urlsplit(canonical_url(url))
        segments = [_segment(s) for s in parts.path.strip("/").split("/") if s]
        name = _segment(parts.query) if parts.query else "_"
        return self.root / source / Path(*segments) / f"{name}.json.gz"

    @staticmethod
    def _meta_path(body_path: Path) -> Path:
        return body_path.with_name(body_path.name.removesuffix(".json.gz") + ".meta.json")

    def has(self, source: str, url: str) -> bool:
        body = self.path_for(source, url)
        return body.exists() and self._meta_path(body).exists()

    @staticmethod
    def _versioned(body_path: Path, retrieved_at: datetime) -> Path:
        stem = body_path.name.removesuffix(".json.gz")
        # Fixed width with microseconds, so names sort in time order and two retrievals never collide.
        return body_path.with_name(f"{stem}@{retrieved_at.astimezone(timezone.utc):%Y%m%dT%H%M%S%fZ}.json.gz")

    def put(self, source: str, url: str, response: Response, retrieved_at: datetime,
            *, versioned: bool = False) -> CacheEntry:
        """Store a response. `versioned` keeps every retrieval (used for calendars, which change over a
        season); otherwise an entry exists once and is never overwritten."""
        body_path = self.path_for(source, url)
        if versioned:
            body_path = self._versioned(body_path, retrieved_at)
        meta_path = self._meta_path(body_path)
        if body_path.exists() and meta_path.exists():
            raise ConfigError(f"raw entry already exists and is never overwritten: {body_path}")
        body_path.parent.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256(response.body).hexdigest()
        limits = {k: v for k, v in response.headers.items() if "ratelimit" in k.lower() or k.lower() == "retry-after"}
        meta = {
            "source": source, "url": canonical_url(url), "retrieved_at": format_utc(retrieved_at),
            "http_status": response.status, "content_type": response.headers.get("Content-Type"),
            "bytes": len(response.body), "sha256": digest, "encoding": "gzip", "rate_limit_headers": limits,
        }
        tmp_body = body_path.with_name(body_path.name + ".tmp")
        tmp_meta = meta_path.with_name(meta_path.name + ".tmp")
        with gzip.open(tmp_body, "wb", compresslevel=6) as fh:
            fh.write(response.body)
        tmp_meta.write_text(json.dumps(meta, indent=1), encoding="utf-8")
        os.replace(tmp_body, body_path)
        os.replace(tmp_meta, meta_path)  # the sidecar lands last: an entry counts only once both exist
        return self._entry(meta, body_path)

    def _entry(self, meta: dict, path: Path) -> CacheEntry:
        return CacheEntry(meta["source"], meta["url"], meta["retrieved_at"], int(meta["http_status"]),
                          int(meta["bytes"]), meta["sha256"], path)

    def meta(self, source: str, url: str) -> CacheEntry:
        body_path = self.path_for(source, url)
        meta_path = self._meta_path(body_path)
        if not meta_path.exists():
            raise ConfigError(f"no cached entry for {url}")
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if meta["url"] != canonical_url(url):
            raise ValidationError(f"cache path collision: {meta_path} holds {meta['url']}, not {url}")
        return self._entry(meta, body_path)

    def latest(self, source: str, url: str) -> CacheEntry | None:
        """The newest versioned retrieval of `url`, or None."""
        stem = self.path_for(source, url).name.removesuffix(".json.gz")
        folder = self.path_for(source, url).parent
        metas = sorted(folder.glob(f"{stem}@*.meta.json")) if folder.exists() else []
        for meta_path in reversed(metas):  # timestamps sort as text
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if meta["url"] == canonical_url(url):
                return self._entry(meta, meta_path.with_name(meta_path.name.removesuffix(".meta.json") + ".json.gz"))
        return None

    def newest(self, source: str, url: str) -> CacheEntry | None:
        """The newest copy of `url`: its latest dated version, otherwise the plain entry, or None."""
        return self.latest(source, url) or (self.meta(source, url) if self.has(source, url) else None)

    def read_entry(self, entry: CacheEntry) -> bytes:
        """The cached body, after checking its size and SHA-256 against the sidecar."""
        with gzip.open(entry.path, "rb") as fh:
            body = fh.read()
        if len(body) != entry.bytes or hashlib.sha256(body).hexdigest() != entry.sha256:
            raise ValidationError(f"cached body does not match its recorded hash: {entry.path}")
        return body

    def read(self, source: str, url: str) -> tuple[bytes, CacheEntry]:
        entry = self.meta(source, url)
        return self.read_entry(entry), entry

    def read_json(self, source: str, url: str) -> object:
        body, _ = self.read(source, url)
        return json.loads(body.decode("utf-8"))

    def entries(self, source: str | None = None) -> Iterator[CacheEntry]:
        base = self.root / source if source else self.root
        if not base.exists():
            return
        for meta_path in sorted(base.rglob("*.meta.json")):
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            yield self._entry(meta, meta_path.with_name(meta_path.name.removesuffix(".meta.json") + ".json.gz"))

    def verify(self, source: str | None = None) -> tuple[int, list[str]]:
        """Re-hash every entry. Returns (entries checked, problems)."""
        problems, checked = [], 0
        for entry in self.entries(source):
            checked += 1
            try:
                self.read_entry(entry)
            except (ValidationError, OSError, EOFError) as exc:
                problems.append(f"{entry.path}: {exc}")
        for tmp in (self.root / source if source else self.root).rglob("*.tmp") if self.root.exists() else []:
            problems.append(f"leftover partial file (an interrupted write; safe to delete): {tmp}")
        return checked, problems


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)
