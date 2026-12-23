"""`f1sim plot` and `f1sim export` (Stage 7b; DECISIONS.md D-060).

Both work on a record: an experiment, an optimiser run or a backtest. With --sim or --pick they work on one of its
races instead, which is run again as `f1sim inspect` does.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

import pandas as pd

from f1sim.cli.report_commands import confidence_level, data_dir_of, find_record, race_arguments, race_of
from f1sim.errors import ConfigError
from f1sim.reporting.export import FORMATS, Package

TYRES_DISAGREE = ("Lap times and plan choices disagree about tyre wear, so strategies are scored under both sets of costs; "
                  "a gain under one of them alone is not dependable (R-27).")


def _experiment(args: argparse.Namespace, folder: Path) -> Package:
    from f1sim.experiments.storage import read_manifest, read_table
    from f1sim.reporting import charts
    from f1sim.reporting.aggregate import render_aggregate
    from f1sim.reporting.export import estimates_frame, with_codes
    from f1sim.reporting.header import experiment_header
    from f1sim.reporting.stats import driver_stats, team_stats

    m, conf = read_manifest(folder), confidence_level()
    head, entries = experiment_header(m), read_table(folder, "entries")
    results = read_table(folder, "classification")
    cars = [int(entries.loc[entries["driver_id"] == d, "car_index"].iloc[0]) for d in m["primary"]["driver_ids"]]
    drawn = (results, entries, cars, conf, m["event_name"], head, m["synthetic"])
    tables = {
        "drivers": lambda: estimates_frame(driver_stats(results, entries, conf)),
        "teams": lambda: estimates_frame([team_stats(results, entries, t, conf) for t in dict.fromkeys(entries["team_id"])]),
        "finishing_positions": lambda: charts.finish_table(results, entries, conf),
        **{t: (lambda t=t: with_codes(read_table(folder, t), entries)) for t in m["tables"]},
    }
    return Package(m["experiment_id"], m["event_name"], m["synthetic"], head, tables, lambda: render_aggregate(folder, conf),
                   {"finish": lambda: charts.finish(*drawn), "finish-all": lambda: charts.finish_all(*drawn)})


def _optimisation(args: argparse.Namespace, folder: Path) -> Package:
    from f1sim.reporting import charts
    from f1sim.strategy.environment import REFERENCE, TYRE_LABEL
    from f1sim.strategy.records import open_optimisation
    from f1sim.strategy.report import differences_frame, objectives_frame

    record = open_optimisation(data_dir_of(args), str(folder))
    m = record.manifest
    evs = {k: record.evaluation(k) for k in m["params_hash"]}
    best = "Best: " + ", ".join(f"{v} under {k.replace('_', '-')} costs" for k, v in m["best"].items()) + "."
    tables = {"objectives": lambda: objectives_frame(evs), "differences": lambda: differences_frame(evs, REFERENCE),
              **{t: (lambda t=t: record.table(t)) for t in ("screening", "final")}}
    panels = {TYRE_LABEL.get(k, k): ev for k, ev in evs.items()}
    note = f"{best} {TYRES_DISAGREE if len(evs) > 1 else ''}".strip()
    return Package(m["optimisation_id"], m["event_name"], m["synthetic"], record.header, tables, lambda: record.report,
                   {"strategies": lambda: charts.strategies(panels, REFERENCE, m["event_name"], record.header, m["synthetic"], note)})


def _backtest(args: argparse.Namespace, folder: Path) -> Package:
    from f1sim.estimation.models import CURRENT_MODEL
    from f1sim.experiments.storage import read_manifest, read_table
    from f1sim.reporting import charts
    from f1sim.reporting.header import backtest_header
    from f1sim.validation.calibration import reliability
    from f1sim.validation.report import label

    m = read_manifest(folder)
    f, o = read_table(folder, "forecasts"), read_table(folder, "outcomes")
    known = list(dict.fromkeys(f["predictor"]))
    name = args.predictor or f"simulator_{CURRENT_MODEL}"
    name = next((p for p in (name, f"simulator_{name}") if p in known), None if args.predictor else m["predictors"][0])
    if name is None:
        raise ConfigError(f"no predictor {args.predictor!r} in this backtest; it has {', '.join(p.removeprefix('simulator_') for p in known)}")
    conf, head = m["confidence"], backtest_header(m)
    tables = {"calibration": lambda: pd.concat([reliability(f[f["predictor"] == p], o, conf).assign(predictor=p) for p in known], ignore_index=True),
              **{t: (lambda t=t: read_table(folder, t)) for t in ("metrics", "forecasts", "outcomes", "params")}}
    return Package(m["backtest_id"], f"Backtest over {len(m['events'])} races", False, head, tables, None,
                   {"calibration": lambda: charts.calibration(f[f["predictor"] == name], o, label(name).capitalize(), conf, head)})


def _race(args: argparse.Namespace, kind: str, folder: Path) -> Package:
    from f1sim.reporting import charts
    from f1sim.reporting.export import with_codes
    from f1sim.reporting.race import finishing_order, render_race

    view, head, primary, title = race_of(args, kind, folder)
    cars = [view.car_of(c.strip()) for c in args.cars.split(",")] if args.cars else primary
    if len(cars) > 2:
        raise ConfigError("at most two cars have a colour of their own, and --against a third; give --cars A,B")
    order = finishing_order(view)["car_index"].astype(int).tolist()
    against = view.car_of(args.against) if args.against else next((c for c in order if c not in cars), None)
    head = [*head, f"- **This race:** simulation {view.sim}, {view.origin}"]
    synthetic = head[0].startswith(">")
    shown = (cars, against, title, head, synthetic)

    def stints() -> pd.DataFrame:
        return pd.DataFrame([{"car_index": c, **st._asdict()} for c in order for st in view.stints(c)])

    tables = {name: (lambda name=name: with_codes(view.frames[name], view.entries)) for name in view.frames}
    tables = {"entries": lambda: view.entries, **tables, "stints": lambda: with_codes(stints(), view.entries)}
    record = f"{folder.name}-race-{view.sim}" + (f"-{args.strategy}-{args.tyres or 'default'}" if args.strategy else "")
    return Package(record, f"{title}, simulation {view.sim}", synthetic, head, tables,
                   lambda: render_race(view, head[:-1], cars, against=view.car_of(args.against) if args.against else None, laps=True, title=title),
                   {"positions": lambda: charts.positions(view, *shown), "gaps": lambda: charts.gaps(view, *shown),
                    "stints": lambda: charts.stints(view, cars, title, head, synthetic)})


def package_of(args: argparse.Namespace) -> Package:
    kind, folder = find_record(args, args.record, backtests=True)
    one_race = args.sim is not None or args.pick is not None
    if one_race:
        if kind == "backtest":
            raise ConfigError("a backtest stores forecasts and results, not races; leave out --sim and --pick")
        return _race(args, kind, folder)
    for flag in ("cars", "against", "strategy", "tyres"):
        if getattr(args, flag):
            raise ConfigError(f"--{flag} is for one race; choose it with --sim N, or with --pick best, median or worst")
    if args.predictor and kind != "backtest":
        raise ConfigError("--predictor is for a backtest")
    return {"experiment": _experiment, "optimisation": _optimisation, "backtest": _backtest}[kind](args, folder)


def _folder(args: argparse.Namespace, package: Package) -> Path:
    return Path(args.out) if args.out else data_dir_of(args) / "exports" / re.sub(r"[^A-Za-z0-9._-]+", "-", package.record)


def _list(text: str) -> list[str]:
    return [x.strip() for x in text.split(",") if x.strip()]


def _run(args: argparse.Namespace, package: Package, formats: list[str], tables: list[str] | None) -> int:
    from f1sim.reporting.export import write

    files, left_out = write(package, _folder(args, package), formats, tables)
    print(f"{files[0].parent}")
    for f in files:
        print(f"  {f.name:<34}{f.stat().st_size / 1e6:>9.3f} MB")
    for name, why in left_out.items():
        print(f"  not in CSV, XLSX or JSON: {name} ({why})")
    return 0


def cmd_plot(args: argparse.Namespace) -> int:
    import dataclasses

    package = package_of(args)
    if args.chart:
        wanted = _list(args.chart)
        unknown = [c for c in wanted if c not in package.charts]
        if unknown:
            races = "" if args.sim is not None or args.pick else "; the graphs of one race need --sim or --pick"
            raise ConfigError(f"no graph {', '.join(unknown)} here; there are {', '.join(package.charts)}{races}")
        package = dataclasses.replace(package, charts={c: package.charts[c] for c in wanted})
    return _run(args, package, [args.format], None)


def cmd_export(args: argparse.Namespace) -> int:
    return _run(args, package_of(args), _list(args.format), _list(args.tables) if args.tables else None)


def add_commands(sub) -> None:
    record = "an experiment, optimiser run or backtest: its id, a unique start of it, or its folder"
    p = sub.add_parser("plot", help="graphs of a record, or of one of its races, as image files")
    p.add_argument("record", help=record)
    p.add_argument("--chart", metavar="A,B", help="only these graphs. Experiment: finish, finish-all. One race: positions, gaps, stints. "
                                                  "Optimiser run: strategies. Backtest: calibration")
    p.add_argument("--format", choices=("png", "svg"), default="png")
    q = sub.add_parser("export", help="a record, or one of its races, as CSV, XLSX, JSON, Parquet, a report and graphs")
    q.add_argument("record", help=record)
    q.add_argument("--format", metavar="A,B", default="xlsx,md,png", help=f"any of {', '.join(FORMATS)} (default xlsx,md,png)")
    q.add_argument("--tables", metavar="A,B", help="only these tables (default all; CSV, XLSX and JSON leave out those above 100,000 rows)")
    for x, run in ((p, cmd_plot), (q, cmd_export)):
        race_arguments(x)
        x.add_argument("--predictor", help="backtest: whose calibration to draw (default the current model)")
        x.add_argument("--out", metavar="FOLDER", help="where to write (default <data>/exports/<record>)")
        x.add_argument("--data-dir")
        x.set_defaults(func=run)
