"""Command line (component H): a thin layer over the other components (ARCHITECTURE.md section 6).

Implemented: `simulate --demo`, `params show/diff --demo`, `experiments list/reproduce` (Stage 1);
`data freeze/verify` (Stage 1b); `event list/show`, `data snapshot/fetch/status` (Stage 2a); `data import/imports` (Stage 2b);
`data check-regulations` (Stage 2d); `validate backtest` (Stage 3); `strategy show/validate/create` and
`compare` (Stage 6a). The other
commands of the design exist and say which stage delivers them. Errors exit with the code of
their class (CONTRACTS.md section 8).
"""
from __future__ import annotations

import argparse
import os
import secrets
import sys
from pathlib import Path

import numpy as np

from f1sim import __version__
from f1sim.errors import ConfigError, F1SimError, IntegrityError

PLANNED = {
    "grid": ("official, computed and user-modified grids", 2),
    "optimise": ("search for strategies", "6b"),
    "inspect": ("one simulated race in detail", 7),
    "report": ("detailed reports and graphs", 7),
    "export": ("CSV, XLSX, JSON and Parquet exports", 7),
}


def auto_workers(n_simulations: int) -> int:
    """1 worker for small runs (process start-up costs more than it saves), else up to 4 (D-021)."""
    return 1 if n_simulations < 200 else max(1, min(4, os.cpu_count() or 1))


def _positive_int(text: str, flag: str) -> int:
    try:
        value = int(text)
    except ValueError:
        raise ConfigError(f"{flag} expects a whole number or auto, got {text!r}") from None
    if value < 1:
        raise ConfigError(f"{flag} must be at least 1")
    return value


def _load_inputs(args: argparse.Namespace):
    from f1sim.config.layers import load_defaults, parse_override
    from f1sim.demo import load_demo

    if not args.demo:
        raise ConfigError("only the synthetic demo can be simulated in Stage 1: add --demo "
                          "(real 2026 events need the data layer, Stage 2)")
    settings, defaults = load_defaults()
    drivers = tuple(d.strip() for d in args.primary_drivers.split(",")) if getattr(args, "primary_drivers", None) else None
    demo = load_demo(settings, defaults, primary_driver_ids=drivers)
    baseline = demo.layers.baseline()
    overrides = [parse_override(text, baseline) for text in (args.set or [])]
    names = [p.name for p in overrides]
    if len(names) != len(set(names)):
        raise ConfigError("the same parameter is set twice with --set")
    layers = demo.layers.with_overrides(overrides)
    return settings, demo, _with_scenario(args, layers)


def _with_scenario(args: argparse.Namespace, layers):
    """Apply `--scenario` (D-055); remember its label for the experiment manifest."""
    from f1sim.experiments.scenarios import apply_scenario, load_scenario

    scenario = load_scenario(getattr(args, "scenario", None) or "normal")
    layers, changed = apply_scenario(layers, scenario)
    args.scenario_label = scenario.label + (f"; {len(changed)} parameter(s) changed" if scenario.name != "normal" else "")
    if scenario.name != "normal" and not changed:
        print(f"note: scenario {scenario.name} changes nothing here: these inputs have none of its parameters",
              file=sys.stderr)
    return layers


def cmd_simulate(args: argparse.Namespace) -> int:
    from f1sim.experiments.experiment import run_experiment
    from f1sim.experiments.storage import default_data_dir, experiments_root
    from f1sim.reporting.terminal import render_summary

    settings, demo, layers = _load_inputs(args)
    n = args.simulations if args.simulations is not None else settings.n_simulations
    seed = args.seed if args.seed is not None else secrets.randbelow(2**32)
    if n < 1:
        raise ConfigError("-n must be at least 1")
    workers = auto_workers(n) if args.workers == "auto" else _positive_int(args.workers, "--workers")
    store_root = None if args.no_store else experiments_root(Path(args.data_dir) if args.data_dir else default_data_dir())
    result = run_experiment(
        demo.template, layers, n_simulations=n, master_seed=seed, workers=workers, name=args.name,
        store_root=store_root, sample_parameter_uncertainty=not args.point_estimates,
        regulation_versions=demo.regulations.issues_in_force, regulation_issues_read=demo.regulations.issues_read,
        scenario=args.scenario_label,
    )
    print(render_summary(result, demo.template, settings.confidence_level))
    if args.strict_integrity and result.manifest["integrity"]["races_with_failures"]:
        raise IntegrityError(f"{result.manifest['integrity']['races_with_failures']} race(s) failed integrity checks")
    return 0


def _fmt_value(value: object) -> str:
    if isinstance(value, tuple):
        return "[" + ", ".join(_fmt_value(v) for v in value) + "]"
    if isinstance(value, float):
        return f"{value:g}"
    return str(value)


def cmd_params_show(args: argparse.Namespace) -> int:
    _, demo, layers = _load_inputs(args)
    params = layers.resolve()
    rows = [p for p in params if not args.filter or args.filter in p.name]
    print(f"{len(rows)} of {len(params)} parameters  (data: {demo.template.dataset_id}; content hash {params.content_hash[:12]})")
    print(f"{'name':<36} {'value':<26} {'units':<12} {'sd':<7} {'status':<13} {'layer':<9} source")
    for p in rows:
        sd = f"{p.uncertainty.sd:g}" if p.uncertainty else "-"
        print(f"{p.name:<36} {_fmt_value(p.value):<26} {p.units:<12} {sd:<7} {p.status.value:<13} {p.layer.value:<9} {p.source}")
    return 0


def cmd_params_diff(args: argparse.Namespace) -> int:
    _, demo, layers = _load_inputs(args)
    diffs = layers.resolve().diff(layers.baseline())
    if not diffs:
        print("no differences from the baseline (give overrides with --set NAME=VALUE)")
        return 0
    print(f"{len(diffs)} difference(s) from the baseline ({demo.template.dataset_id}):")
    for d in diffs:
        old = f"{_fmt_value(d.baseline.value)} ({d.baseline.status.value}, {d.baseline.layer.value})" if d.baseline else "-"
        new = f"{_fmt_value(d.current.value)} ({d.current.status.value}, {d.current.layer.value})" if d.current else "-"
        print(f"  {d.kind:<8} {d.name}: {old} -> {new}")
    return 0


def cmd_experiments_list(args: argparse.Namespace) -> int:
    from f1sim.experiments.storage import default_data_dir, list_experiments

    data_dir = Path(args.data_dir) if args.data_dir else default_data_dir()
    found = list_experiments(data_dir)
    if not found:
        print(f"no experiments under {data_dir / 'experiments'}")
        return 0
    print(f"{'experiment id':<46} {'event':<20} {'sims':>6} {'seed':>11}  synthetic")
    for m in found:
        print(f"{m['experiment_id']:<46} {m['event_id']:<20} {m['n_simulations']:>6} {m['master_seed']:>11}  {m['synthetic']}")
    return 0


def cmd_experiments_reproduce(args: argparse.Namespace) -> int:
    from f1sim.experiments.experiment import reproduce_race
    from f1sim.experiments.storage import default_data_dir, find_experiment, read_table
    from f1sim.models.race import result_hash

    folder = find_experiment(Path(args.data_dir) if args.data_dir else default_data_dir(), args.experiment)
    result = reproduce_race(folder, args.sim)
    stored = read_table(folder, "simulations")
    expected = stored.loc[stored["sim"] == args.sim, "result_hash"].iloc[0]
    got = result_hash(result)
    c = result.classification
    winner = result.car_ids[int(np.nanargmin(c.position))]
    print(f"experiment {folder.name}, simulation {args.sim}: winner {winner}, {len(result.events)} events")
    print(f"stored hash      {expected}\nreproduced hash  {got}")
    if got != expected:
        raise IntegrityError("the reproduced race differs from the stored one")
    print("match: the race was reproduced exactly")
    return 0


def cmd_data_freeze(args: argparse.Namespace) -> int:
    from f1sim.data.freeze import SOURCES, run_freeze
    from f1sim.errors import MissingDataError, SourceError
    from f1sim.paths import default_data_dir

    data_dir = Path(args.data_dir) if args.data_dir else default_data_dir()
    sources = SOURCES if args.source == "all" else (args.source,)
    report = run_freeze(data_dir, args.season, sources=sources, offline=args.offline, dry_run=args.dry_run,
                        min_age_hours=args.min_age_hours, progress=lambda line: print(line, flush=True))
    print(f"\nFreeze of {args.season} ({report.mode}), {report.started} to {report.finished}")
    print(f"{'source':<8} {'requests':>8} {'entries':>8} {'new':>6} {'cached':>7} {'no data':>8} {'not cached':>11} "
          f"{'failed':>7} {'sent':>6} {'429s':>5} {'seconds':>8}")
    for r in report.sources.values():
        print(f"{r.source:<8} {r.planned_requests:>8} {r.entries:>8} {r.downloaded:>6} {r.already_cached:>7} "
              f"{r.no_data:>8} {len(r.not_cached):>11} {len(r.failures):>7} {r.requests_made:>6} {r.throttled:>5} "
              f"{r.seconds:>8.1f}")
        for problem in r.failures[:10]:
            print(f"  failed: {problem}")
    print(f"content hash {report.content_hash}\nindex        {report.index_path}")
    if report.mode == "dry-run":
        return 0
    if any(r.failures for r in report.sources.values()):
        raise SourceError("some requests failed; run the same command again to resume")
    if any(r.not_cached for r in report.sources.values()):
        raise MissingDataError("some planned entries are not in the cache (see 'not cached'); run online to fetch them")
    print("complete: every planned entry is cached")
    return 0


def cmd_data_verify(args: argparse.Namespace) -> int:
    from f1sim.data.raw_cache import RawCache
    from f1sim.errors import ValidationError
    from f1sim.paths import default_data_dir

    cache = RawCache((Path(args.data_dir) if args.data_dir else default_data_dir()) / "raw")
    checked, problems = cache.verify(args.source)
    print(f"checked {checked} cached responses under {cache.root}")
    for problem in problems:
        print(f"  {problem}")
    if problems:
        raise ValidationError(f"{len(problems)} problem(s) in the raw cache", problems)
    print("all hashes match")
    return 0


def cmd_validate_backtest(args: argparse.Namespace) -> int:
    from f1sim.config.layers import load_defaults
    from f1sim.data.snapshot import latest_snapshot
    from f1sim.paths import default_data_dir
    from f1sim.validation.backtest import run_backtest
    from f1sim.validation.report import render_markdown, render_summary

    settings, _ = load_defaults()
    data_dir = Path(args.data_dir) if args.data_dir else default_data_dir()
    n = args.simulations if args.simulations is not None else settings.n_simulations
    if n < 1:
        raise ConfigError("-n must be at least 1")
    seed = args.seed if args.seed is not None else secrets.randbelow(2**32)
    workers = auto_workers(n) if args.workers == "auto" else _positive_int(args.workers, "--workers")
    events = [e.strip() for e in args.events.split(",")] if args.events else None
    models = tuple(m.strip() for m in args.models.split(","))
    snapshot = latest_snapshot(data_dir, args.season)
    print(f"snapshot {snapshot.snapshot_id} · models {', '.join(models)} · seed {seed} · {n} simulations per race · "
          f"{workers} worker(s)")
    result = run_backtest(snapshot, settings, n_simulations=n, master_seed=seed, workers=workers, events=events,
                          models=models, bootstrap=args.bootstrap, confidence=settings.confidence_level,
                          store_root=None if args.no_store else data_dir / "backtests", progress=print)
    print()
    print(render_summary(result))
    if args.markdown:
        print()
        print(render_markdown(result))
    return 0


def cmd_validate_plans(args: argparse.Namespace) -> int:
    from f1sim.config.layers import load_defaults
    from f1sim.data.snapshot import latest_snapshot
    from f1sim.paths import default_data_dir
    from f1sim.validation.plans import plan_scores, render_plan_scores

    settings, _ = load_defaults()
    data_dir = Path(args.data_dir) if args.data_dir else default_data_dir()
    snapshot = latest_snapshot(data_dir, args.season)
    events = [e.strip() for e in args.events.split(",")] if args.events else None
    print(f"snapshot {snapshot.snapshot_id} · walk-forward plan scores (holdout excluded)")
    scores = plan_scores(snapshot, settings, events=events, bootstrap=args.bootstrap, seed=args.seed,
                         confidence=settings.confidence_level, progress=print)
    print()
    print(render_plan_scores(scores, markdown=args.markdown))
    return 0


def _planned(name: str):
    what, stage = PLANNED[name]

    def run(args: argparse.Namespace) -> int:
        print(f"f1sim {name}: {what}. Not available yet: arrives in Stage {stage}.", file=sys.stderr)
        return 1

    return run


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="f1sim", description="Ferrari 2026 F1 race simulator (Stage 1 skeleton)")
    parser.add_argument("--version", action="version", version=f"f1sim {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    def inputs(p: argparse.ArgumentParser) -> None:
        p.add_argument("--demo", action="store_true", help="use the labelled synthetic demo dataset")
        p.add_argument("--set", action="append", metavar="NAME=VALUE", help="override a parameter (repeatable)")
        p.add_argument("--primary-drivers", metavar="A,B", help="driver ids to report in detail (default from config)")
        p.add_argument("--scenario", default="normal",
                       help="clean, normal, high-risk, or a scenario YAML file (default normal; D-055)")

    p = sub.add_parser("simulate", help="run a Monte Carlo experiment")
    inputs(p)
    p.add_argument("-n", "--simulations", type=int, help="number of simulations (default 1000)")
    p.add_argument("--seed", type=int, help="master seed (default: a random one, printed and stored)")
    p.add_argument("--workers", default="auto",
                   help="worker processes, or auto (1 below 200 simulations, else up to 4); results never depend on it")
    p.add_argument("--name", default="demo", help="experiment name")
    p.add_argument("--data-dir", help="data folder (default: $F1SIM_DATA_DIR or .\\data)")
    p.add_argument("--no-store", action="store_true", help="do not save the experiment")
    p.add_argument("--point-estimates", action="store_true", help="do not sample parameter uncertainty")
    p.add_argument("--strict-integrity", action="store_true", help="exit with code 6 if any race fails a check")
    p.set_defaults(func=cmd_simulate)

    params = sub.add_parser("params", help="inspect parameters and their provenance")
    psub = params.add_subparsers(dest="params_command", required=True)
    p = psub.add_parser("show", help="list parameters with value, status, layer and source")
    inputs(p)
    p.add_argument("--filter", help="only names containing this text")
    p.set_defaults(func=cmd_params_show)
    p = psub.add_parser("diff", help="show what --set overrides change against the baseline")
    inputs(p)
    p.set_defaults(func=cmd_params_diff)

    exps = sub.add_parser("experiments", help="stored experiments")
    esub = exps.add_subparsers(dest="experiments_command", required=True)
    p = esub.add_parser("list", help="list stored experiments")
    p.add_argument("--data-dir")
    p.set_defaults(func=cmd_experiments_list)
    p = esub.add_parser("reproduce", help="re-simulate one race and compare it with the stored one")
    p.add_argument("experiment", help="experiment id, unique prefix, or folder")
    p.add_argument("--sim", type=int, required=True, help="simulation index")
    p.add_argument("--data-dir")
    p.set_defaults(func=cmd_experiments_reproduce)

    data = sub.add_parser("data", help="raw data, snapshots and coverage")
    dsub = data.add_subparsers(dest="data_command", required=True)
    p = dsub.add_parser("freeze", help="download and keep raw timing data for every completed session (P-006)")
    p.add_argument("--season", type=int, default=2026)
    p.add_argument("--source", choices=("all", "openf1", "jolpica", "fia"), default="all")
    p.add_argument("--offline", action="store_true", help="use only the cache; report anything missing")
    p.add_argument("--dry-run", action="store_true", help="refresh the calendars and show the plan; download nothing else")
    p.add_argument("--min-age-hours", type=float, default=24.0, help="only sessions that ended at least this long ago")
    p.add_argument("--data-dir")
    p.set_defaults(func=cmd_data_freeze)
    p = dsub.add_parser("verify", help="re-hash every cached raw response")
    p.add_argument("--source", choices=("openf1", "jolpica"))
    p.add_argument("--data-dir")
    p.set_defaults(func=cmd_data_verify)
    from f1sim.cli.data_commands import add_commands
    add_commands(sub, dsub)
    from f1sim.cli.segment_commands import add_commands as add_segment_commands
    add_segment_commands(sub)
    from f1sim.cli.strategy_commands import add_commands as add_strategy_commands
    add_strategy_commands(sub)

    val = sub.add_parser("validate", help="backtests and baselines (Stage 3)")
    vsub = val.add_subparsers(dest="validate_command", required=True)
    p = vsub.add_parser("backtest", help="walk-forward backtest of model v0 and the baselines (holdout excluded)")
    p.add_argument("--season", type=int, default=2026)
    p.add_argument("-n", "--simulations", type=int, help="simulations per race (default 1000)")
    p.add_argument("--seed", type=int, help="master seed (default: a random one, printed and stored)")
    p.add_argument("--workers", default="auto", help="worker processes, or auto; results never depend on it")
    p.add_argument("--events", metavar="ID,ID", help="only these events (default: every completed non-holdout race)")
    p.add_argument("--models", default="v0,v1", help="models to backtest, the last is compared with the others "
                                                      "(default v0,v1)")
    p.add_argument("--bootstrap", type=int, default=2000, help="bootstrap replicates over races")
    p.add_argument("--markdown", action="store_true", help="also print the MODEL_PERFORMANCE.md tables")
    p.add_argument("--no-store", action="store_true", help="do not save the backtest under <data>/backtests")
    p.add_argument("--data-dir")
    p.set_defaults(func=cmd_validate_backtest)
    p = vsub.add_parser("plans", help="walk-forward scores of the plans each set of tyre costs predicts (D-054)")
    p.add_argument("--season", type=int, default=2026)
    p.add_argument("--events", metavar="ID,ID", help="only these events (default: every completed non-holdout race)")
    p.add_argument("--bootstrap", type=int, default=2000, help="bootstrap replicates over races")
    p.add_argument("--seed", type=int, default=0, help="bootstrap seed")
    p.add_argument("--markdown", action="store_true", help="print the per-race table as markdown")
    p.add_argument("--data-dir")
    p.set_defaults(func=cmd_validate_plans)

    for name, (what, stage) in PLANNED.items():
        if " " in name:
            continue
        p = sub.add_parser(name, help=f"{what} (Stage {stage})")
        p.add_argument("rest", nargs=argparse.REMAINDER)
        p.set_defaults(func=_planned(name))
    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args))
    except F1SimError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return exc.exit_code


if __name__ == "__main__":  # required on Windows: spawned worker processes re-import the main module
    raise SystemExit(main())
