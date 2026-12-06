"""`f1sim strategy show/validate/create` and `f1sim compare` (Stage 6a; DECISIONS.md D-056)."""
from __future__ import annotations

import argparse
import secrets
import time
from pathlib import Path

from f1sim.errors import ConfigError, StrategyValidationError


def _builder(args: argparse.Namespace, seed: int = 0, workers: int = 1):
    from f1sim.config.layers import load_defaults
    from f1sim.data.snapshot import latest_snapshot
    from f1sim.estimation.models import ModelBuilder
    from f1sim.paths import default_data_dir

    settings, _ = load_defaults()
    data_dir = Path(args.data_dir) if args.data_dir else default_data_dir()
    snapshot = latest_snapshot(data_dir, args.season)
    builder = ModelBuilder(snapshot, settings, master_seed=seed, workers=workers)
    builder.check_event(args.event)
    return settings, snapshot, builder


def _validated(strategies, inputs, view) -> None:
    from f1sim.strategy.files import validate

    dry = int(inputs.layers.resolve().get("reg.dry_specs_required").value)
    problems = []
    for st in strategies:
        v = validate(st, inputs.template, dry_specs_required=dry, view=view)
        for w in v.warnings:
            print(f"  note ({st.name}): {w}")
        problems += [f"{st.name}: {e}" for e in v.errors]
    if problems:
        raise StrategyValidationError("invalid strategy: " + "; ".join(problems))


def cmd_strategy_show(args: argparse.Namespace) -> int:
    from f1sim.strategy.files import ENERGY, load_strategy

    st = load_strategy(args.file)
    names = {v: k for k, v in ENERGY.items()}
    print(f"{st.name}  ({Path(st.path).name}, sha256 {st.sha256[:12]})" + (f"  event {st.event}" if st.event else ""))
    if st.description:
        print(f"  {st.description}")
    for cs in st.cars:
        print(f"  {cs.car}: {cs.text}" + (f"  (start age {cs.start_tyre_age_laps})" if cs.start_tyre_age_laps else ""))
        if cs.energy:
            print(f"    energy: {', '.join(names[m] for m in cs.energy)}")
        if cs.contingency:
            print("    contingency: " + ", ".join(f"{k} {v}" for k, v in cs.contingency.items()))
        for k, v in cs.not_modelled.items():
            print(f"    {k}: {v} (not modelled)")
    return 0


def cmd_strategy_validate(args: argparse.Namespace) -> int:
    from f1sim.strategy.files import load_strategy

    st = load_strategy(args.file)
    _, _, builder = _builder(args)
    inputs = builder.build(args.model, args.event)
    _validated([st], inputs, builder.view_at(args.event))
    print(f"{st.name}: valid for {args.event} ({inputs.template.n_laps} laps, compounds "
          f"{', '.join(inputs.template.compounds)})")
    return 0


def cmd_strategy_create(args: argparse.Namespace) -> int:
    from f1sim.strategy.files import load_strategy, parse_stints, strategy_yaml

    cars = {}
    for item in args.car:
        car, sep, stints = item.partition("=")
        if not sep:
            raise ConfigError(f"--car expects DRIVER=STINTS, for example leclerc=MEDIUM@28,HARD; got {item!r}")
        parse_stints(stints)
        cars[car.strip()] = stints.strip()
    out = Path(args.out)
    if out.exists() and not args.force:
        raise ConfigError(f"{out} exists; add --force to replace it")
    out.write_text(strategy_yaml(args.name, cars, event=args.event, description=args.description or ""), encoding="utf-8")
    load_strategy(out)
    print(f"wrote {out}")
    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    from f1sim.cli.main import _positive_int, auto_workers
    from f1sim.estimation.models import CURRENT_MODEL
    from f1sim.experiments.experiment import MODEL_VERSION
    from f1sim.strategy.evaluate import evaluate
    from f1sim.strategy.files import load_strategy
    from f1sim.strategy.report import render

    n = args.simulations
    if n < 2:
        raise ConfigError("-n must be at least 2")
    seed = args.seed if args.seed is not None else secrets.randbelow(2**32)
    workers = auto_workers(n) if args.workers == "auto" else _positive_int(args.workers, "--workers")
    strategies = [load_strategy(f) for f in args.files]
    settings, snapshot, builder = _builder(args, seed, workers)
    t0 = time.perf_counter()
    inputs = builder.build(args.model, args.event)
    _validated(strategies, inputs, builder.view_at(args.event))
    runs = ([None] if not args.no_model_plan else []) + strategies
    if len(runs) < 2 and not args.allow_single:
        raise ConfigError("give at least two strategies to compare (the model's plan counts unless --no-model-plan)")
    t1 = time.perf_counter()
    ev = evaluate(inputs.template, inputs.layers, runs, n_simulations=n, master_seed=seed, workers=workers,
                  confidence=settings.confidence_level)
    t2 = time.perf_counter()
    header = {
        "event": f"{inputs.template.event_name} ({args.event}, {inputs.template.n_laps} laps)",
        "Data": f"snapshot {snapshot.snapshot_id}, the race-start view (only what was known before the start)",
        "Model": f"{args.model}" + (" (the current model)" if args.model == CURRENT_MODEL else "")
                 + f", engine {MODEL_VERSION}; the other cars run the model's plan",
        "Tyre costs": "the engine's lap-time tyre values (R-27: the plans teams chose imply higher wear on softer "
                      "compounds and a value per stop of track position)" if args.model in ("v5b", "v6", "v6b", "v6c")
                      else "the model's own",
        "Run time": f"inputs {t1 - t0:.1f} s, simulations {t2 - t1:.1f} s ({workers} worker(s))",
    }
    text = render(ev, header)
    print(text)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"wrote {args.out}")
    return 0


def add_commands(sub) -> None:
    def common(p):
        p.add_argument("--season", type=int, default=2026)
        p.add_argument("--data-dir")

    st = sub.add_parser("strategy", help="create, show and validate manual strategies (Stage 6a)")
    ssub = st.add_subparsers(dest="strategy_command", required=True)
    p = ssub.add_parser("show", help="print a strategy file")
    p.add_argument("file")
    p.set_defaults(func=cmd_strategy_show)
    p = ssub.add_parser("validate", help="check a strategy against a race and its regulations")
    p.add_argument("file")
    p.add_argument("--event", required=True, help="a completed, non-holdout event id")
    p.add_argument("--model", default="v5b", help="the model that builds the race (default v5b, the current model)")
    common(p)
    p.set_defaults(func=cmd_strategy_validate)
    p = ssub.add_parser("create", help="write a strategy file")
    p.add_argument("--name", required=True)
    p.add_argument("--car", action="append", required=True, metavar="DRIVER=STINTS",
                   help="for example leclerc=MEDIUM@28,HARD (repeatable)")
    p.add_argument("--event")
    p.add_argument("--description")
    p.add_argument("--out", required=True)
    p.add_argument("--force", action="store_true", help="replace an existing file")
    p.set_defaults(func=cmd_strategy_create)

    p = sub.add_parser("compare", help="compare strategies on common random numbers, with paired intervals (Stage 6a)")
    p.add_argument("files", nargs="+", help="strategy files")
    p.add_argument("--event", required=True, help="a completed, non-holdout event id")
    p.add_argument("--model", default="v5b", help="the model that builds the race (default v5b, the current model)")
    p.add_argument("-n", "--simulations", type=int, default=1000)
    p.add_argument("--seed", type=int, help="master seed (default: a random one, printed in the report)")
    p.add_argument("--workers", default="auto")
    p.add_argument("--no-model-plan", action="store_true", help="do not include the model's own plan as the reference")
    p.add_argument("--allow-single", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--out", help="also write the report to this Markdown file")
    common(p)
    p.set_defaults(func=cmd_compare)
