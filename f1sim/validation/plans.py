"""Walk-forward plan scores (DECISIONS.md D-054; RISKS.md R-26): how well each set of tyre costs predicts the
plans teams chose. `f1sim validate plans`.

For each scored race k (completed, non-holdout), from the races before it, through race k's own race-start
view, as model v5 builds it (`estimation.v5`):
- **lap-time costs:** model v1's pooled lap-time tyre values (linear curve), with no start preference and no
  stop premium; only the temperature is fitted to the earlier races' plans;
- **plan-choice costs:** model v5's fit (`estimation.tyre_choice`).

Each gives P(plan) over the engine's plan set at race k, with race k's pre-race stop loss and no
neutralisation. They are scored against race k's real plans, read through the scoring view, that count
(`tyre_choice.plan_choices`):
- the log-likelihood per car (nats), with a uniform choice over the plan set as a baseline;
- whether the cheapest plan's compound sequence is the real most common sequence;
- the expected number of stops against the real mean.
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from datetime import datetime

import numpy as np
import pandas as pd

from f1sim.config.layers import Settings
from f1sim.data.asof import DataView
from f1sim.data.snapshot import Snapshot
from f1sim.estimation.history import FactsCache
from f1sim.estimation.prerace import read_prerace
from f1sim.estimation.strategy import encode
from f1sim.estimation.tyre_choice import cached_plan_set, fit_choice, plan_costs, plan_probabilities
from f1sim.estimation.v1 import load_v1_config
from f1sim.estimation.v2 import IncidentFactsCache, load_v2_config
from f1sim.estimation.v5 import ChoiceFactsCache, build_inputs_v5, choice_prior, load_v5_config, neutral_costs
from f1sim.models.params import parse_utc
from f1sim.validation.metrics import Interval, bootstrap_mean, bootstrap_paired

COSTS = ("lap_time", "plan_choice")


@dataclass(frozen=True)
class PlanScores:
    rows: pd.DataFrame                    # one row per race and set of costs
    summary: dict[str, Interval]          # mean per-race log-likelihood per car, per set of costs and uniform
    paired: Interval                      # plan_choice minus lap_time, per race


def plan_scores(snapshot: Snapshot, settings: Settings, *, events: list[str] | None = None, bootstrap: int = 2000,
                seed: int = 0, confidence: float = 0.95, progress=lambda line: None) -> PlanScores:
    from f1sim.validation.backtest import holdout_event_ids

    scoring_at = parse_utc(snapshot.manifest["created"])
    holdout = holdout_event_ids(snapshot, scoring_at)
    scoring = DataView(snapshot, scoring_at, exclude_events=holdout)
    ev = scoring.table("events").sort_values("round")
    candidates = list(ev[ev["completed"].fillna(False).astype(bool) & ~ev["event_id"].isin(holdout)]["event_id"])
    targets = [e for e in candidates if events is None or e in events]
    start: dict[str, datetime] = {e: t.to_pydatetime() for e, t in zip(ev["event_id"], ev["race_start"])}
    cfg, cfg1, cfg2 = load_v5_config(), load_v1_config(), load_v2_config()
    facts, incidents = FactsCache(), IncidentFactsCache()
    choices = ChoiceFactsCache(neutral_costs(cfg2), cfg1.min_stint_laps, cfg1.max_stops)
    own = ChoiceFactsCache(neutral_costs(cfg2), cfg1.min_stint_laps, cfg1.max_stops)
    rows = []
    for e in targets:
        real = own.get(scoring, e)                         # race k's own plans: scoring view only
        if not real.plans:
            progress(f"{e}: no real plans that count ({real.dropped})")
            continue
        view = DataView(snapshot, start[e], exclude_events=holdout)
        before = candidates[:candidates.index(e)]
        history = [facts.get(view, x) for x in before]
        hist_choices = [choices.get(view, x) for x in before]
        inp = build_inputs_v5(view, read_prerace(view, e), settings, history, [incidents.get(view, x) for x in before],
                              hist_choices, config_v1=cfg1, config_v2=cfg2, config=cfg, variant="v5")
        prior = choice_prior(history, cfg1, cfg)
        lap_prior = dataclasses.replace(prior, mean={**prior.mean, "log_severity_sd": float(np.log(0.01))})
        fits = {"plan_choice": inp.fit,
                "lap_time": fit_choice(hist_choices, lap_prior, min_stint=cfg1.min_stint_laps, max_stops=cfg1.max_stops,
                                       offset_prior=cfg.lane_offset_prior, free=("log_temperature",))}
        n = inp.template.n_laps
        ps = cached_plan_set(n, min_stint=cfg1.min_stint_laps, max_stops=cfg1.max_stops)
        by_lap = np.full(n + 1, inp.green_stop_loss_s)
        mu = inp.prediction.ref_lap0_s
        idx = [(ps.index_of(p) if real.n_laps == n else None, k) for p, k in real.plans]
        idx = [(i, k) for i, k in idx if i is not None]
        cars = sum(k for _, k in idx)
        if not cars:
            progress(f"{e}: the real plans are not in the plan set of {n} laps (restart after an early red flag)")
            continue
        seqs: dict[str, int] = {}
        for plan, k in real.plans:
            key = "-".join(r for r, _ in plan)
            seqs[key] = seqs.get(key, 0) + k
        top = max(seqs, key=seqs.get)
        real_stops = sum((len(p) - 1) * k for p, k in real.plans) / real.cars
        for name in COSTS:
            f = fits[name]
            p = plan_probabilities(ps, f, mu, by_lap)
            best = ps.plan(int(np.argmin(plan_costs(ps, f, mu, by_lap))))
            rows.append({"event_id": e, "costs": name, "cars": cars,
                         "log_lik_per_car": float(sum(np.log(max(p[i], 1e-300)) * k for i, k in idx) / cars),
                         "uniform_per_car": float(-np.log(len(ps.s1))),
                         "best_plan": encode(best), "real_top_sequence": f"{top} ({seqs[top]} of {real.cars})",
                         "sequence_match": "-".join(r for r, _ in best) == top,
                         "expected_stops": float(p @ ps.stops), "real_stops": float(real_stops),
                         "temperature_s": f.temperature_s, "fit_cars": f.cars})
        progress(f"{e}: {cars} real plans · " + " · ".join(
            f"{r['costs']} {r['log_lik_per_car']:.2f}" for r in rows[-2:]) + f" · uniform {rows[-1]['uniform_per_car']:.2f}")
    df = pd.DataFrame(rows)
    kw = dict(replicates=bootstrap, seed=seed, confidence=confidence)
    if df.empty:
        nan = Interval(float("nan"), float("nan"), float("nan"), 0)
        return PlanScores(df, {k: nan for k in (*COSTS, "uniform")}, nan)
    wide = df.pivot(index="event_id", columns="costs", values="log_lik_per_car").loc[df["event_id"].unique()]
    uni = df.drop_duplicates("event_id").set_index("event_id")["uniform_per_car"].loc[wide.index]
    summary = {k: bootstrap_mean(wide[k].to_numpy(), **kw) for k in COSTS}
    summary["uniform"] = bootstrap_mean(uni.to_numpy(), **kw)
    paired = bootstrap_paired(wide["plan_choice"].to_numpy(), wide["lap_time"].to_numpy(), **kw)
    return PlanScores(df, summary, paired)


def render_plan_scores(s: PlanScores, *, markdown: bool = False) -> str:
    if s.rows.empty:
        return "no race with real plans that count"
    lines = []
    if markdown:
        lines += ["| Race | Real plans | Log-likelihood per car: lap-time costs | plan-choice costs | uniform "
                  "| Cheapest plan: lap-time costs | plan-choice costs | Real most common | Stops: plan-choice / real |",
                  "|---|---|---|---|---|---|---|---|---|"]
        for e, g in s.rows.groupby("event_id", sort=False):
            lt, pc = g[g["costs"] == "lap_time"].iloc[0], g[g["costs"] == "plan_choice"].iloc[0]
            lines.append(f"| {e[8:]} | {pc['cars']} | {lt['log_lik_per_car']:.2f} | {pc['log_lik_per_car']:.2f} | "
                         f"{pc['uniform_per_car']:.2f} | {lt['best_plan']} | {pc['best_plan']} | {pc['real_top_sequence']} | "
                         f"{pc['expected_stops']:.2f} / {pc['real_stops']:.2f} |")
        lines.append("")
    else:
        cols = ["event_id", "costs", "cars", "log_lik_per_car", "uniform_per_car", "best_plan", "real_top_sequence",
                "expected_stops", "real_stops", "temperature_s"]
        lines.append(s.rows[cols].round(3).to_string(index=False))
        lines.append("")

    def fmt(iv: Interval) -> str:
        return f"{iv.value:+.3f} [{iv.low:+.3f}, {iv.high:+.3f}] over {iv.n_races} races"

    for k in (*COSTS, "uniform"):
        lines.append(f"mean log-likelihood per car, {k.replace('_', '-')}: {fmt(s.summary[k])}")
    lines.append(f"plan-choice minus lap-time costs, per race: {fmt(s.paired)}")
    match = s.rows.groupby("costs")["sequence_match"].mean()
    lines.append("cheapest plan's compounds = the real most common sequence: " +
                 ", ".join(f"{k.replace('_', '-')} {match.get(k, float('nan')):.0%}" for k in COSTS))
    return "\n".join(lines)
