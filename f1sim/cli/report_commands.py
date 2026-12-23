"""`f1sim inspect`, `f1sim report` and `f1sim experiments` (Stage 7a; DECISIONS.md D-058)."""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from f1sim.errors import ConfigError, IntegrityError


def data_dir_of(args: argparse.Namespace) -> Path:
    from f1sim.paths import default_data_dir

    return Path(args.data_dir) if args.data_dir else default_data_dir()


def confidence_level() -> float:
    from f1sim.config.layers import load_defaults

    return load_defaults()[0].confidence_level


def emit(text: str, out: str | None) -> None:
    """Print a report, or write it to `--out`."""
    if not out:
        print(text)
        return
    path = Path(out)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    print(f"wrote {path}")


def find_record(args: argparse.Namespace, ref: str, *, backtests: bool = False) -> tuple[str, Path]:
    """('experiment', 'optimisation' or, when asked for, 'backtest', and the folder) for a reference to a record."""
    from f1sim.experiments.storage import experiments_root, find_folder, read_manifest
    from f1sim.strategy.records import optimisations_root

    problems = []
    for kind, root, key in (("experiment", experiments_root(data_dir_of(args)), "experiment_id"),
                            ("optimisation", optimisations_root(data_dir_of(args)), "optimisation_id"),
                            *([("backtest", data_dir_of(args) / "backtests", "backtest_id")] if backtests else [])):
        try:
            folder = find_folder(root, ref, kind, key)
        except ConfigError as exc:
            problems.append(str(exc))
            continue
        m = read_manifest(folder)                        # a path finds any kind of record
        found = "optimisation" if m.get("kind") == "optimisation" else "backtest" if "backtest_id" in m else "experiment"
        if found == "backtest" and not backtests:
            raise ConfigError(f"{folder.name} is a backtest; use `f1sim plot` or `f1sim export` for it")
        return found, folder
    raise ConfigError("; ".join(problems))


def check_race_choice(args: argparse.Namespace) -> None:
    if (args.sim is None) == (args.pick is None):
        raise ConfigError("choose the race with --sim N, or with --pick best, median or worst")


def race_of(args: argparse.Namespace, kind: str, folder: Path):
    """(view, header lines, the primary cars, title) of the race --sim or --pick names."""
    check_race_choice(args)
    return (_optimised_race if kind == "optimisation" else _experiment_race)(args, folder)


def cmd_inspect(args: argparse.Namespace) -> int:
    from f1sim.reporting.race import render_race

    check_race_choice(args)                                            # before the record is looked for
    view, header, primary, title = race_of(args, *find_record(args, args.record))
    cars = [view.car_of(c.strip()) for c in args.cars.split(",")] if args.cars else primary
    against = view.car_of(args.against) if args.against else None
    emit(render_race(view, header, cars, against=against, laps=args.laps, title=title), args.out)
    return 0


def _experiment_race(args: argparse.Namespace, folder: Path):
    from f1sim.experiments.storage import read_manifest, read_table
    from f1sim.reporting.header import experiment_header
    from f1sim.reporting.race import from_experiment, pick

    if args.strategy or args.tyres:
        raise ConfigError("--strategy and --tyres choose a finalist of an optimiser run; this is an experiment")
    m, entries = read_manifest(folder), read_table(folder, "entries")
    cars = [int(entries.loc[entries["driver_id"] == d, "car_index"].iloc[0]) for d in m["primary"]["driver_ids"]]
    sim = args.sim if args.sim is not None else pick(read_table(folder, "classification"), entries, cars, args.pick)
    return from_experiment(folder, sim), experiment_header(m), cars, m["event_name"]


def _optimised_race(args: argparse.Namespace, folder: Path):
    from f1sim.cli.strategy_commands import _search_workers
    from f1sim.reporting.header import banner, parameters_text, regulations_text
    from f1sim.reporting.race import RaceView, entries_frame, frames_of
    from f1sim.strategy.environment import TYRE_LABEL
    from f1sim.strategy.records import open_optimisation, rebuild, reproduce

    record = open_optimisation(data_dir_of(args), str(folder))
    m = record.manifest
    if not args.strategy:
        raise ConfigError(f"choose a finalist with --strategy: {', '.join(m['finalists'])}")
    tyres = args.tyres.replace("-", "_") if args.tyres else next(iter(m["params_hash"]))
    cand = record.candidate(args.strategy)
    if args.sim is not None:
        sim = args.sim
    else:
        f = record.table("final")
        f = f[(f["tyres"] == tyres) & (f["strategy"] == args.strategy)]
        t = f.assign(place=f["position"].astype("Float64").fillna(99).astype(float)).groupby("sim").agg(
            points=("points", "sum"), place=("place", "sum")).reset_index()
        order = t.sort_values(["points", "place", "sim"], ascending=[False, True, True])["sim"].tolist()
        if not order:
            raise ConfigError(f"this run was scored under {', '.join(m['params_hash'])} costs, not {tyres}")
        sim = int(order[{"best": 0, "median": (len(order) - 1) // 2, "worst": -1}[args.pick]])
    env = rebuild(record, data_dir_of(args), tyres, _search_workers("auto"))
    result = reproduce(record, env, args.strategy, sim)
    params = env.layers.resolve()
    header = banner(m["synthetic"]) + [
        f"- **Event:** {m['event_name']} (`{m['event_id']}`), {env.template.grid_kind} grid",
        f"- **Data snapshot:** `{m['data_snapshot_id']}`",
        f"- **Regulations in force:** {regulations_text(env.inputs.regulations.issues_in_force)}",
        f"- **Simulations:** {m['n_simulations']:,} per strategy, final seed {m['final_seed']} (master seed {m['master_seed']})",
        "- **Scenario:** normal: the model as estimated; rivals draw their plans and run the contingency rules (D-057)",
        f"- **Parameters:** {parameters_text(params.status_counts(), len(params), params.share_estimated_or_assumed())}",
        f"- **Strategy:** {args.strategy}: " + " / ".join(f"{car.split(':')[1]} {p.text}" for car, p in zip(m["primary_car_ids"], cand))
        + f", under the {TYRE_LABEL.get(tyres, tyres)}",
        f"- **Optimiser run:** `{m['optimisation_id']}`, engine {m['engine_version']}, code {m['code_version'][:11]}"
        + (" with uncommitted changes" if m["code_dirty"] else ""),
    ]
    view = RaceView(sim, env.template.n_laps, entries_frame(env.template), frames_of(result),
                    "run again from the plan, the seed and the simulation index; it matches the stored result")
    return view, header, list(env.template.primary_car_indices()), m["event_name"]


def cmd_report(args: argparse.Namespace) -> int:
    from f1sim.reporting.aggregate import render_aggregate
    from f1sim.strategy.records import open_optimisation

    kind, folder = find_record(args, args.record)
    if kind == "optimisation":
        emit(open_optimisation(data_dir_of(args), str(folder)).report, args.out)
    else:
        emit(render_aggregate(folder, confidence_level()), args.out)
    return 0


def _size_mb(folder: str) -> float:
    return sum(f.stat().st_size for f in Path(folder).iterdir() if f.is_file()) / 1e6


def cmd_experiments_list(args: argparse.Namespace) -> int:
    from f1sim.experiments.storage import list_experiments, list_folders
    from f1sim.strategy.records import list_optimisations

    data_dir = data_dir_of(args)
    want = lambda m: not args.event or m.get("event_id") == args.event  # noqa: E731
    found = [m for m in list_experiments(data_dir) if want(m)]
    runs = [m for m in list_optimisations(data_dir) if want(m)]
    tests = [] if args.event else list_folders(data_dir / "backtests")
    if not (found or runs or tests):
        print(f"no experiments under {data_dir}" + (f" for {args.event}" if args.event else ""))
        return 0
    if found:
        width = max(len(m["experiment_id"]) for m in found) + 2
        print(f"{'experiment id':<{width}}{'event':<22}{'sims':>6} {'seed':>11} {'MB':>7}  {'model':<7}scenario")
        for m in found:
            print(f"{m['experiment_id']:<{width}}{m['event_id']:<22}{m['n_simulations']:>6} {m['master_seed']:>11} "
                  f"{_size_mb(m['_path']):>7.1f}  {m.get('estimation_model') or '-':<7}{m['scenario'].split(':')[0]}"
                  + ("  (synthetic)" if m["synthetic"] else ""))
    if runs:
        width = max(len(m["optimisation_id"]) for m in runs) + 2
        print(("\n" if found else "") + f"{'optimiser run':<{width}}{'event':<22}{'sims':>6} {'seed':>11} {'MB':>7}  best")
        for m in runs:
            print(f"{m['optimisation_id']:<{width}}{m['event_id']:<22}{m['n_simulations']:>6} {m['master_seed']:>11} "
                  f"{_size_mb(m['_path']):>7.1f}  " + ", ".join(f"{k.replace('_', '-')} {v}" for k, v in m["best"].items()))
    if tests:
        width = max(len(m["backtest_id"]) for m in tests) + 2
        print(("\n" if found or runs else "") + f"{'backtest id':<{width}}{'races':>6}{'sims':>7} {'seed':>11}  models")
        for m in tests:
            models = m.get("models") or [m["model_version"]]             # the first stored backtests name one model
            print(f"{m['backtest_id']:<{width}}{len(m['events']):>6}{m['n_simulations']:>7} {m['master_seed']:>11}  {', '.join(models)}")
    return 0


def cmd_experiments_show(args: argparse.Namespace) -> int:
    from f1sim.experiments.storage import read_manifest
    from f1sim.reporting.header import experiment_header

    kind, folder = find_record(args, args.record)
    m = read_manifest(folder)
    print(f"{folder}\n")
    if kind == "experiment":
        print("\n".join(experiment_header(m)))
        print(f"- **Run:** {m['created']}, {m['workers']} worker(s), {m['timings_s']['simulate']:.1f} s simulating, Python {m['platform']['python']}")
    else:
        by_tyres = lambda d: ", ".join(f"{v} under {k.replace('_', '-')} costs" for k, v in d.items())  # noqa: E731
        print(f"- **Event:** {m['event_name']} (`{m['event_id']}`)\n- **Data snapshot:** `{m['data_snapshot_id']}`\n"
              f"- **Models:** {by_tyres(m['model_versions'])}\n"
              f"- **Objective:** {' + '.join(f'{w:g} x {name}' for name, w in m['objective'].items())}, searched {m['mode']}\n"
              f"- **Simulations:** {m['n_simulations']:,} per finalist, {m['races']:,} races in all; master seed {m['master_seed']}, "
              f"final seed {m['final_seed']}\n"
              f"- **Run:** {m['created']}, engine {m['engine_version']}, {m['workers']} worker(s), {m['timings_s']['search']:.0f} s searching\n"
              f"- **Best:** {by_tyres(m['best'])}\n- **Finalists:**")
        for name, f in m["finalists"].items():
            plans = " / ".join(f"{car.split(':')[1]} " + ",".join(c if e is None else f"{c}@{e}" for c, e in p["stints"])
                               for car, p in f["plans"].items())
            print(f"  - {name} ({f['origin'].replace('_', '-')}): {plans}")
    print("\nTables and files:")
    for f in sorted(folder.iterdir()):
        print(f"  {f.name:<24}{f.stat().st_size / 1e6:>9.3f} MB")
    return 0


def cmd_experiments_compare(args: argparse.Namespace) -> int:
    from f1sim.reporting.history import render_comparison

    folders = []
    for ref in args.experiments:
        kind, folder = find_record(args, ref)
        if kind != "experiment":
            raise ConfigError(f"{folder.name} is an optimiser run; its report already compares its strategies (`f1sim report {folder.name}`)")
        folders.append(folder)
    emit(render_comparison(folders, confidence_level()), args.out)
    return 0


def cmd_experiments_reproduce(args: argparse.Namespace) -> int:
    from f1sim.experiments.experiment import reproduce_race
    from f1sim.experiments.storage import find_experiment, read_table
    from f1sim.models.race import result_hash

    folder = find_experiment(data_dir_of(args), args.experiment)
    result = reproduce_race(folder, args.sim)
    expected = read_table(folder, "simulations", sim=args.sim)["result_hash"].iloc[0]
    got = result_hash(result)
    c = result.classification
    winner = result.car_ids[int(np.nanargmin(c.position))]
    print(f"experiment {folder.name}, simulation {args.sim}: winner {winner}, {len(result.events)} events")
    print(f"stored hash      {expected}\nreproduced hash  {got}")
    if got != expected:
        raise IntegrityError("the reproduced race differs from the stored one")
    print("match: the race was reproduced exactly")
    return 0


def race_arguments(p: argparse.ArgumentParser) -> None:
    p.add_argument("--sim", type=int, help="one race: its simulation index")
    p.add_argument("--pick", choices=("best", "median", "worst"), help="one race: the primary team's best, median or worst by points")
    p.add_argument("--cars", metavar="A,B", help="one race: the cars to show (driver codes or ids; default the primary team's)")
    p.add_argument("--against", metavar="CAR", help="one race: the car to compare with (default the winner, or the best car not shown)")
    p.add_argument("--strategy", help="one race of an optimiser run: the finalist whose race to show")
    p.add_argument("--tyres", choices=("lap-time", "plan-choice"), help="one race of an optimiser run: the tyre costs (default the first)")


def add_commands(sub) -> None:
    record = "an experiment or optimiser run: its id, a unique start of it, or its folder"
    p = sub.add_parser("inspect", help="one simulated race in detail: order, events, stints, and where each car's time went")
    p.add_argument("record", help=record)
    race_arguments(p)
    p.add_argument("--laps", action="store_true", help="also every lap of those cars, with sector times")
    p.add_argument("--out", help="write the report to this Markdown file instead of printing it")
    p.add_argument("--data-dir")
    p.set_defaults(func=cmd_inspect)

    p = sub.add_parser("report", help="an experiment's aggregate report, or an optimiser run's stored report")
    p.add_argument("record", help=record)
    p.add_argument("--out", help="write the report to this Markdown file instead of printing it")
    p.add_argument("--data-dir")
    p.set_defaults(func=cmd_report)

    exps = sub.add_parser("experiments", help="stored experiments, optimiser runs and backtests")
    esub = exps.add_subparsers(dest="experiments_command", required=True)
    p = esub.add_parser("list", help="list everything stored")
    p.add_argument("--event", help="only records of this event")
    p.add_argument("--data-dir")
    p.set_defaults(func=cmd_experiments_list)
    p = esub.add_parser("show", help="one record: what it ran on, its settings and its files")
    p.add_argument("record", help=record)
    p.add_argument("--data-dir")
    p.set_defaults(func=cmd_experiments_show)
    p = esub.add_parser("compare", help="experiments side by side: outcomes, differences with intervals, and what differs in the inputs")
    p.add_argument("experiments", nargs="+", help="two or more; the first is the reference")
    p.add_argument("--out", help="write the comparison to this Markdown file instead of printing it")
    p.add_argument("--data-dir")
    p.set_defaults(func=cmd_experiments_compare)
    p = esub.add_parser("reproduce", help="re-simulate one race and compare it with the stored one")
    p.add_argument("experiment", help="experiment id, unique prefix, or folder")
    p.add_argument("--sim", type=int, required=True, help="simulation index")
    p.add_argument("--data-dir")
    p.set_defaults(func=cmd_experiments_reproduce)
