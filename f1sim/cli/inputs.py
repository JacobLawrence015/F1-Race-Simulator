"""What `f1sim simulate` and `f1sim params` work on: the demo, or a completed 2026 race (DECISIONS.md D-058).

`--event ID` alone builds the current model's forecast of the race (`--model` picks another), from the
race-start view. `--strategy FILE` or `--tyres` instead builds the race strategies are scored in (D-057): rivals
draw their plans and react to Safety Cars, under one set of tyre costs. `--model` with `--strategy` keeps
exactly that model's race. Holdout races are refused.
"""
from __future__ import annotations

import argparse
import dataclasses
import sys
from dataclasses import dataclass
from pathlib import Path

from f1sim.cli.grid_commands import HELP as GRID_HELP, apply_grid
from f1sim.config.layers import LayeredParameters, Settings, load_defaults, parse_override
from f1sim.config.regulations_loader import RegulationSet
from f1sim.errors import ConfigError
from f1sim.models.params import Origin, Status
from f1sim.models.template import RaceTemplate

TYRES = {"lap-time": "lap_time", "plan-choice": "plan_choice"}


@dataclass(frozen=True)
class RunInputs:
    settings: Settings
    template: RaceTemplate
    layers: LayeredParameters
    regulations: RegulationSet
    name: str                        # the default experiment name
    describe: str                    # one line: which race this is
    model: str | None = None         # the estimation model; None for the demo


def add_arguments(p: argparse.ArgumentParser) -> None:
    race = p.add_mutually_exclusive_group()
    race.add_argument("--demo", action="store_true", help="use the labelled synthetic demo dataset")
    race.add_argument("--event", metavar="ID", help="a completed 2026 race, for example 2026-19-rodriguez")
    p.add_argument("--model", help="with --event: run exactly this model (default: the current model)")
    p.add_argument("--strategy", metavar="FILE", help="a strategy file for the primary team's cars")
    p.add_argument("--tyres", choices=tuple(TYRES),
                   help="with --event: the race strategies are scored in, under these tyre costs (R-27; the default with "
                        "--strategy is lap-time)")
    p.add_argument("--set", action="append", metavar="NAME=VALUE", help="override a parameter (repeatable)")
    p.add_argument("--primary-drivers", metavar="A,B", help="with --demo: driver ids to report in detail (default from config)")
    p.add_argument("--scenario", default="normal", help="clean, normal, high-risk, or a scenario YAML file (default normal; D-055)")
    p.add_argument("--grid", metavar="GRID", help=GRID_HELP)
    p.add_argument("--season", type=int, default=2026)


def _data_dir(args: argparse.Namespace) -> Path:
    from f1sim.paths import default_data_dir

    return Path(args.data_dir) if getattr(args, "data_dir", None) else default_data_dir()


def _validated(strategy, template: RaceTemplate, layers: LayeredParameters, view) -> None:
    from f1sim.errors import StrategyValidationError
    from f1sim.strategy.files import validate

    v = validate(strategy, template, dry_specs_required=int(layers.resolve().get("reg.dry_specs_required").value), view=view)
    for w in v.warnings:
        print(f"note ({strategy.name}): {w}", file=sys.stderr)
    if v.errors:
        raise StrategyValidationError(f"invalid strategy {strategy.name}: " + "; ".join(v.errors))


def on_strategy_race(env, strategy=None) -> tuple[RaceTemplate, LayeredParameters]:
    """A strategy environment (D-057) as one experiment's inputs: the primary cars on the strategy, and any it does
    not name on the reference plan. The races are those `f1sim compare` runs for that strategy."""
    from f1sim.strategy.files import apply_to, car_id_of

    named = {car_id_of(env.template, c.car) for c in strategy.cars} if strategy is not None else set()
    rest = tuple(c for c in env.reference.cars if car_id_of(env.template, c.car) not in named)
    template, layers = env.template, env.layers
    if rest:                                       # the model's choice, so it is not labelled as yours
        template, layers = apply_to(dataclasses.replace(env.reference, cars=rest), template, layers)
        layers = layers.with_overrides(
            p if p.name in {q.name for q in env.layers.overrides} else dataclasses.replace(
                p, status=Status.ASSUMED, origin=Origin.DEFAULT, source="strategy.environment:reference",
                evidence="the model's common plan with the rivals' contingency rules (D-057)") for p in layers.overrides)
    if strategy is not None:
        template, layers = apply_to(strategy, template, layers)
    return template, layers


def _event_inputs(args: argparse.Namespace, workers: int, seed: int) -> tuple[Settings, RaceTemplate, LayeredParameters, RegulationSet, str, str, str, object]:
    from f1sim.data.snapshot import latest_snapshot
    from f1sim.estimation.models import CURRENT_MODEL, ModelBuilder, opened_races
    from f1sim.strategy.environment import TYRE_LABEL, build_environments
    from f1sim.strategy.files import apply_to, load_strategy

    if args.model and args.tyres:
        raise ConfigError("--model runs exactly that model and --tyres the race strategies are scored in: give one of them")
    settings, _ = load_defaults()
    strategy = load_strategy(args.strategy) if args.strategy else None
    snapshot = latest_snapshot(_data_dir(args), args.season)
    builder = ModelBuilder(snapshot, settings, master_seed=seed, workers=workers, reveal=opened_races(snapshot))
    builder.check_event(args.event)
    if builder.warning():
        print(f"warning: {builder.warning()}", file=sys.stderr)
    builder.prefetch(args.event, workers)
    view = builder.view_at(args.event)
    if args.tyres or (strategy is not None and not args.model):
        key = TYRES[args.tyres or "lap-time"]
        env = build_environments(builder, args.event, (key,))[key]
        if strategy is not None:
            _validated(strategy, env.template, env.layers, view)
        template, layers = on_strategy_race(env, strategy)
        return (settings, template, layers, env.inputs.regulations, strategy.name if strategy else f"{env.model}-varied-rivals",
                f"the race strategies are scored in: model {env.model} ({TYRE_LABEL[key]}), rivals draw their plans and run the "
                f"contingency rules (D-057)", env.model, view)
    model = args.model or CURRENT_MODEL
    inputs = builder.build(model, args.event)
    template, layers = inputs.template, inputs.layers
    if strategy is not None:
        _validated(strategy, template, layers, view)
        template, layers = apply_to(strategy, template, layers)
    return (settings, template, layers, inputs.regulations, strategy.name if strategy else model,
            f"model {model}" + (" (the current model)" if model == CURRENT_MODEL else ""), model, view)


def load_inputs(args: argparse.Namespace, *, workers: int = 1, seed: int = 0) -> RunInputs:
    from f1sim.demo import load_demo

    model = view = None
    if args.event:
        if args.primary_drivers:
            raise ConfigError("--primary-drivers works only with --demo")
        settings, template, layers, regulations, name, describe, model, view = _event_inputs(args, workers, seed)
        name = f"{args.event}-{name}"
    elif args.demo:
        if args.model or args.tyres:
            raise ConfigError("--model and --tyres need --event")
        settings, defaults = load_defaults()
        drivers = tuple(d.strip() for d in args.primary_drivers.split(",")) if args.primary_drivers else None
        demo = load_demo(settings, defaults, primary_driver_ids=drivers)
        template, layers, regulations, name, describe = demo.template, demo.layers, demo.regulations, "demo", "the synthetic demo"
        if args.strategy:
            from f1sim.strategy.files import apply_to, load_strategy

            strategy = load_strategy(args.strategy)
            _validated(strategy, template, layers, None)
            template, layers = apply_to(strategy, template, layers)
            name = f"demo-{strategy.name}"
    else:
        raise ConfigError("choose a race: --event ID (`f1sim event list` shows them) or --demo, the synthetic dataset")
    template = apply_grid(template, args.grid, view)
    if args.grid and args.grid != "official":
        name, describe = f"{name}-grid-{template.grid_kind}", f"{describe}, {template.grid_kind} grid"
    overrides = [parse_override(text, layers.resolve()) for text in (args.set or [])]
    names = {p.name for p in overrides}
    if len(names) != len(overrides):
        raise ConfigError("the same parameter is set twice with --set")
    layers = layers.with_overrides([p for p in layers.overrides if p.name not in names] + overrides)
    return RunInputs(settings, template, _with_scenario(args, layers), regulations, name, describe, model)


def _with_scenario(args: argparse.Namespace, layers: LayeredParameters) -> LayeredParameters:
    """Apply `--scenario` (D-055); remember its label for the experiment manifest."""
    from f1sim.experiments.scenarios import apply_scenario, load_scenario

    scenario = load_scenario(args.scenario or "normal")
    layers, changed = apply_scenario(layers, scenario)
    args.scenario_label = scenario.label + (f"; {len(changed)} parameter(s) changed" if scenario.name != "normal" else "")
    if scenario.name != "normal" and not changed:
        print(f"note: scenario {scenario.name} changes nothing here: these inputs have none of its parameters", file=sys.stderr)
    return layers
