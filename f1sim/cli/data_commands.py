"""`f1sim event ...` and `f1sim data snapshot/fetch/status` (Stage 2a). Reads go through DataView."""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from f1sim.data.asof import DataView
from f1sim.data.crosswalk import match_events
from f1sim.data.freeze import SOURCES, run_freeze
from f1sim.data.plan import PlannedRequest
from f1sim.data.raw_cache import RawCache
from f1sim.data.snapshot import build_snapshot, latest_snapshot, list_snapshots
from f1sim.data.sources import jolpica, openf1
from f1sim.errors import ConfigError, MissingDataError, SourceError
from f1sim.paths import default_data_dir

COUNT_TABLES = ("entries", "laps", "stints", "pit_stops", "race_control", "weather", "results", "qualifying")


def _data_dir(args: argparse.Namespace) -> Path:
    return Path(args.data_dir) if getattr(args, "data_dir", None) else default_data_dir()


def _season(event_id: str) -> int:
    try:
        return int(event_id.split("-")[0])
    except ValueError:
        raise ConfigError(f"event ids look like 2026-20-interlagos, not {event_id!r}") from None


def _now_view(data_dir: Path, season: int) -> DataView:
    return DataView(latest_snapshot(data_dir, season), datetime.now(timezone.utc))


def cmd_event_list(args: argparse.Namespace) -> int:
    view = _now_view(_data_dir(args), args.season)
    ev = view.table("events").sort_values("round")
    print(f"{args.season} events from snapshot {view.snapshot_id}")
    print(f"{'rnd':>3} {'event_id':<24} {'name':<34} {'race start (UTC)':<17} {'format':<9} {'completed':<9} holdout")
    for r in ev.itertuples(index=False):
        if pd.isna(r.completed):
            done = "not yet" if r.race_start > view.as_of else "unknown"
        else:
            done = "yes" if bool(r.completed) else "no"
        print(f"{r.round:>3} {r.event_id:<24} {r.name:<34} {r.race_start:%Y-%m-%d %H:%M} {r.format:<9} {done:<9} "
              f"{'HOLDOUT' if r.holdout else ''}")
    return 0


def _coverage(view: DataView, event_id: str) -> pd.DataFrame:
    sessions = view.table("sessions", event_id=event_id).sort_values("scheduled_start")
    rows = []
    for s in sessions.itertuples(index=False):
        row = {"session": s.session_code, "scheduled start": f"{s.scheduled_start:%Y-%m-%d %H:%M}",
               "actual end": "" if pd.isna(s.actual_end) else f"{s.actual_end:%H:%M}"}
        for name in COUNT_TABLES:
            row[name] = len(view.table(name, session_id=s.session_id))
        rows.append(row)
    return pd.DataFrame(rows)


def cmd_event_show(args: argparse.Namespace) -> int:
    view = _now_view(_data_dir(args), _season(args.event_id))
    ev = view.table("events", event_id=args.event_id)
    if not len(ev):
        raise ConfigError(f"no event {args.event_id!r} in snapshot {view.snapshot_id} (`f1sim event list` shows them)")
    e = ev.iloc[0]
    print(f"{e.event_id}  {e['name']}  ({e.circuit_name}, {e.locality}, {e.country})")
    print(f"race start {e.race_start:%Y-%m-%d %H:%M} UTC · format {e.format} · holdout {'yes' if e.holdout else 'no'} · "
          f"snapshot {view.snapshot_id}")
    if e.holdout:
        print("holdout race (P-005): it can be forecast (D-069), but no model learns from it")
    if pd.notna(e.lap_length_m):
        print(f"lap {e.lap_length_m:.0f} m · scheduled laps {e.scheduled_laps} (FIA circuit map and RACE-01/02)")
    grids = view.table("grids", event_id=args.event_id)
    for (code, kind), g in grids.groupby(["session_code", "grid_kind"]):
        print(f"grid {code} {kind}: {len(g)} cars ({int(g['pit_lane_start'].sum())} from the pit lane)")
    print(_coverage(view, args.event_id).to_string(index=False))
    return 0


def cmd_data_snapshot(args: argparse.Namespace) -> int:
    snap = build_snapshot(_data_dir(args), args.season, lag_hours=args.lag_hours, progress=print)
    _print_snapshot(snap)
    return 0


def _print_snapshot(snap) -> None:
    m = snap.manifest
    print(f"snapshot     {snap.snapshot_id}\ncontent hash {m['content_hash']}\nraw inputs   {m['raw_inputs']['entries']} "
          f"cached responses (hash {m['raw_inputs']['hash'][:16]}…)\nfolder       {snap.path}")
    print("tables: " + ", ".join(f"{k} {v}" for k, v in m["tables"].items()))


def _event_selector(data_dir: Path, event_id: str):
    season = _season(event_id)
    cache = RawCache(data_dir / "raw")
    cal = [cache.latest("openf1", u) for u in openf1.calendar_urls(season)] + [cache.latest("jolpica", jolpica.calendar_url(season))]
    if any(c is None for c in cal):
        raise MissingDataError("no cached calendars yet; run `f1sim data freeze --dry-run` once")
    meetings, sessions, calendar = (json.loads(cache.read_entry(c).decode()) for c in cal)
    matches = {m.event_id: m for m in match_events(meetings, sessions, jolpica.races(calendar))}
    if event_id not in matches:
        raise ConfigError(f"no event {event_id!r} in the {season} calendar (known: {', '.join(sorted(matches))})")
    m = matches[event_id]
    keys = {f"session_key={s['session_key']}" for s in m.sessions} | {f"meeting_key={m.meeting['meeting_key']}"}
    round_path = f"/{season}/{m.round}/"

    def select(req: PlannedRequest) -> bool:
        if req.source == "openf1":
            return req.url.split("?", 1)[-1] in keys
        return round_path in req.url or req.url.count("/") == jolpica.BASE.count("/") + 2   # season-level lists
    return select


def cmd_data_fetch(args: argparse.Namespace) -> int:
    data_dir, season = _data_dir(args), _season(args.event_id)
    select = _event_selector(data_dir, args.event_id)
    report = run_freeze(data_dir, season, sources=SOURCES, offline=args.offline, min_age_hours=args.min_age_hours,
                        progress=lambda line: print(line, flush=True), select=select, events={args.event_id})
    for r in report.sources.values():
        print(f"{r.source}: {r.entries} entries ({r.downloaded} new, {r.already_cached} already cached, "
              f"{len(r.failures)} failed, {len(r.not_cached)} not cached)")
    if any(r.failures for r in report.sources.values()):
        raise SourceError("some requests failed; run the same command again to resume")
    snap = build_snapshot(data_dir, season, lag_hours=args.lag_hours, progress=print)
    _print_snapshot(snap)
    view = DataView(snap, datetime.now(timezone.utc))
    print(f"\n{args.event_id} coverage in {snap.snapshot_id}:")
    print(_coverage(view, args.event_id).to_string(index=False))
    return 0


def cmd_data_status(args: argparse.Namespace) -> int:
    data_dir = _data_dir(args)
    snaps = list_snapshots(data_dir, args.season)
    if not snaps:
        print(f"no {args.season} snapshots yet (`f1sim data snapshot` builds one from the raw cache)")
        return 0
    print(f"{len(snaps)} snapshot(s) for {args.season}:")
    for s in snaps:
        print(f"  {s.snapshot_id}  created {s.manifest['created']}  content {s.manifest['content_hash'][:12]}")
    view = DataView(snaps[-1], datetime.now(timezone.utc))
    ev = view.table("events").sort_values("round")
    print(f"\ncoverage in the latest snapshot ({view.snapshot_id}):")
    print(f"{'rnd':>3} {'event_id':<24} {'sessions':>8} {'laps':>7} {'results':>7} {'quali':>5}")
    laps, results, quali = view.table("laps"), view.table("results"), view.table("qualifying")
    sessions = view.table("sessions")
    for r in ev.itertuples(index=False):
        prefix = f"{r.event_id}:"
        n_s = int(sessions["session_id"].str.startswith(prefix).sum())
        print(f"{r.round:>3} {r.event_id:<24} {n_s:>8} {int(laps['session_id'].str.startswith(prefix).sum()):>7} "
              f"{int(results['session_id'].str.startswith(prefix).sum()):>7} {int(quali['session_id'].str.startswith(prefix).sum()):>5}")
    return 0


def cmd_data_import(args: argparse.Namespace) -> int:
    from f1sim.data import importer
    from f1sim.errors import ValidationError

    data_dir = _data_dir(args)
    mapping = importer.load_mapping(Path(args.mapping))
    known_events = known_drivers = None
    snaps = list_snapshots(data_dir, args.season)
    if snaps:
        view = DataView(snaps[-1], datetime.now(timezone.utc))
        known_events = set(view.table("events")["event_id"])
        entries = view.table("entries")
        entries = entries.assign(event_id=entries["session_id"].str.rsplit(":", n=1).str[0])
        known_drivers = {ev: set(g["driver_id"]) for ev, g in entries.groupby("event_id")}
        print(f"checking events and drivers against snapshot {view.snapshot_id}")
    else:
        print("no snapshot yet: event and driver ids are checked for form only")
    result = importer.import_file(Path(args.file), mapping, known_events=known_events, known_drivers=known_drivers)
    print(result.report())
    if not result.accepted:
        report = importer.write_error_report(data_dir, Path(args.file), result)
        print(f"full error report: {report}")
        raise ValidationError(f"{args.file} was rejected; nothing was imported", [str(p) for p in result.problems])
    folder = importer.store_import(data_dir, Path(args.file), mapping, result)
    print(f"stored as {folder.name} ({result.rows_read} rows, available from {mapping.available_from.isoformat()})")
    print("run `f1sim data snapshot` to include it in a new snapshot")
    return 0


def cmd_data_imports(args: argparse.Namespace) -> int:
    from f1sim.data import importer

    found = importer.list_imports(_data_dir(args))
    if not found:
        print("no imports yet")
        return 0
    print(f"{'import id':<48} {'rows':>6}  available from        source file")
    for m in found:
        print(f"{m['import_id']:<48} {m['rows']:>6}  {m['available_from']:<21} {m['source_file']}")
    return 0


def cmd_check_regulations(args: argparse.Namespace) -> int:
    """Each rule in the regulation files against the text of every FIA issue in force this season."""
    from f1sim.config.regulation_check import cached_issue_texts, check
    from f1sim.errors import ValidationError

    rows = check(cached_issue_texts(_data_dir(args) / "raw", args.season), args.season)
    rules = sorted({r.rule for r in rows}, key=lambda x: (x[0] == "C", x))
    print(f"{args.season} regulation files checked against {len({(r.section, r.issue) for r in rows})} FIA issues")
    for rule in rules:
        mine = [r for r in rows if r.rule == rule]
        cells = " ".join(f"{r.section}{r.issue:02d}:{'ok' if r.status == 'match' else r.status}"
                         + ("" if r.status == "match" else f"[{r.found or '-'}]") for r in mine)
        print(f"  {rule:<34} {cells}")
    bad = [r for r in rows if r.status in ("MISMATCH", "not found")]
    tracked = [r for r in rows if r.status == "tracked change"]
    print(f"\n{len(rows)} checks: {sum(r.status == 'match' for r in rows)} match, {len(tracked)} tracked change, "
          f"{len(bad)} mismatch or not found, {sum(r.status == 'report only' for r in rows)} report only")
    if bad:
        raise ValidationError("the regulation files disagree with the FIA text", [f"{r.rule} {r.section}{r.issue:02d}: {r.status} ({r.found})" for r in bad])
    return 0


def cmd_data_telemetry(args: argparse.Namespace) -> int:
    """Download OpenF1 car_data for the chosen sessions of completed non-holdout events (Stage 4b)."""
    from f1sim.data.snapshot import holdout_rounds
    from f1sim.data.telemetry import plan, run_telemetry

    data_dir = _data_dir(args)
    snap = latest_snapshot(data_dir, args.season)
    now = datetime.now(timezone.utc)
    ev = DataView(snap, now).table("events")
    holdout = set(ev.loc[ev["holdout"].fillna(False).astype(bool) | ev["round"].isin(holdout_rounds(args.season)),
                         "event_id"])
    codes = tuple(c.strip() for c in args.sessions.split(","))
    requests = plan(DataView(snap, now, exclude_events=holdout), codes)
    rep = run_telemetry(data_dir, requests, offline=args.offline, dry_run=args.dry_run, limit=args.limit)
    r = rep.report
    print(f"telemetry ({rep.mode}): {rep.planned} planned · {r.downloaded} downloaded · {r.already_cached} already cached · "
          f"{r.no_data} no data · {len(r.failures)} failed · {len(r.not_cached)} not cached · {r.seconds:.0f} s")
    if rep.report.listing:
        n = len(rep.report.listing)
        print(f"size: {rep.served_bytes / 1e6:.1f} MB as served, {rep.stored_bytes / 1e6:.1f} MB stored "
              f"({rep.served_bytes / n / 1e6:.2f} and {rep.stored_bytes / n / 1e6:.2f} MB per entry)")
        if args.limit is not None and len(requests) > n:
            print(f"projected for all {len(requests)}: {rep.served_bytes / n * len(requests) / 1e9:.2f} GB served, "
                  f"{rep.stored_bytes / n * len(requests) / 1e9:.2f} GB stored")
    for failure in r.failures[:10]:
        print(f"  failed: {failure}")
    print(f"index {rep.index_path}")
    if (r.failures or r.not_cached) and not args.dry_run:
        raise SourceError(f"{len(r.failures)} failed, {len(r.not_cached)} not cached; rerun to resume")
    return 0


def cmd_data_history(args: argparse.Namespace) -> int:
    """Freeze OpenF1 race_control and pit for the 2023-2025 Grands Prix (Stage 5; D-051)."""
    from f1sim.data.history import run_history

    seasons = tuple(int(s) for s in args.seasons.split(","))
    rep = run_history(_data_dir(args), seasons, offline=args.offline, dry_run=args.dry_run, limit=args.limit)
    r = rep.report
    print(f"history ({rep.mode}): {rep.planned} planned · {r.downloaded} downloaded · {r.already_cached} already cached · "
          f"{r.no_data} no data · {len(r.failures)} failed · {len(r.not_cached)} not cached · {r.seconds:.0f} s")
    n = len([x for x in r.listing if x["kind"] != "calendar"])
    if n:
        print(f"size: {rep.served_bytes / 1e6:.2f} MB as served, {rep.stored_bytes / 1e6:.2f} MB stored "
              f"({rep.served_bytes / n / 1e3:.0f} and {rep.stored_bytes / n / 1e3:.0f} kB per entry)")
    for failure in r.failures[:10]:
        print(f"  failed: {failure}")
    print(f"index {rep.index_path}")
    if (r.failures or r.not_cached) and not args.dry_run:
        raise SourceError(f"{len(r.failures)} failed, {len(r.not_cached)} not cached; rerun to resume")
    return 0


def add_commands(sub, dsub) -> None:
    """Register `event` (on the top-level parser) and the Stage 2a `data` subcommands."""
    event = sub.add_parser("event", help="events from the calendar data (latest snapshot)")
    esub = event.add_subparsers(dest="event_command", required=True)
    p = esub.add_parser("list", help="list a season's events")
    p.add_argument("--season", type=int, default=2026)
    p.add_argument("--data-dir")
    p.set_defaults(func=cmd_event_list)
    p = esub.add_parser("show", help="one event's sessions and data coverage")
    p.add_argument("event_id")
    p.add_argument("--data-dir")
    p.set_defaults(func=cmd_event_show)

    p = dsub.add_parser("snapshot", help="build a dataset snapshot from the raw cache (no network)")
    p.add_argument("--season", type=int, default=2026)
    p.add_argument("--lag-hours", type=float, default=0.0, help="publishing lag added to each session's end")
    p.add_argument("--data-dir")
    p.set_defaults(func=cmd_data_snapshot)
    p = dsub.add_parser("fetch", help="download one event's raw data if needed, then build a snapshot")
    p.add_argument("event_id")
    p.add_argument("--offline", action="store_true")
    p.add_argument("--min-age-hours", type=float, default=24.0)
    p.add_argument("--lag-hours", type=float, default=0.0)
    p.add_argument("--data-dir")
    p.set_defaults(func=cmd_data_fetch)
    p = dsub.add_parser("import", help="import your own CSV, XLSX, JSON or Parquet file through a mapping file")
    p.add_argument("file")
    p.add_argument("--mapping", required=True, help="mapping file (templates/ has one per dataset)")
    p.add_argument("--season", type=int, default=2026, help="season whose snapshot is used for checks")
    p.add_argument("--data-dir")
    p.set_defaults(func=cmd_data_import)
    p = dsub.add_parser("check-regulations", help="check the regulation files against every cached FIA issue")
    p.add_argument("--season", type=int, default=2026)
    p.add_argument("--data-dir")
    p.set_defaults(func=cmd_check_regulations)
    p = dsub.add_parser("telemetry", help="download OpenF1 car telemetry for completed non-holdout events (Stage 4b)")
    p.add_argument("--season", type=int, default=2026)
    p.add_argument("--sessions", default="Q,R", help="session codes (default Q,R)")
    p.add_argument("--limit", type=int, help="only the first N planned requests (to measure size first)")
    p.add_argument("--offline", action="store_true", help="use only the cache; report anything missing")
    p.add_argument("--dry-run", action="store_true", help="show the plan; download nothing")
    p.add_argument("--data-dir")
    p.set_defaults(func=cmd_data_telemetry)
    p = dsub.add_parser("history", help="download OpenF1 race_control and pit for the 2023-2025 Grands Prix (Stage 5)")
    p.add_argument("--seasons", default="2023,2024,2025")
    p.add_argument("--limit", type=int, help="only the first N planned requests (to measure size first)")
    p.add_argument("--offline", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--data-dir")
    p.set_defaults(func=cmd_data_history)
    p = dsub.add_parser("imports", help="list accepted imports")
    p.add_argument("--data-dir")
    p.set_defaults(func=cmd_data_imports)
    p = dsub.add_parser("status", help="snapshots and per-event coverage")
    p.add_argument("--season", type=int, default=2026)
    p.add_argument("--data-dir")
    p.set_defaults(func=cmd_data_status)
