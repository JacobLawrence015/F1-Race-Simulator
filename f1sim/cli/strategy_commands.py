"""`f1sim strategy show/validate/create`, `f1sim compare` and `f1sim optimise` (Stage 6; DECISIONS.md D-056, D-057)."""
from __future__ import annotations

import argparse
import secrets
import sys
import time
from pathlib import Path

from f1sim.errors import ConfigError, StrategyValidationError


def _builder(args: argparse.Namespace, seed: int = 0, workers: int = 1):
    from f1sim.config.layers import load_defaults
    from f1sim.data.snapshot import latest_snapshot
    from f1sim.estimation.models import ModelBuilder, opened_races
    from f1sim.paths import default_data_dir

    settings, _ = load_defaults()
    data_dir = Path(args.data_dir) if args.data_dir else default_data_dir()
    snapshot = latest_snapshot(data_dir, args.season)
    builder = ModelBuilder(snapshot, settings, master_seed=seed, workers=workers, reveal=opened_races(snapshot))
    builder.check_event(args.event)
    if builder.warning():
        print(f"warning: {builder.warning()}", file=sys.stderr)
    return settings, snapshot, builder


def _search_workers(text: str) -> int:
    """Up to 8 processes, leaving two processors free."""
    import os

    from f1sim.cli.main import _positive_int
    return max(1, min(8, (os.cpu_count() or 1) - 2)) if text == "auto" else _positive_int(text, "--workers")


TYRE_CHOICES = {"both": ("lap_time", "plan_choice"), "lap-time": ("lap_time",), "plan-choice": ("plan_choice",)}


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


def _run_facts(inputs) -> dict[str, str]:
    """The header facts brief 14 asks of every report."""
    from f1sim.reporting.header import parameters_text, regulations_text

    params = inputs.layers.resolve()
    return {"Regulations in force": regulations_text(inputs.regulations.issues_in_force),
            "Scenario": "normal: the model as estimated",
            "Parameters": parameters_text(params.status_counts(), len(params), params.share_estimated_or_assumed())}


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
    from f1sim.estimation.models import CURRENT_MODEL
    from f1sim.strategy.files import load_strategy

    st = load_strategy(args.file)
    _, _, builder = _builder(args)
    inputs = builder.build(args.model or CURRENT_MODEL, args.event)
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


def cmd_optimise(args: argparse.Namespace) -> int:
    from datetime import datetime, timezone

    from f1sim.experiments.experiment import MODEL_VERSION
    from f1sim.paths import default_data_dir
    from f1sim.strategy import records
    from f1sim.strategy.environment import TYRE_LABEL, build_environments
    from f1sim.strategy.files import _tyre_sets, load_strategy, to_yaml
    from f1sim.strategy.optimiser import as_strategy, load_settings, optimise, parse_objective
    from f1sim.strategy.report import render_optimisation

    weights = parse_objective(args.objective)
    options = load_settings(max_stops=args.max_stops)
    seed = args.seed if args.seed is not None else secrets.randbelow(2**32)
    workers = _search_workers(args.workers)
    manual = [load_strategy(f) for f in args.manual or []]
    settings, snapshot, builder = _builder(args, seed, workers)
    t0 = time.perf_counter()
    print(f"building {args.event} from its race-start view")
    builder.prefetch(args.event, workers)
    envs = build_environments(builder, args.event, TYRE_CHOICES[args.tyres])
    first = next(iter(envs.values()))
    view = builder.view_at(args.event)
    _validated(manual, first.inputs, view)
    t = first.template
    sets = []
    for i in t.primary_car_indices():
        have = _tyre_sets(view, t.event_id, t.entries[i].driver_id)
        sets.append(None if have is None else
                    {c: int(((have["compound_role"] == c) & have["new"].astype(bool)).sum()) for c in t.compounds})
    t1 = time.perf_counter()
    o = optimise(envs, master_seed=seed, n_simulations=args.simulations, workers=workers, weights=weights, mode=args.mode,
                 manual=manual, settings=options, sets=sets, confidence=settings.confidence_level, progress=print,
                 dry_specs_required=int(first.layers.resolve().get("reg.dry_specs_required").value))
    t2 = time.perf_counter()
    created = datetime.now(timezone.utc).replace(microsecond=0)
    run_id = records.new_id(o, created)
    text = render_optimisation(o, {
        "event": f"{t.event_name} ({args.event}, {t.n_laps} laps)",
        "Data": f"snapshot {snapshot.snapshot_id}, the race-start view (only what was known before the start)",
        "Model": f"{' and '.join(f'{e.model} ({TYRE_LABEL[k]})' for k, e in envs.items())}, engine {MODEL_VERSION}; each rival draws its plan and runs the contingency rules (D-057)",
        **_run_facts(first.inputs),
        "Tyre sets": "checked against your import" if any(x is not None for x in sets) else "not known: every stint is assumed to have a new set",
        "Run time": f"inputs {t1 - t0:.0f} s, search and evaluation {t2 - t1:.0f} s ({workers} worker(s))",
        "Stored as": "not stored" if args.no_store else f"`{run_id}`",
    })
    print()
    print(text)
    if not args.no_store:
        path = records.store(o, records.optimisations_root(Path(args.data_dir) if args.data_dir else default_data_dir()), text,
                             created=created, workers=workers, timings_s={"inputs": round(t1 - t0, 2), "search": round(t2 - t1, 2)})
        print(f"stored in {path}\none of its races: f1sim inspect {run_id} --strategy {o.best(next(iter(envs)))!r} --pick median")
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"wrote {args.out}")
    if args.save_best:
        folder = Path(args.save_best)
        folder.mkdir(parents=True, exist_ok=True)
        picks = {f"best-{k.replace('_', '-')}": o.best(k) for k in envs}
        if len(envs) > 1:
            picks["smallest-worst-case"] = o.robust()
        for label, name in picks.items():
            st = as_strategy(f"{args.event}-{label}", o.candidates[name], first,
                             f"{name} of f1sim optimise, seed {seed}, objective {args.objective}")
            out = folder / f"{st.name}.yaml"
            if out.exists() and not args.force:
                raise ConfigError(f"{out} exists; add --force to replace it")
            out.write_text(to_yaml(st), encoding="utf-8")
            print(f"wrote {out}")
    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    from f1sim.experiments.experiment import MODEL_VERSION
    from f1sim.strategy.environment import TYRE_LABEL, build_environments
    from f1sim.strategy.evaluate import evaluate
    from f1sim.strategy.files import load_strategy
    from f1sim.strategy.pool import RacePool, candidate_of, evaluate_candidates, plan_of
    from f1sim.reporting.style import IMAGE_FORMATS, save
    from f1sim.strategy.report import render

    n = args.simulations
    if n < 2:
        raise ConfigError("-n must be at least 2")
    seed = args.seed if args.seed is not None else secrets.randbelow(2**32)
    workers = _search_workers(args.workers)
    strategies = [load_strategy(f) for f in args.files]
    if len(strategies) + (not args.no_model_plan) < 2:
        raise ConfigError("give at least two strategies to compare (the model's plan counts unless --no-model-plan)")
    settings, snapshot, builder = _builder(args, seed, workers)
    t0 = time.perf_counter()
    builder.prefetch(args.event, workers)
    data = f"snapshot {snapshot.snapshot_id}, the race-start view (only what was known before the start)"
    if args.plot and Path(args.plot).suffix.lower().lstrip(".") not in IMAGE_FORMATS:
        raise ConfigError(f"--plot writes {' or '.join(IMAGE_FORMATS)}, not {args.plot!r}")
    texts, panels, facts = [], {}, {}

    def add(ev, inputs, model: str, tyres: str, built: float, done: float) -> None:
        template = inputs.template
        panels[tyres] = ev
        facts.update({"Event": f"{template.event_name} ({args.event})", "Data": data, "Model": model, **_run_facts(inputs),
                      "Simulations": f"{n:,} per strategy, master seed {seed}"})
        texts.append(render(ev, {
            "event": f"{template.event_name} ({args.event}, {template.n_laps} laps)", "Data": data, "Model": model,
            **_run_facts(inputs), "Tyre costs": tyres, "Run time": f"inputs {built:.1f} s, simulations {done:.1f} s ({workers} worker(s))"}))

    if args.model:                                    # exactly that model, every rival on its plan (Stage 6a)
        inputs = builder.build(args.model, args.event)
        _validated(strategies, inputs, builder.view_at(args.event))
        t1 = time.perf_counter()
        ev = evaluate(inputs.template, inputs.layers, ([] if args.no_model_plan else [None]) + strategies,
                      n_simulations=n, master_seed=seed, workers=workers, confidence=settings.confidence_level)
        add(ev, inputs, f"{args.model}, engine {MODEL_VERSION}; the other cars run the model's plan", "the model's own",
            t1 - t0, time.perf_counter() - t1)
    else:
        envs = build_environments(builder, args.event, TYRE_CHOICES[args.tyres])
        _validated(strategies, next(iter(envs.values())).inputs, builder.view_at(args.event))
        t1 = time.perf_counter()
        with RacePool({k: (e.template, e.layers.resolve()) for k, e in envs.items()}, workers) as pool:
            for k, env in envs.items():
                t2 = time.perf_counter()
                ref = tuple(plan_of(c) for c in env.reference.cars)
                named = {} if args.no_model_plan else {env.reference.name: ref}
                named.update({st.name: candidate_of(st, env.template, ref) for st in strategies})
                if len(named) != len(strategies) + (not args.no_model_plan):
                    raise ConfigError("two strategies have the same name")
                ev = evaluate_candidates(pool, k, env.template, named, n, seed, settings.confidence_level)
                add(ev, env.inputs, f"{env.model}, engine {MODEL_VERSION}; each rival draws its plan and runs the "
                    "contingency rules (D-057)", f"{TYRE_LABEL[k]} (R-27)", t1 - t0, time.perf_counter() - t2)
    text = "\n".join(texts)
    print(text)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"wrote {args.out}")
    if args.plot:
        from f1sim.reporting import charts

        header = [f"- **{k}:** {v}" for k, v in facts.items()]
        event = facts["Event"].split(" (")[0]
        ref = next(iter(panels.values())).names[0]
        print(f"wrote {save(charts.strategies(panels, ref, event, header, False), Path(args.plot), f'Strategies: {event}', header)}")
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
    p.add_argument("--event", required=True, help="the id of a completed race")
    p.add_argument("--model", help="the model that builds the race (default: the current model)")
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

    p = sub.add_parser("optimise", help="search for the Ferrari cars' strategies and compare them with yours (Stage 6b)")
    p.add_argument("--event", required=True, help="the id of a completed race")
    p.add_argument("--manual", nargs="+", metavar="FILE", help="strategy files to evaluate alongside")
    p.add_argument("--objective", default="points", help="points, win, podium, or weights such as points=1,win=10 (default points)")
    p.add_argument("--mode", choices=("joint", "independent"), default="joint", help="optimise the two cars together (default) or each on its own")
    p.add_argument("--tyres", choices=tuple(TYRE_CHOICES), default="both", help="tyre costs to score under (R-27; default both)")
    p.add_argument("-n", "--simulations", type=int, default=1000, help="simulations per strategy in the final evaluation")
    p.add_argument("--seed", type=int, help="master seed (default: a random one, printed in the report)")
    p.add_argument("--workers", default="auto", help="worker processes, or auto (up to 8, leaving 2 free); results never depend on it")
    p.add_argument("--max-stops", type=int, choices=(1, 2))
    p.add_argument("--out", help="also write the report to this Markdown file")
    p.add_argument("--save-best", metavar="DIR", help="write the best strategies as strategy files here")
    p.add_argument("--force", action="store_true", help="replace existing files in --save-best")
    p.add_argument("--no-store", action="store_true", help="do not save the run under <data>/optimisations")
    common(p)
    p.set_defaults(func=cmd_optimise)

    p = sub.add_parser("compare", help="compare strategies on common random numbers, with paired intervals (Stage 6a)")
    p.add_argument("files", nargs="+", help="strategy files")
    p.add_argument("--event", required=True, help="the id of a completed race")
    p.add_argument("--tyres", choices=tuple(TYRE_CHOICES), default="both", help="tyre costs to score under (R-27; default both)")
    p.add_argument("--model", help="run exactly this model instead, with every rival on its common plan (as in Stage 6a)")
    p.add_argument("-n", "--simulations", type=int, default=1000)
    p.add_argument("--seed", type=int, help="master seed (default: a random one, printed in the report)")
    p.add_argument("--workers", default="auto")
    p.add_argument("--no-model-plan", action="store_true", help="do not include the model's own plan as the reference")
    p.add_argument("--out", help="also write the report to this Markdown file")
    p.add_argument("--plot", metavar="FILE", help="also draw the comparison to this PNG or SVG file")
    common(p)
    p.set_defaults(func=cmd_compare)
