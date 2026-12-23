"""Command line (component H): a thin layer over the other components (ARCHITECTURE.md section 6).

Implemented: `simulate` and `params show/diff` (the demo in Stage 1, real races since Stage 7a: cli/inputs.py);
`data freeze/verify` (Stage 1b); `event list/show`, `data snapshot/fetch/status` (Stage 2a); `data import/imports` (Stage 2b);
`data check-regulations` (Stage 2d); `validate backtest` (Stage 3); `strategy show/validate/create` and
`compare` (Stage 6a); `optimise` (Stage 6b); `inspect`, `report` and `experiments` (Stage 7a:
cli/report_commands.py); `plot` and `export` (Stage 7b: cli/export_commands.py). The other commands of the design exist and say which stage delivers them. Errors exit with the code of
their class (CONTRACTS.md section 8).
"""
from __future__ import annotations

import argparse
import os
import secrets
import sys
from pathlib import Path

from f1sim import __version__
from f1sim.errors import ConfigError, F1SimError, IntegrityError

PLANNED = {
    "grid": ("official, computed and user-modified grids", 2),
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


def cmd_simulate(args: argparse.Namespace) -> int:
    from f1sim.cli.inputs import load_inputs
    from f1sim.experiments.experiment import run_experiment
    from f1sim.experiments.storage import default_data_dir, experiments_root
    from f1sim.reporting.terminal import render_summary

    if args.simulations is not None and args.simulations < 1:
        raise ConfigError("-n must be at least 1")
    seed = args.seed if args.seed is not None else secrets.randbelow(2**32)
    given = None if args.workers == "auto" else _positive_int(args.workers, "--workers")
    inputs = load_inputs(args, workers=given or auto_workers(1000), seed=seed)
    n = args.simulations if args.simulations is not None else inputs.settings.n_simulations
    if args.event:
        print(f"{inputs.template.event_name}: {inputs.describe}\n")
    store_root = None if args.no_store else experiments_root(Path(args.data_dir) if args.data_dir else default_data_dir())
    result = run_experiment(
        inputs.template, inputs.layers, n_simulations=n, master_seed=seed, workers=given or auto_workers(n),
        name=args.name or inputs.name, store_root=store_root, sample_parameter_uncertainty=not args.point_estimates,
        regulation_versions=inputs.regulations.issues_in_force, regulation_issues_read=inputs.regulations.issues_read,
        scenario=args.scenario_label, estimation_model=inputs.model,
    )
    print(render_summary(result, inputs.template, inputs.settings.confidence_level))
    if result.path:
        print(f"\nNext: f1sim report {result.experiment_id}\n      f1sim inspect {result.experiment_id} --pick median")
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
    from f1sim.cli.inputs import load_inputs

    inputs = load_inputs(args, workers=auto_workers(1000))
    params = inputs.layers.resolve()
    rows = [p for p in params if not args.filter or args.filter in p.name]
    print(f"{len(rows)} of {len(params)} parameters  (data: {inputs.template.dataset_id}; content hash {params.content_hash[:12]})")
    print(f"{'name':<36} {'value':<26} {'units':<12} {'sd':<7} {'status':<13} {'layer':<9} source")
    for p in rows:
        sd = "-" if not p.uncertainty else f"{p.uncertainty.sd:g}" + (" (t4 scale)" if p.uncertainty.kind == "t4" else "")
        print(f"{p.name:<36} {_fmt_value(p.value):<26} {p.units:<12} {sd:<7} {p.status.value:<13} {p.layer.value:<9} {p.source}")
    return 0


def cmd_params_diff(args: argparse.Namespace) -> int:
    from f1sim.cli.inputs import load_inputs

    inputs = load_inputs(args, workers=auto_workers(1000))
    diffs = inputs.layers.resolve().diff(inputs.layers.baseline())
    if not diffs:
        print("no differences from the baseline (give overrides with --set NAME=VALUE)")
        return 0
    print(f"{len(diffs)} difference(s) from the baseline ({inputs.template.dataset_id}):")
    for d in diffs:
        old = f"{_fmt_value(d.baseline.value)} ({d.baseline.status.value}, {d.baseline.layer.value})" if d.baseline else "-"
        new = f"{_fmt_value(d.current.value)} ({d.current.status.value}, {d.current.layer.value})" if d.current else "-"
        print(f"  {d.kind:<8} {d.name}: {old} -> {new}")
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


def cmd_validate_holdout(args: argparse.Namespace) -> int:
    """The final evaluation (D-065). Without --final it only checks that every race can be run, and shows no result."""
    from f1sim.config.layers import load_defaults
    from f1sim.data.snapshot import latest_snapshot
    from f1sim.paths import default_data_dir
    from f1sim.validation import holdout as h
    from f1sim.validation.report import render_holdout, render_markdown, render_summary

    settings, _ = load_defaults()
    data_dir = Path(args.data_dir) if args.data_dir else default_data_dir()
    store, protocol, snapshot = data_dir / "backtests", h.load_protocol(), latest_snapshot(data_dir, args.season)
    workers = auto_workers(protocol.simulations) if args.workers == "auto" else _positive_int(args.workers, "--workers")
    races, missing = h.holdout_races(snapshot)
    print(f"snapshot {snapshot.snapshot_id} · models {', '.join(protocol.models)} · seed {protocol.seed} · {protocol.simulations} simulations per race")
    print(f"holdout: {', '.join(races) or 'none'}" + (f"; no data yet: {', '.join(missing)}" if missing else ""))
    if not args.final:
        if races:
            h.check(snapshot, settings, protocol, races, workers=workers, progress=print)
        done = h.stored_evaluations(store)
        print(f"already scored: {', '.join(done)}" if done else "not scored yet; --final scores it, once")
        return 0
    result = h.evaluate(snapshot, settings, protocol, store_root=store, workers=workers, progress=print)
    print(f"\n{render_summary(result)}\n\n{render_markdown(result)}\n\n{render_holdout(result, h.reference_metrics(store, protocol), protocol)}")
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
    parser = argparse.ArgumentParser(prog="f1sim", description="Ferrari 2026 F1 race simulator")
    parser.add_argument("--version", action="version", version=f"f1sim {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    from f1sim.cli.inputs import add_arguments as inputs

    p = sub.add_parser("simulate", help="run a Monte Carlo experiment on a real 2026 race (--event) or the demo")
    inputs(p)
    p.add_argument("-n", "--simulations", type=int, help="number of simulations (default 1000)")
    p.add_argument("--seed", type=int, help="master seed (default: a random one, printed and stored)")
    p.add_argument("--workers", default="auto",
                   help="worker processes, or auto (1 below 200 simulations, else up to 4); results never depend on it")
    p.add_argument("--name", help="experiment name (default: the event and model or strategy)")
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
    p.add_argument("--data-dir")
    p.set_defaults(func=cmd_params_show)
    p = psub.add_parser("diff", help="show what --set, --strategy and --scenario change against the baseline")
    inputs(p)
    p.add_argument("--data-dir")
    p.set_defaults(func=cmd_params_diff)

    from f1sim.cli.report_commands import add_commands as add_report_commands
    add_report_commands(sub)
    from f1sim.cli.export_commands import add_commands as add_export_commands
    add_export_commands(sub)
    from f1sim.cli.sensitivity_commands import add_commands as add_sensitivity_commands
    add_sensitivity_commands(sub)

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
    p = vsub.add_parser("holdout", help="the final evaluation on the holdout races: checks that they can be run, and with --final "
                                         "scores them, once (D-065)")
    p.add_argument("--season", type=int, default=2026)
    p.add_argument("--final", action="store_true", help="score the holdout; refused if it has been scored or the code is not committed")
    p.add_argument("--workers", default="auto", help="worker processes, or auto; results never depend on it")
    p.add_argument("--data-dir")
    p.set_defaults(func=cmd_validate_holdout)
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
