"""Walk-forward backtest (brief section 15; MATHS.md 17; DECISIONS.md D-037 to D-041, D-046).

For each completed, non-holdout race k, in round order:
1. **Predict.** A `DataView` with `as_of` = race k's start, and with the holdout events excluded,
   is the only thing the prediction code receives. From it, the code reads:
   - the pre-race facts;
   - each model's template and parameters, where model v1 learns from the earlier races' facts read
     through the same view;
   - for the baselines, the earlier races' results, which are needed to fit their noise models.
   Each earlier race's baseline order comes from that race's own race-start view.
2. **Simulate.** Run each model for `n_simulations` races.
3. **Baselines.** Build the order baselines from the same pre-race facts.
4. **Score.** Read race k's result and laps through a separate scoring view (`as_of` = when the
   snapshot was built, holdout excluded). Compute the race metrics and each model's component metrics.

Holdout events cannot be predicted, scored or used as history here. Asking for one raises
`LeakageError`. The Stage 8 final evaluation is the only place that will lift this.
"""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import numpy as np
import pandas as pd

import f1sim
from f1sim.config.layers import Settings
from f1sim.data.asof import DataView
from f1sim.data.snapshot import Snapshot, holdout_rounds
from f1sim.errors import ConfigError, IntegrityError, LeakageError, MissingDataError
from f1sim.estimation.history import FactsCache, race_facts
from f1sim.estimation.prerace import PreRace, read_prerace
from f1sim.estimation.v0 import build_inputs, load_v0_config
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
from f1sim.estimation.weather import WeatherFactsCache
from f1sim.experiments.assemble import build_race_config
from f1sim.experiments.experiment import MODEL_VERSION as ENGINE_VERSION
from f1sim.experiments.runner import RunSpec, run_simulations
from f1sim.models.params import canonical_json, format_utc, parse_utc, sha256_text
from f1sim.paths import code_version
from f1sim.validation import baselines as bl
from f1sim.validation.components import COMPONENT_METRICS, component_metrics
from f1sim.validation.metrics import (
    METRICS, Forecast, Interval, Outcome, bootstrap_mean, bootstrap_paired, category_counts, race_metrics,
)

MODELS = ("v0", "v1", "v1b", "v1c", "v1d", "v2", "v2b", "v2c", "v3", "v3b", "v3c", "v4", "v4b", "v4c",
          "v5", "v5b", "v5c", "v6", "v6b", "v6c")
# variants: estimation.v1 to v6 VARIANTS (D-045, D-050, D-052, D-053, D-054, D-055)
SIMULATOR = "simulator_v0"
PREDICTORS = (SIMULATOR,) + bl.BASELINES          # the default, v0-only backtest
SCHEMA_VERSION = 2

ViewFactory = Callable[..., DataView]


def simulator_name(model: str) -> str:
    return f"simulator_{model}"


@dataclass(frozen=True)
class RaceRecord:
    event_id: str
    round: int
    name: str
    race_start: datetime
    forecasts: dict[str, Forecast]
    outcome: Outcome
    metrics: dict[str, dict[str, float]]          # predictor -> metric -> value
    order_models: dict[str, bl.OrderModel]
    params: pd.DataFrame = field(repr=False)
    params_hash: dict[str, str] = field(default_factory=dict)       # model -> hash
    template_hash: dict[str, str] = field(default_factory=dict)
    components: dict[str, dict[str, float]] = field(default_factory=dict)   # model -> component metric -> value
    race_seed: int = 0
    notes: tuple[str, ...] = ()
    simulate_s: float = 0.0


@dataclass
class BacktestResult:
    backtest_id: str
    manifest: dict[str, Any]
    races: list[RaceRecord]
    summary: dict[str, dict[str, Interval]]       # predictor -> metric -> interval
    paired: dict[str, dict[str, Interval]]        # other predictor -> metric -> (other - primary simulator)
    component_summary: dict[str, dict[str, Interval]] = field(default_factory=dict)   # model -> metric -> interval
    component_paired: dict[str, dict[str, Interval]] = field(default_factory=dict)    # model -> metric -> (model - primary)
    path: Path | None = None

    @property
    def models(self) -> tuple[str, ...]:
        return tuple(self.manifest["models"])

    @property
    def primary(self) -> str:
        return simulator_name(self.models[-1])

    @property
    def predictors(self) -> tuple[str, ...]:
        return tuple(self.manifest["predictors"])


def race_seed(master_seed: int, round_: int) -> int:
    seq = np.random.SeedSequence(master_seed, spawn_key=(0xBAC7, round_))
    return int(seq.generate_state(1, dtype=np.uint32)[0])


def holdout_event_ids(snapshot: Snapshot, at: datetime) -> set[str]:
    ev = DataView(snapshot, at).table("events")
    rounds = holdout_rounds(int(snapshot.manifest["season"]))
    flagged = set(ev.loc[ev["holdout"].fillna(False).astype(bool), "event_id"])
    return flagged | set(ev.loc[ev["round"].isin(rounds), "event_id"])


def outcome_of(view: DataView, pre: PreRace) -> Outcome:
    res = view.table("results", session_id=f"{pre.event_id}:R")
    by_driver = {r.driver_id: r for r in res.itertuples(index=False)}
    missing = [d for d in pre.driver_ids if d not in by_driver]
    if missing:
        raise MissingDataError(f"{pre.event_id}: no race result for starter(s) {', '.join(missing)}")
    pos = np.array([float(by_driver[d].position) if pd.notna(by_driver[d].position) else np.nan
                    for d in pre.driver_ids])
    cls = np.array([bool(by_driver[d].classified) for d in pre.driver_ids])
    return Outcome(pre.driver_ids, pos, cls, pre.grid_slot.astype(float))


def simulator_forecast(name: str, pre: PreRace, inputs, n_simulations: int, seed: int,
                       workers: int) -> tuple[Forecast, str, float]:
    params = inputs.layers.resolve()
    spec = RunSpec(inputs.template, params, seed, n_simulations, True)
    t0 = time.perf_counter()
    cols = run_simulations(spec, workers=workers, detail=False)
    elapsed = time.perf_counter() - t0
    failed = int(cols["simulations"]["integrity_failed"].sum())
    if failed:
        first = next(m for m in cols["simulations"]["failed_checks"] if m)
        raise IntegrityError(f"{pre.event_id}: {failed} integrity failure(s) in {name} races; first: {first}")
    pos = cols["classification"]["position"].reshape(n_simulations, pre.n)
    finished = (~np.isnan(pos)).sum(axis=0)
    # order score: mean finishing position over the simulations in which the car was classified
    score = np.where(finished > 0, np.nansum(pos, axis=0) / np.maximum(finished, 1), np.inf)
    return Forecast(name, pre.driver_ids, category_counts(pos), n_simulations, score), params.content_hash, elapsed


def run_backtest(snapshot: Snapshot, settings: Settings, *, n_simulations: int, master_seed: int, workers: int = 1,
                 events: list[str] | None = None, models: tuple[str, ...] = ("v0",), bootstrap: int = 2000,
                 confidence: float = 0.95, view_factory: ViewFactory = DataView, store_root: Path | None = None,
                 progress: Callable[[str], None] = lambda line: None) -> BacktestResult:
    if n_simulations < 1 or bootstrap < 1:
        raise ConfigError("n_simulations and bootstrap must be at least 1")
    models = tuple(models)
    unknown = [m for m in models if m not in MODELS]
    if not models or unknown:
        raise ConfigError(f"unknown model(s) {', '.join(unknown) or '(none)'}; known: {', '.join(MODELS)}")
    created = datetime.now(timezone.utc).replace(microsecond=0)
    scoring_at = parse_utc(snapshot.manifest["created"])
    holdout = holdout_event_ids(snapshot, scoring_at)
    scoring = DataView(snapshot, scoring_at, exclude_events=holdout)
    ev = scoring.table("events").sort_values("round")
    done = ev[ev["completed"].fillna(False).astype(bool) & ~ev["event_id"].isin(holdout)]
    candidates = list(done["event_id"])
    if events:
        for e in events:
            if e in holdout:
                raise LeakageError(f"{e} is in the frozen holdout (P-005, D-037); it is evaluated only in Stage 8")
            if e not in candidates:
                raise ConfigError(f"{e} is not a completed race in snapshot {snapshot.snapshot_id}")
        targets = [e for e in candidates if e in set(events)]
    else:
        targets = candidates
    if not targets:
        raise ConfigError("no completed non-holdout race to backtest")
    start_of = dict(zip(ev["event_id"], ev["race_start"]))
    round_of = dict(zip(ev["event_id"], ev["round"].astype(int)))
    cfg0, cfg1, cfg2, cfg3, cfg4 = load_v0_config(), load_v1_config(), load_v2_config(), load_v3_config(), load_v4_config()
    cfg5, cfg6 = load_v5_config(), load_v6_config()
    sims = tuple(simulator_name(m) for m in models)
    predictors = sims + bl.BASELINES
    primary = sims[-1]

    def view_at(event_id: str) -> DataView:
        return view_factory(snapshot, start_of[event_id].to_pydatetime(), exclude_events=holdout)

    pre_cache: dict[str, PreRace] = {}

    def prerace(event_id: str) -> PreRace:
        if event_id not in pre_cache:
            pre_cache[event_id] = read_prerace(view_at(event_id), event_id)
        return pre_cache[event_id]

    facts_cache = FactsCache()
    incident_cache = IncidentFactsCache()
    stop_cache = StopFactsCache()

    def v2_inputs_for(event_id: str):
        """Model v2's inputs for an earlier race, from that race's own race-start view (for calibration)."""
        v = view_at(event_id)
        before = [e for e in candidates if round_of[e] < round_of[event_id]]
        return build_inputs_v2(v, prerace(event_id), settings, [facts_cache.get(v, e) for e in before],
                               [incident_cache.get(v, e) for e in before], config_v1=cfg1, config=cfg2)

    pass_cache = PassFactsCache(v2_inputs_for, lambda e: race_seed(master_seed, 1000 + round_of[e]),
                                int(cfg3.a("calibration_simulations")), workers)
    strategy_cache = StrategyFactsCache()
    choice_cache = ChoiceFactsCache(neutral_costs(cfg2), cfg1.min_stint_laps, cfg1.max_stops)
    weather_cache = WeatherFactsCache()
    caches = {name: bl.SigmaCache(master_seed, i) for i, name in enumerate(bl.BASELINES)}
    records: list[RaceRecord] = []
    for event_id in targets:
        view = view_at(event_id)
        pre = read_prerace(view, event_id)
        pre_cache.setdefault(event_id, pre)
        seed = race_seed(master_seed, pre.round)
        earlier = [e for e in candidates if round_of[e] < pre.round]
        built = {}
        for m in models:
            if m == "v0":
                built[m] = build_inputs(view, pre, settings, config=cfg0)
                continue
            history = [facts_cache.get(view, e) for e in earlier]       # earlier races, through race k's view
            if m in V6_VARIANTS:
                incidents = [incident_cache.get(view, e) for e in earlier]
                choices = [choice_cache.get(view, e) for e in earlier]
                weather = [weather_cache.get(view, e) for e in earlier]
                built[m] = build_inputs_v6(view, pre, settings, history, incidents, choices, weather, config_v1=cfg1,
                                           config_v2=cfg2, config_v5=cfg5, config_v4=cfg4, config=cfg6, variant=m)
            elif m in V5_VARIANTS:
                incidents = [incident_cache.get(view, e) for e in earlier]
                choices = [choice_cache.get(view, e) for e in earlier]
                built[m] = build_inputs_v5(view, pre, settings, history, incidents, choices, config_v1=cfg1,
                                           config_v2=cfg2, config=cfg5, config_v4=cfg4, variant=m)
            elif m in V4_VARIANTS:
                incidents = [incident_cache.get(view, e) for e in earlier]
                strategies = [strategy_cache.get(view, e) for e in earlier] if V4_VARIANTS[m][0] else []
                built[m] = build_inputs_v4(view, pre, settings, history, incidents, strategies, config_v1=cfg1,
                                           config_v2=cfg2, config=cfg4, variant=m)
            elif m in V3_VARIANTS:
                incidents = [incident_cache.get(view, e) for e in earlier]
                stops = [stop_cache.get(view, e) for e in earlier]
                passes = [pass_cache.get(view, e) for e in earlier] if V3_VARIANTS[m][0] else []
                built[m] = build_inputs_v3(view, pre, settings, history, incidents, stops, passes, config_v1=cfg1,
                                           config_v2=cfg2, config=cfg3, variant=m)
            elif m in V2_VARIANTS:
                incidents = [incident_cache.get(view, e) for e in earlier]
                built[m] = build_inputs_v2(view, pre, settings, history, incidents, config_v1=cfg1, config=cfg2,
                                           variant=m)
            else:
                built[m] = build_inputs_v1(view, pre, settings, history, config=cfg1, variant=m)
        forecasts, phash, thash, elapsed = {}, {}, {}, 0.0
        for m in models:
            f, h, t = simulator_forecast(simulator_name(m), pre, built[m], n_simulations, seed, workers)
            forecasts[simulator_name(m)], phash[m], thash[m] = f, h, built[m].template.content_hash()
            elapsed += t
        histories = {name: [] for name in bl.BASELINES}
        for e in earlier:
            pe = prerace(e)
            actual = outcome_of(view, pe).category        # earlier result, read through race k's own view
            for name in bl.BASELINES:
                histories[name].append(bl.History(pe.round, bl.baseline_ranks(name, pe), actual))
        order_models = {}
        for i, name in enumerate(bl.BASELINES):
            order_models[name] = bl.fit_order_model(histories[name], caches[name])
            forecasts[name] = bl.order_forecast(name, pre, order_models[name], master_seed, i)

        # --- scoring: race k's own result and laps, through the scoring view only ---
        outcome = outcome_of(scoring, pre)
        regs = built[models[0]].regulations
        n_points = len(regs.params["reg.points_full_distance"].value)
        metrics = {p: race_metrics(f, outcome, n_points=n_points) for p, f in forecasts.items()}
        own = race_facts(scoring, event_id, cross_validate=False)
        components = {}
        for m in models:
            point = build_race_config(built[m].template, built[m].layers.resolve().to_engine_values(None), seed, 0)
            components[m] = component_metrics(point, built[m].template, own)
        params = pd.concat([built[m].layers.resolve().to_frame().assign(event_id=event_id, model=m) for m in models],
                           ignore_index=True)
        notes = tuple(n for m in models for n in built[m].notes)
        records.append(RaceRecord(event_id, pre.round, pre.name, pre.race_start, forecasts, outcome, metrics,
                                  order_models, params, phash, thash, components, seed, tuple(dict.fromkeys(notes)),
                                  elapsed))
        lap = " · ".join(f"{m} lap error {components[m]['lap_mae_debiased']:.2f}" for m in models)
        pos = " · ".join(f"{m} {metrics[simulator_name(m)]['position_mae']:.2f}" for m in models)
        progress(f"round {pre.round:>2} {event_id:<24} {elapsed:5.1f} s · position error {pos} "
                 f"(grid {metrics['grid']['position_mae']:.2f}) · {lap}")

    def boot(values: list[float]) -> Interval:
        return bootstrap_mean(np.array(values, dtype=float), replicates=bootstrap, seed=master_seed, confidence=confidence)

    def paired_iv(a: list[float], b: list[float]) -> Interval:
        return bootstrap_paired(np.array(a, dtype=float), np.array(b, dtype=float), replicates=bootstrap,
                                seed=master_seed, confidence=confidence)

    summary = {p: {m: boot([r.metrics[p][m] for r in records]) for m in METRICS} for p in predictors}
    paired = {p: {m: paired_iv([r.metrics[p][m] for r in records], [r.metrics[primary][m] for r in records])
                  for m in METRICS} for p in predictors if p != primary}
    comp_summary = {m: {c: boot([r.components[m][c] for r in records]) for c in COMPONENT_METRICS} for m in models}
    comp_paired = {m: {c: paired_iv([r.components[m][c] for r in records], [r.components[models[-1]][c] for r in records])
                       for c in COMPONENT_METRICS} for m in models[:-1]}
    commit, dirty = code_version()
    config_hash = sha256_text(canonical_json({
        "snapshot_content_hash": snapshot.manifest["content_hash"], "models": list(models),
        "v0": cfg0.assumed, "v1": {"assumed": cfg1.assumed, "priors": cfg1.priors,
                                   "strategy": [cfg1.min_stint_laps, cfg1.max_stops]},
        "v2": {"assumed": cfg2.assumed, "priors": cfg2.priors,
               "durations": {k: list(v) for k, v in cfg2.default_durations.items()}},
        "v3": {"assumed": cfg3.assumed, "priors": cfg3.priors, "delays": list(cfg3.default_delays)},
        "v4": {"assumed": cfg4.assumed, "priors": cfg4.priors},
        "v5": {"assumed": cfg5.assumed, "priors": cfg5.priors},
        "v6": {"assumed": cfg6.assumed},
        "engine": ENGINE_VERSION, "seed": master_seed, "n_simulations": n_simulations, "events": targets,
        "bootstrap": bootstrap, "baseline_priors": [bl.PRIOR_SIGMA, bl.PRIOR_SIGMA_RACES, bl.PRIOR_RETIRE,
                                                    bl.PRIOR_RETIRE_STARTERS],
    }))
    backtest_id = f"{created:%Y%m%dT%H%M%SZ}-backtest-{config_hash[:8]}"
    iv = lambda d: {k: {m: vars(x) for m, x in v.items()} for k, v in d.items()}  # noqa: E731
    manifest = {
        "schema_version": SCHEMA_VERSION, "backtest_id": backtest_id, "created": format_utc(created),
        "f1sim_version": f1sim.__version__, "code_version": commit, "code_dirty": dirty,
        "models": list(models), "model_version": models[-1], "predictors": list(predictors), "primary": primary,
        "engine_version": ENGINE_VERSION, "config_hash": config_hash,
        "snapshot_id": snapshot.snapshot_id, "snapshot_content_hash": snapshot.manifest["content_hash"],
        "scoring_as_of": format_utc(scoring_at), "holdout_excluded": sorted(holdout),
        "events": targets, "master_seed": master_seed, "n_simulations": n_simulations, "workers": workers,
        "bootstrap_replicates": bootstrap, "confidence": confidence,
        "race_seeds": {r.event_id: r.race_seed for r in records},
        "params_hashes": {r.event_id: r.params_hash for r in records},
        "order_models": {r.event_id: {b: vars(m) for b, m in r.order_models.items()} for r in records},
        "notes": {r.event_id: list(r.notes) for r in records if r.notes},
        "summary": iv(summary), "paired_vs_primary": iv(paired),
        "component_summary": iv(comp_summary), "component_paired_vs_primary": iv(comp_paired),
        "components_by_race": {r.event_id: r.components for r in records},
        "simulate_seconds": round(sum(r.simulate_s for r in records), 2),
    }
    result = BacktestResult(backtest_id, manifest, records, summary, paired, comp_summary, comp_paired)
    if store_root is not None:
        result.path = store_backtest(Path(store_root), result)
    return result


def store_backtest(root: Path, result: BacktestResult) -> Path:
    """Write `<root>/<backtest_id>/`: manifest.json and four Parquet tables. Written once, never edited."""
    final = root / result.backtest_id
    partial = root / f"{result.backtest_id}.partial"
    if final.exists():
        raise ConfigError(f"backtest {result.backtest_id} already exists")
    partial.mkdir(parents=True, exist_ok=False)
    metric_rows, forecast_rows, outcome_rows = [], [], []
    for r in result.races:
        for p, ms in r.metrics.items():
            for m, v in ms.items():
                metric_rows.append({"event_id": r.event_id, "round": r.round, "predictor": p, "metric": m, "value": v})
        for model, ms in r.components.items():
            for m, v in ms.items():
                metric_rows.append({"event_id": r.event_id, "round": r.round, "predictor": simulator_name(model),
                                    "metric": f"component.{m}", "value": v})
        n = len(r.outcome.driver_ids)
        for p, f in r.forecasts.items():
            prob = f.probabilities
            for i, d in enumerate(f.driver_ids):
                for c in range(n + 1):
                    if prob[i, c] > 0:
                        forecast_rows.append({"event_id": r.event_id, "predictor": p, "driver_id": d,
                                              "position": c + 1 if c < n else None, "probability": float(prob[i, c]),
                                              "order_score": float(f.order_score[i])})
        for i, d in enumerate(r.outcome.driver_ids):
            outcome_rows.append({"event_id": r.event_id, "driver_id": d, "grid_slot": int(r.outcome.grid_slot[i]),
                                 "position": None if np.isnan(r.outcome.position[i]) else int(r.outcome.position[i]),
                                 "classified": bool(r.outcome.classified[i])})
    tables = {
        "metrics": pd.DataFrame(metric_rows),
        "forecasts": pd.DataFrame(forecast_rows).astype({"position": "Int16"}),
        "outcomes": pd.DataFrame(outcome_rows).astype({"position": "Int16"}),
        "params": pd.concat([r.params for r in result.races], ignore_index=True),
    }
    for name, frame in tables.items():
        frame.to_parquet(partial / f"{name}.parquet", engine="pyarrow", index=False)
    text = json.dumps(result.manifest, indent=2, default=str)
    (partial / "manifest.json").write_text(text, encoding="utf-8")
    (partial / "manifest.sha256").write_text(hashlib.sha256(text.encode()).hexdigest() + "\n", encoding="utf-8")
    partial.rename(final)
    return final
