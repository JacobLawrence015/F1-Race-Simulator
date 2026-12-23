"""The race a strategy is scored in (MATHS.md 16; DECISIONS.md D-057).

The current model (v7b) puts every car on one common plan, followed exactly. That is fine for a forecast and
wrong for judging a strategy: all the rivals would stop on the same lap and none would react to a Safety Car.
A strategy is therefore scored against rivals that behave as the 2026 evidence says (brief 10.5):

- **each rival draws its plan** per simulation from the plan-choice model (`strategy.menu`, D-054);
- **each rival runs the contingency rules** of model v4 (D-053), which reproduce how often cars pit under a
  Safety Car (53% against a real 54%) and a VSC (10% against 14%);
- **a team's second car waits** behind the first when both stop on one lap (`pit.queue_buffer_s`, D-052).

Everything else is the current model's. **Two sets of tyre costs** (R-27):
- `lap_time`: the lap-time fit's offsets and wear (model v7b);
- `plan_choice`: those fitted to the plans teams chose (model v7d).

They disagree about how fast softs wear, and neither is settled, so strategies are scored under both.

**The reference** is the model's common plan with the rivals' contingency rules, for both Ferrari cars.
"""
from __future__ import annotations

from dataclasses import dataclass

from f1sim.config.layers import LayeredParameters
from f1sim.errors import ConfigError
from f1sim.estimation.models import ModelBuilder
from f1sim.estimation.v5 import V5Inputs, _replace
from f1sim.models.params import Layer, Origin, Param, Status
from f1sim.models.template import RaceTemplate
from f1sim.strategy.files import CONTINGENCY, CarStrategy, Strategy

TYRES = ("lap_time", "plan_choice")
TYRE_LABEL = {"lap_time": "lap-time tyre costs", "plan_choice": "plan-choice tyre costs"}
MODEL_OF = {"lap_time": "v7b", "plan_choice": "v7d"}      # v5b and v5 before D-064
REFERENCE = "model plan"


@dataclass(frozen=True)
class Environment:
    tyres: str
    template: RaceTemplate
    layers: LayeredParameters
    inputs: V5Inputs
    rules: dict                    # the rivals' contingency rules, in the strategy-file fields
    reference: Strategy
    model: str                     # the estimation model


def rival_rules(layers: LayeredParameters) -> dict:
    """The race-wide contingency rules as strategy-file fields."""
    values = {p.name: p.value for p in layers.resolve() if p.name.startswith("policy.")}
    return {name: values[f"policy.{field}"] for name, field in CONTINGENCY.items() if f"policy.{field}" in values}


def build_environments(builder: ModelBuilder, event_id: str, tyres: tuple[str, ...] = TYRES, models: dict[str, str] | None = None) -> dict[str, Environment]:
    """`models`: the model for each set of tyre costs, for a stored run made with others than today's (`MODEL_OF`)."""
    models = {**MODEL_OF, **(models or {})}
    unknown = [t for t in tyres if t not in TYRES]
    if unknown or not tyres:
        raise ConfigError(f"tyre costs must be among {', '.join(TYRES)}; got {', '.join(unknown) or 'none'}")
    drawn = builder.build("v5c", event_id)
    rivals = [p for p in (*drawn.layers.defaults, *drawn.layers.estimated)
              if p.name.startswith("policy.") or p.name in ("strategy.menu", "strategy.menu_weight")]
    queue = builder.cfg3
    rivals.append(Param("pit.queue_buffer_s", queue.a("queue_buffer_s"), "s", Status.ASSUMED, Origin.DEFAULT, Layer.DEFAULT,
                        f"{queue.source}#queue_buffer_s", evidence=queue.assumed["queue_buffer_s"]["why"]))
    out = {}
    for t in tyres:
        inputs = builder.build(models[t], event_id)
        layers = _replace(inputs.layers, rivals)
        rules = rival_rules(layers)
        template = inputs.template
        specs = {s.car_id: s for s in template.strategies}
        cars = tuple(CarStrategy(car, tuple((s.compound, s.end_lap) for s in specs[car].stints), contingency=dict(rules))
                     for car in (template.car_ids[i] for i in template.primary_car_indices()))
        out[t] = Environment(t, template, layers, inputs, rules,
                             Strategy(REFERENCE, "the model's common plan, with the rivals' contingency rules",
                                      event_id, cars, "", ""), models[t])
    return out
