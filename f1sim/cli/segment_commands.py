"""`f1sim segments build/explain` (Stage 4b). Reads go through DataView, holdout excluded."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path

from f1sim.data.asof import DataView
from f1sim.data.snapshot import latest_snapshot
from f1sim.errors import ConfigError, MissingDataError
from f1sim.paths import default_data_dir


def _view(args: argparse.Namespace) -> DataView:
    from f1sim.validation.backtest import holdout_event_ids

    data_dir = Path(args.data_dir) if args.data_dir else default_data_dir()
    season = int(args.event_id.split("-")[0])
    snap = latest_snapshot(data_dir, season)
    now = datetime.now(timezone.utc)
    hold = holdout_event_ids(snap, now)
    if args.event_id in hold:
        raise ConfigError(f"{args.event_id} is in the frozen holdout (D-037): it was held back to test the finished model and cannot be chosen")
    return DataView(snap, now, exclude_events=hold)


def _circuit(view: DataView, event_id: str):
    """(event row, lap length, sector ends or None when the FIA map gives no sector lengths)."""
    import pandas as pd

    ev = view.table("events", event_id=event_id)
    if not len(ev):
        raise ConfigError(f"unknown event {event_id}")
    ev = ev.iloc[0]
    if pd.isna(ev["lap_length_m"]):
        raise MissingDataError(f"{event_id}: no lap length (FIA circuit map not read)")
    L = float(ev["lap_length_m"])
    c = view.table("circuits", event_id=event_id)
    if len(c) and pd.notna(c.iloc[0]["sector1_m"]) and pd.notna(c.iloc[0]["sector2_m"]):
        c = c.iloc[0]
        return ev, L, (float(c["sector1_m"]), float(c["sector1_m"] + c["sector2_m"]), L)
    return ev, L, None


def build_segmentation(view: DataView, event_id: str, traces=None):
    """Segment the circuit from the event's fast qualifying laps. Returns (segmentation, season, note)."""
    from f1sim.estimation.profiles import event_traces
    from f1sim.estimation.segments import sector_ends_from_timing, segment_circuit

    ev, L, ends = _circuit(view, event_id)
    traces = traces or event_traces(view, event_id, L, race=False)
    fastest = sorted((tr for v in traces.quali.values() for tr in v), key=lambda tr: tr.lap_time_s)[:20]
    note = ""
    if ends is None:
        import pandas as pd

        laps = view.table("laps", session_id=f"{event_id}:Q")
        times = {(r.driver_id, int(r.lap_number)): (float(r.s1_s), float(r.s2_s))
                 for r in laps.itertuples(index=False) if pd.notna(r.s1_s) and pd.notna(r.s2_s)}
        ends = sector_ends_from_timing(fastest, times, L)
        if ends is None:
            raise MissingDataError(f"{event_id}: no sector lengths in the FIA map and too few timed sectors")
        note = f"sector ends from timed sectors (no lengths in the FIA map): {ends[0]:.0f} m, {ends[1]:.0f} m"
    seg = segment_circuit(fastest, circuit_id=str(ev["circuit_id"]), event_id=event_id, session_id=f"{event_id}:Q",
                          lap_length_m=L, sector_ends_m=ends)
    return seg, int(ev["season"]), note


def cmd_segments_build(args: argparse.Namespace) -> int:
    from f1sim.estimation import segments as sg

    view = _view(args)
    ev, _, _ = _circuit(view, args.event_id)
    if args.check:
        seg = sg.load(int(ev["season"]), str(ev["circuit_id"]))
        print(f"{sg.circuit_path(int(ev['season']), seg.circuit_id)}: valid, {len(seg.segments)} segments, version {seg.version}")
        return 0
    seg, season, note = build_segmentation(view, args.event_id)
    path = sg.save(seg, season)
    counts = {k: sum(1 for s in seg.segments if s.kind == k) for k in sg.KINDS}
    print(f"wrote {path}: {len(seg.segments)} segments " + ", ".join(f"{n} {k}" for k, n in counts.items())
          + f"; main straights {', '.join(f'{s.length_m:.0f} m' for s in seg.main_straights())}")
    if note:
        print(f"note: {note}")
    return 0


def _traces_and_segments(args: argparse.Namespace, view: DataView, *, race: bool = True):
    from f1sim.estimation import segments as sg
    from f1sim.estimation.profiles import event_traces

    ev, L, _ = _circuit(view, args.event_id)
    traces = event_traces(view, args.event_id, L, race=race)
    try:
        seg = sg.load(int(ev["season"]), str(ev["circuit_id"]))
        if seg.event_id != args.event_id:
            print(f"note: segment file was built from {seg.event_id}")
    except MissingDataError:
        seg, _, note = build_segmentation(view, args.event_id, traces)
        print(f"note: no segment file for {seg.circuit_id}; segmented now (not saved; `f1sim segments build` saves it)"
              + (f"; {note}" if note else ""))
    return ev, traces, seg


def cmd_segments_map(args: argparse.Namespace) -> int:
    from f1sim.estimation.explain import compare_segments
    from f1sim.reporting import charts
    from f1sim.reporting.style import IMAGE_FORMATS, save

    out = Path(args.out) if args.out else (Path(args.data_dir) if args.data_dir else default_data_dir()) / "exports" / "segments" / \
        f"{args.event_id}-{args.team}-{args.session}.png"
    if out.suffix.lower().lstrip(".") not in IMAGE_FORMATS:
        raise ConfigError(f"--out names a {' or '.join(IMAGE_FORMATS)} file, not {out.name!r}")
    view, race = _view(args), args.session == "race"
    ev, traces, seg = _traces_and_segments(args, view, race=race)
    entries = view.table("entries", session_id=f"{args.event_id}:{'R' if race else 'Q'}")
    c = compare_segments(args.session, traces.race if race else traces.quali, seg, dict(zip(entries["driver_id"], entries["team_id"])),
                         args.team, args.against)
    names = {str(k): str(v) for k, v in entries.dropna(subset=["openf1_team_name"]).set_index("team_id")["openf1_team_name"].items()}
    title = f"{ev['name']} {ev['season']}, {args.session}"
    header = [f"- **Event:** {ev['name']} (`{args.event_id}`)", f"- **Data snapshot:** `{view.snapshot_id}` and the frozen OpenF1 telemetry",
              f"- **Segments:** {len(seg.segments)}, from the median trace of {seg.laps_used} fast qualifying laps (D-047)",
              "- **Intervals:** 95%, from 500 bootstrap resamples of laps within each driver", "- **Not simulated:** measured from the cars' telemetry"]
    print(f"wrote {save(charts.segment_map(c, names, title, header), out, title, header)}")
    if args.table:
        Path(args.table).parent.mkdir(parents=True, exist_ok=True)
        c.table().assign(team=c.team, rival=c.rival, session=c.session).to_csv(args.table, index=False, encoding="utf-8", lineterminator="\n")
        print(f"wrote {args.table}")
    return 0


def cmd_segments_explain(args: argparse.Namespace) -> int:
    from f1sim.estimation.explain import explain

    view = _view(args)
    _, traces, seg = _traces_and_segments(args, view)
    text = explain(view, args.event_id, args.team, seg, traces)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {args.out}")
    else:
        print(text)
    return 0


def _season_view(args: argparse.Namespace):
    from f1sim.validation.backtest import holdout_event_ids

    data_dir = Path(args.data_dir) if args.data_dir else default_data_dir()
    snap = latest_snapshot(data_dir, args.season)
    now = datetime.now(timezone.utc)
    hold = holdout_event_ids(snap, now)
    return DataView(snap, now, exclude_events=hold), hold


def _write(text: str, out: str | None) -> None:
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {out}")
    else:
        print(text)


def cmd_profiles_drivers(args: argparse.Namespace) -> int:
    from f1sim.estimation.season_profiles import driver_table, load_season, render_drivers

    view, hold = _season_view(args)
    season = load_season(view, hold)
    _write(render_drivers(driver_table(season), season), args.out)
    return 0


def cmd_profiles_team(args: argparse.Namespace) -> int:
    from f1sim.estimation.season_profiles import driver_table, load_season, render_team, team_event_rows

    view, hold = _season_view(args)
    season = load_season(view, hold)
    events = team_event_rows(season, args.team, progress=print)
    _write(render_team(args.team, season, events, driver_table(season)), args.out)
    return 0


def add_commands(sub) -> None:
    prof = sub.add_parser("profiles", help="driver traits and a team's performance profile over the season (Stage 4c)")
    psub = prof.add_subparsers(dest="profiles_command", required=True)
    p = psub.add_parser("drivers", help="every driver's traits from the completed non-holdout races")
    p.add_argument("--season", type=int, default=2026)
    p.add_argument("--out")
    p.add_argument("--data-dir")
    p.set_defaults(func=cmd_profiles_drivers)
    p = psub.add_parser("team", help="a team's effective performance profile (segment types, speeds, energy, tyres)")
    p.add_argument("team")
    p.add_argument("--season", type=int, default=2026)
    p.add_argument("--out")
    p.add_argument("--data-dir")
    p.set_defaults(func=cmd_profiles_team)

    seg = sub.add_parser("segments", help="circuit segmentation and segment-level team explanations (Stage 4b)")
    ssub = seg.add_subparsers(dest="segments_command", required=True)
    p = ssub.add_parser("build", help="segment a circuit from the event's qualifying telemetry and save the file")
    p.add_argument("event_id")
    p.add_argument("--check", action="store_true", help="only validate the existing circuit file")
    p.add_argument("--data-dir")
    p.set_defaults(func=cmd_segments_build)
    p = ssub.add_parser("explain", help="where a team gained and lost time at an event, segment by segment")
    p.add_argument("event_id")
    p.add_argument("--team", default="ferrari")
    p.add_argument("--out", help="write the Markdown report here instead of printing it")
    p.add_argument("--data-dir")
    p.set_defaults(func=cmd_segments_explain)
    p = ssub.add_parser("map", help="a graph of where on the lap a team gains and loses against another, from telemetry")
    p.add_argument("event_id")
    p.add_argument("--team", default="ferrari")
    p.add_argument("--against", metavar="TEAM", help="default: the fastest other team of the session")
    p.add_argument("--session", choices=("race", "qualifying"), default="race")
    p.add_argument("--out", help="the PNG or SVG file (default <data>/exports/segments/<event>-<team>-<session>.png)")
    p.add_argument("--table", metavar="FILE", help="also write the numbers to this CSV file")
    p.add_argument("--data-dir")
    p.set_defaults(func=cmd_segments_map)
