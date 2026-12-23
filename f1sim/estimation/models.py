"""Any model's inputs for a race, walk-forward (shared by the backtest and the strategy tools, Stage 6a).

For race k, every model is built from race k's own race-start view and the facts of the earlier completed
non-holdout races, read through that same view. Facts per earlier race are computed once and cached. The
holdout (P-005, D-037) is excluded from every view.
"""
from __future__ import annotations

import multiprocessing as mp
from datetime import datetime
from functools import partial
from typing import Callable

from f1sim.config.layers import Settings
from f1sim.data.asof import DataView
from f1sim.data.history import missing_history
from f1sim.data.snapshot import Snapshot, holdout_opened, holdout_rounds
from f1sim.errors import ConfigError, LeakageError
from f1sim.estimation.history import FactsCache, race_facts
from f1sim.estimation.prerace import PreRace, read_prerace
from f1sim.estimation.v0 import build_inputs, load_v0_config
from f1sim.estimation.v1 import VARIANTS as V1_VARIANTS
from f1sim.estimation.v1 import build_inputs_v1, load_v1_config
from f1sim.estimation.v2 import VARIANTS as V2_VARIANTS
from f1sim.estimation.v2 import IncidentFactsCache, build_inputs_v2, load_v2_config
from f1sim.estimation.v3 import VARIANTS as V3_VARIANTS
from f1sim.estimation.v3 import PassFactsCache, StopFactsCache, build_inputs_v3, load_v3_config
from f1sim.estimation.v4 import VARIANTS as V4_VARIANTS
from f1sim.estimation.v4 import StrategyFactsCache, build_inputs_v4, load_v4_config
from f1sim.estimation.v5 import VARIANTS as V5_VARIANTS
from f1sim.estimation.v5 import ChoiceFactsCache, build_inputs_v5, load_v5_config, neutral_costs
from f1sim.estimation.v6 import VARIANTS as V6_VARIANTS
from f1sim.estimation.v6 import build_inputs_v6, load_v6_config
from f1sim.estimation.v7 import BASE as V7_BASE
from f1sim.estimation.v7 import VARIANTS as V7_VARIANTS
from f1sim.estimation.v7 import load_v7_config, with_pace_errors
from f1sim.estimation.weather import WeatherFactsCache
import numpy as np

from f1sim.models.params import parse_utc

MODELS = ("v0",) + tuple(V1_VARIANTS) + tuple(V2_VARIANTS) + tuple(V3_VARIANTS) + tuple(V4_VARIANTS) + \
    tuple(V5_VARIANTS) + tuple(V6_VARIANTS) + tuple(V7_VARIANTS)
CURRENT_MODEL = "v7b"    # D-064: your choice at the Stage 8a checkpoint; before it v5b (D-054)

ViewFactory = Callable[..., DataView]


def race_seed(master_seed: int, round_: int) -> int:
    seq = np.random.SeedSequence(master_seed, spawn_key=(0xBAC7, round_))
    return int(seq.generate_state(1, dtype=np.uint32)[0])


def holdout_event_ids(snapshot: Snapshot, at: datetime) -> set[str]:
    ev = DataView(snapshot, at).table("events")
    rounds = holdout_rounds(int(snapshot.manifest["season"]))
    flagged = set(ev.loc[ev["holdout"].fillna(False).astype(bool), "event_id"])
    return flagged | set(ev.loc[ev["round"].isin(rounds), "event_id"])


def holdout_races(snapshot: Snapshot) -> tuple[list[str], list[str]]:
    """The completed holdout races, and those still without data, in round order."""
    at = parse_utc(snapshot.manifest["created"])
    held = holdout_event_ids(snapshot, at)
    ev = DataView(snapshot, at, exclude_events=held).table("events").sort_values("round")        # the schedule only
    ev = ev[ev["event_id"].isin(held)]
    done = ev["completed"].fillna(False).astype(bool)
    return list(ev.loc[done, "event_id"]), list(ev.loc[~done, "event_id"])


def opened_races(snapshot: Snapshot) -> tuple[str, ...]:
    """The holdout races a command may forecast (`ModelBuilder(reveal=...)`): the completed ones, once the holdout has been
    opened (D-069). They stay hidden from each other and from every other race's model."""
    return tuple(holdout_races(snapshot)[0]) if holdout_opened(int(snapshot.manifest["season"])) else ()


class ModelBuilder:
    """Builds `build(model, event_id)` for the completed non-holdout races of a snapshot. `reveal` names holdout races that
    may be built too, for the final evaluation (D-065) or since they were opened (`opened_races`, D-069): each from the earlier
    non-holdout races, and hidden from the others."""

    def __init__(self, snapshot: Snapshot, settings: Settings, *, master_seed: int = 0, workers: int = 1,
                 view_factory: ViewFactory = DataView, reveal: tuple[str, ...] = ()) -> None:
        self.snapshot, self.settings, self.view_factory = snapshot, settings, view_factory
        self.reveal = frozenset(reveal)
        self.scoring_at = parse_utc(snapshot.manifest["created"])
        self.holdout = holdout_event_ids(snapshot, self.scoring_at)
        ev = DataView(snapshot, self.scoring_at, exclude_events=self.holdout).table("events").sort_values("round")
        self.events = ev
        done = ev[ev["completed"].fillna(False).astype(bool) & ~ev["event_id"].isin(self.holdout)]
        self.candidates = list(done["event_id"])
        self.start_of = dict(zip(ev["event_id"], ev["race_start"]))
        self.round_of = dict(zip(ev["event_id"], ev["round"].astype(int)))
        self.cfg0, self.cfg1, self.cfg2 = load_v0_config(), load_v1_config(), load_v2_config()
        self.cfg3, self.cfg4, self.cfg5, self.cfg6 = load_v3_config(), load_v4_config(), load_v5_config(), load_v6_config()
        self.cfg7 = load_v7_config()
        self._pre: dict[str, PreRace] = {}
        self.facts = FactsCache()
        self.incidents = IncidentFactsCache()
        self.stops = StopFactsCache()
        self.passes = PassFactsCache(self._v2_inputs_for, lambda e: race_seed(master_seed, 1000 + self.round_of[e]),
                                     int(self.cfg3.a("calibration_simulations")), workers)
        self.strategies = StrategyFactsCache()
        self.choices = ChoiceFactsCache(neutral_costs(self.cfg2), self.cfg1.min_stint_laps, self.cfg1.max_stops)
        self.weather = WeatherFactsCache()

    def warning(self) -> str | None:
        """What a user should know about the data behind every model built here (None: nothing)."""
        return missing_history(DataView(self.snapshot, self.scoring_at).raw_root)

    def check_event(self, event_id: str) -> None:
        if event_id in self.reveal:
            return
        if event_id in self.holdout:
            raise LeakageError(f"{event_id} is in the frozen holdout (P-005, D-037) and is not open in snapshot {self.snapshot.snapshot_id}")
        if event_id not in self.candidates:
            raise ConfigError(f"{event_id} is not a completed race in snapshot {self.snapshot.snapshot_id}")

    def view_at(self, event_id: str) -> DataView:
        return self.view_factory(self.snapshot, self.start_of[event_id].to_pydatetime(),
                                 exclude_events=self.holdout - (self.reveal & {event_id}))

    def prerace(self, event_id: str) -> PreRace:
        if event_id not in self._pre:
            self._pre[event_id] = read_prerace(self.view_at(event_id), event_id)
        return self._pre[event_id]

    def earlier(self, event_id: str) -> list[str]:
        return [e for e in self.candidates if self.round_of[e] < self.round_of[event_id]]

    def prefetch(self, event_id: str, workers: int) -> None:
        """Fit the earlier races in parallel (each takes seconds of cross-validation, independent of the others).
        The facts are the same as `build` would compute one by one."""
        todo = [e for e in self.earlier(event_id) if e not in self.facts]
        if workers < 2 or len(todo) < 2:
            return
        fit = partial(race_facts, self.view_at(event_id), settings=self.facts.settings)
        with mp.get_context("spawn").Pool(min(workers, len(todo))) as pool:
            for e, facts in zip(todo, pool.imap(fit, todo)):
                self.facts.put(e, facts)

    def _v2_inputs_for(self, event_id: str):
        """Model v2's inputs for an earlier race, from that race's own race-start view (for calibration)."""
        v = self.view_at(event_id)
        before = self.earlier(event_id)
        return build_inputs_v2(v, self.prerace(event_id), self.settings, [self.facts.get(v, e) for e in before],
                               [self.incidents.get(v, e) for e in before], config_v1=self.cfg1, config=self.cfg2)

    def build(self, model: str, event_id: str, *, view: DataView | None = None, pre: PreRace | None = None):
        if model not in MODELS:
            raise ConfigError(f"unknown model {model!r}; known: {', '.join(MODELS)}")
        view = view or self.view_at(event_id)
        pre = pre or self.prerace(event_id)
        s = self.settings
        if model == "v0":
            return build_inputs(view, pre, s, config=self.cfg0)
        earlier = self.earlier(event_id)
        history = [self.facts.get(view, e) for e in earlier]       # earlier races, through race k's view
        if model in V7_VARIANTS:
            return with_pace_errors(self.build(V7_BASE[model], event_id, view=view, pre=pre), history, config_v1=self.cfg1, config=self.cfg7, variant=model)
        if model in V6_VARIANTS:
            return build_inputs_v6(view, pre, s, history, [self.incidents.get(view, e) for e in earlier],
                                   [self.choices.get(view, e) for e in earlier], [self.weather.get(view, e) for e in earlier],
                                   config_v1=self.cfg1, config_v2=self.cfg2, config_v5=self.cfg5, config_v4=self.cfg4,
                                   config=self.cfg6, variant=model)
        if model in V5_VARIANTS:
            return build_inputs_v5(view, pre, s, history, [self.incidents.get(view, e) for e in earlier],
                                   [self.choices.get(view, e) for e in earlier], config_v1=self.cfg1, config_v2=self.cfg2,
                                   config=self.cfg5, config_v4=self.cfg4, variant=model)
        if model in V4_VARIANTS:
            strategies = [self.strategies.get(view, e) for e in earlier] if V4_VARIANTS[model][0] else []
            return build_inputs_v4(view, pre, s, history, [self.incidents.get(view, e) for e in earlier], strategies,
                                   config_v1=self.cfg1, config_v2=self.cfg2, config=self.cfg4, variant=model)
        if model in V3_VARIANTS:
            passes = [self.passes.get(view, e) for e in earlier] if V3_VARIANTS[model][0] else []
            return build_inputs_v3(view, pre, s, history, [self.incidents.get(view, e) for e in earlier],
                                   [self.stops.get(view, e) for e in earlier], passes, config_v1=self.cfg1,
                                   config_v2=self.cfg2, config=self.cfg3, variant=model)
        if model in V2_VARIANTS:
            return build_inputs_v2(view, pre, s, history, [self.incidents.get(view, e) for e in earlier],
                                   config_v1=self.cfg1, config=self.cfg2, variant=model)
        return build_inputs_v1(view, pre, s, history, config=self.cfg1, variant=model)

    def config_record(self) -> dict:
        """The configuration that a backtest's or a strategy run's hash covers."""
        c = self
        return {
            "v0": c.cfg0.assumed, "v1": {"assumed": c.cfg1.assumed, "priors": c.cfg1.priors,
                                         "strategy": [c.cfg1.min_stint_laps, c.cfg1.max_stops]},
            "v2": {"assumed": c.cfg2.assumed, "priors": c.cfg2.priors,
                   "durations": {k: list(v) for k, v in c.cfg2.default_durations.items()}},
            "v3": {"assumed": c.cfg3.assumed, "priors": c.cfg3.priors, "delays": list(c.cfg3.default_delays)},
            "v4": {"assumed": c.cfg4.assumed, "priors": c.cfg4.priors},
            "v5": {"assumed": c.cfg5.assumed, "priors": c.cfg5.priors},
            "v6": {"assumed": c.cfg6.assumed}, "v7": {"assumed": c.cfg7.assumed},
        }
