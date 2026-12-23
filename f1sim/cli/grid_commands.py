"""`f1sim grid show`, and the `--grid` option of the commands that simulate (brief 7.4 and 13; DECISIONS.md D-068).

A forecast starts from the official grid. `--grid` replaces the starting order and nothing else: the cars keep the pace,
plans and risks the model gave them. The experiment records the order and its kind."""
from __future__ import annotations

import argparse
import dataclasses

import pandas as pd

from f1sim.data.grid import moved, start_order
from f1sim.errors import ConfigError, MissingDataError
from f1sim.models.template import RaceTemplate

HELP = ("the starting order: official (the default), computed (from qualifying and the penalties), user (the grid you imported) "
        "or moves such as LEC=1,HAM=5; the other cars keep their order")


def _rows(view, event_id: str, kind: str) -> pd.DataFrame:
    """One kind of race grid as known to `view`; of several imports, the newest."""
    if kind != "user":
        g = view.table("grids", event_id=event_id)
        return g[(g["session_code"] == "R") & (g["grid_kind"] == kind)]
    g = view.table("user_grid", event_id=event_id)
    return g[g["import_id"] == g.sort_values("retrieved_at")["import_id"].iloc[-1]] if len(g) else g


def _qualifying(view, event_id: str) -> dict[str, int]:
    q = view.table("qualifying", event_id=event_id)
    q = q[(q["session_id"] == f"{event_id}:Q") & q["position"].notna()]
    return {d: int(p) for d, p in zip(q["driver_id"], q["position"])}


def _car(template: RaceTemplate, name: str) -> str:
    """The car of a driver code (LEC) or driver id (leclerc)."""
    hits = [e.car_id for e in template.entries if name.lower() in (e.driver_code.lower(), e.driver_id.lower(), e.car_id.lower())]
    if len(hits) != 1:
        raise ConfigError(f"--grid: {name!r} is not a starter of {template.event_id}")
    return hits[0]


def apply_grid(template: RaceTemplate, text: str | None, view) -> RaceTemplate:
    """`template` with the starting order `text` asks for. `view` is the race-start view, or None for the demo."""
    if text is None or text == "official":
        return template
    if text not in ("computed", "user"):
        moves: dict[str, int] = {}
        for part in text.split(","):
            name, _, slot = (x.strip() for x in part.partition("="))
            if not name or not slot.isdigit():
                raise ConfigError(f"--grid: expected official, computed, user or moves such as LEC=1,HAM=5, got {text!r}")
            car = _car(template, name)
            if car in moves:
                raise ConfigError(f"--grid moves {name} twice")
            moves[car] = int(slot)
        return dataclasses.replace(template, grid=moved(template.grid, moves), grid_kind="user")
    if view is None:
        raise ConfigError(f"--grid {text} needs --event; the demo takes moves such as LEC=1")
    rows = _rows(view, template.event_id, text)
    if not len(rows):
        raise MissingDataError(f"{template.event_id}: no {text} grid known before the race" + (
            ". Import one with `f1sim data import` (templates/grid.csv), build a snapshot, and check that its available_from is "
            "before the race start" if text == "user" else ""))
    car = {e.driver_id: e.car_id for e in template.entries}
    order = start_order(rows, _qualifying(view, template.event_id))
    if missing := sorted(set(car) - set(order)):
        raise ConfigError(f"the {text} grid leaves out {', '.join(missing)}: it must place every starter")
    if text == "user" and (extra := sorted(set(order) - set(car))):
        raise ConfigError(f"the user grid names {', '.join(extra)}, not a starter of {template.event_id}")
    return dataclasses.replace(template, grid=tuple(car[d] for d in order if d in car), grid_kind=text)


def cmd_grid_show(args: argparse.Namespace) -> int:
    from f1sim.cli.data_commands import _data_dir, _now_view, _season
    from f1sim.data.asof import DataView

    now = _now_view(_data_dir(args), _season(args.event))
    ev = now.table("events", event_id=args.event)
    if not len(ev):
        raise ConfigError(f"no event {args.event!r} (`f1sim event list` shows them)")
    view = DataView(now.snapshot, ev["race_start"].iloc[0].to_pydatetime())                 # what was known at the start
    known = {k: _rows(view, args.event, k) for k in ("official", "computed", "user")}
    known = {k: g for k, g in known.items() if len(g)}
    if not known:
        raise MissingDataError(f"{args.event}: no starting grid in snapshot {view.snapshot_id}")
    qpos = _qualifying(view, args.event)
    order = {k: start_order(g, qpos) for k, g in known.items()}
    lane = {k: set(g.loc[g["pit_lane_start"].fillna(False).astype(bool) | g["position"].isna(), "driver_id"]) for k, g in known.items()}
    slot = lambda k, d: "-" if d not in order[k] else "pit lane" if d in lane[k] else str(order[k].index(d) + 1)  # noqa: E731
    first = next(iter(order))
    print(f"{ev['name'].iloc[0]} ({args.event}), as known at the race start · snapshot {view.snapshot_id}")
    print(f"{'driver':<18} {'qualifying':>10} " + " ".join(f"{k:>10}" for k in order))
    for d in order[first] + sorted({d for o in order.values() for d in o} - set(order[first])):
        slots = [slot(k, d) for k in order]
        print(f"{d:<18} {qpos.get(d, '-'):>10} " + " ".join(f"{s:>10}" for s in slots) + ("   differs" if len(set(slots)) > 1 else ""))
    if "official" in order:
        print("Forecasts start from the official grid; `f1sim simulate --event ID --grid ...` changes it.")
    return 0


def add_commands(sub) -> None:
    p = sub.add_parser("grid", help="the official, computed and your own starting grid of a race")
    gsub = p.add_subparsers(dest="grid_command", required=True)
    p = gsub.add_parser("show", help="the grids known at the race start, side by side")
    p.add_argument("--event", required=True, metavar="ID")
    p.add_argument("--data-dir")
    p.set_defaults(func=cmd_grid_show)
