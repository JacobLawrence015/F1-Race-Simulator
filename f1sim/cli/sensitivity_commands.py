"""`f1sim sensitivity`: which estimated and assumed parameters change the outcome (brief 8; DECISIONS.md D-063)."""
from __future__ import annotations

import argparse
import copy
import secrets
from pathlib import Path

from f1sim.errors import ConfigError


def cmd_sensitivity(args: argparse.Namespace) -> int:
    from f1sim.cli.inputs import load_inputs
    from f1sim.cli.main import _positive_int
    from f1sim.cli.report_commands import emit
    from f1sim.cli.strategy_commands import _search_workers
    from f1sim.experiments.experiment import MODEL_VERSION
    from f1sim.reporting import style
    from f1sim.reporting.header import parameters_text, regulations_text
    from f1sim.reporting.sensitivity import render, sensitivity_chart
    from f1sim.validation.sensitivity import analyse, load_steps

    if args.plot and Path(args.plot).suffix.lower().lstrip(".") not in style.IMAGE_FORMATS:
        raise ConfigError(f"--plot writes {' or '.join(style.IMAGE_FORMATS)}, not {args.plot!r}")
    if args.strategy and args.model:
        raise ConfigError("--strategy is compared with the model's plan in the race strategies are scored in; leave --model out")
    seed = args.seed if args.seed is not None else secrets.randbelow(2**32)
    workers = _search_workers(args.workers)
    inputs = load_inputs(args, workers=workers, seed=seed)
    n = _positive_int(args.simulations, "-n") if args.simulations is not None else inputs.settings.n_simulations
    arms = [(inputs.template, inputs.layers)]
    if args.strategy:
        plain = copy.copy(args)
        plain.strategy = None
        if args.event:
            plain.tyres = args.tyres or "lap-time"
        other = load_inputs(plain, workers=workers, seed=seed)
        arms.append((other.template, other.layers))
    result = analyse(arms, load_steps(args.steps), n_simulations=n, master_seed=seed, workers=workers,
                     confidence=inputs.settings.confidence_level, only=args.only, progress=print)
    params = inputs.layers.resolve()
    facts = [
        f"- **Event:** {inputs.template.event_name} (`{inputs.template.event_id}`), {inputs.template.grid_kind} grid",
        f"- **Data snapshot:** `{inputs.template.dataset_id}`",
        f"- **Race:** {inputs.describe}; engine {MODEL_VERSION}",
        f"- **Regulations in force:** {regulations_text(inputs.regulations.issues_in_force)}",
        f"- **Scenario:** {args.scenario_label}",
        f"- **Parameters:** {parameters_text(params.status_counts(), len(params), params.share_estimated_or_assumed())}",
        f"- **Simulations:** {n:,} per setting, master seed {seed}; every setting has the same random numbers",
    ]
    gain = inputs.name.removeprefix(f"{args.event or 'demo'}-") if args.strategy else None
    emit(render(result, facts, inputs.template, gain=gain, top=args.top), args.out)
    if args.csv:
        result.table().to_csv(args.csv, index=False)
        print(f"wrote {args.csv}")
    if args.plot:
        fig = sensitivity_chart(result, inputs.template, facts, gain=gain, top=args.top)
        print(f"wrote {style.save(fig, Path(args.plot), f'Sensitivity: {inputs.template.event_name}', facts)}")
    return 0


def add_commands(sub) -> None:
    from f1sim.cli.inputs import add_arguments

    p = sub.add_parser("sensitivity", help="which estimated and assumed parameters change the primary team's points, or a "
                                           "strategy's gain (Stage 8)")
    add_arguments(p)
    p.add_argument("-n", "--simulations", type=int, help="simulations per setting (default from config, 1000)")
    p.add_argument("--seed", type=int, help="master seed (default: a random one, printed)")
    p.add_argument("--workers", default="auto", help="worker processes, or auto; results never depend on it")
    p.add_argument("--only", metavar="TEXT", help="only parameters with this text in their name")
    p.add_argument("--steps", metavar="FILE.yaml", help="step sizes (default config/sensitivity.yaml)")
    p.add_argument("--top", type=int, default=15, help="parameters listed one by one (default 15)")
    p.add_argument("--out", metavar="FILE.md", help="also write the report")
    p.add_argument("--csv", metavar="FILE.csv", help="also write every row")
    p.add_argument("--plot", metavar="FILE.png", help="also draw it (png or svg)")
    p.add_argument("--data-dir")
    p.set_defaults(func=cmd_sensitivity)
