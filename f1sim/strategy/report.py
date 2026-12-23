"""The strategy comparison and optimisation reports, as Markdown (brief 11.3; DECISIONS.md D-056, D-057)."""
from __future__ import annotations

import math
from collections.abc import Mapping

import pandas as pd

from f1sim.strategy.environment import REFERENCE, TYRE_LABEL
from f1sim.strategy.evaluate import Evaluation, Interval
from f1sim.strategy.optimiser import EXACT, FRONT, Optimisation
from f1sim.strategy.pool import Plan

PROB = {"P(win)", "P(podium)", "P(points)", "P(classified)", "retirement risk", "P(both classified)", "P(either car wins)",
        "P(either car on the podium)"}


def _fmt(name: str, iv: Interval, *, signed: bool = False) -> str:
    pct = name in PROB or name.endswith("P(win)") or name.endswith("P(podium)")
    scale, unit, nd = (100.0, " pp" if signed else "%", 1) if pct else (1.0, "", 2)
    sign = "+" if signed else ""
    v = f"{iv.value * scale:{sign}.{nd}f}{unit}"
    if math.isnan(iv.low):
        return v
    return f"{v} [{iv.low * scale:{sign}.{nd}f}, {iv.high * scale:{sign}.{nd}f}]"


def objectives_frame(evs: Mapping[str, Evaluation]) -> pd.DataFrame:
    """Every objective of every strategy with its interval: a row per set of tyre costs, strategy, car (or the team)
    and objective. Probabilities are shares, not percentages."""
    return pd.DataFrame([{"tyres": t, "strategy": n, "plan": ev.labels[k], "who": who, "objective": name, "value": iv.value,
                          "low": iv.low, "high": iv.high}
                         for t, ev in evs.items() for k, n in enumerate(ev.names) for who, os in ev.objectives(k).items() for name, iv in os.items()])


def differences_frame(evs: Mapping[str, Evaluation], reference: str) -> pd.DataFrame:
    """Every strategy minus the reference, simulation by simulation."""
    return pd.DataFrame([{"tyres": t, "strategy": n, "reference": reference, "measure": name, "difference": iv.value, "low": iv.low,
                          "high": iv.high, "excludes_zero": iv.excludes_zero}
                         for t, ev in evs.items() for k, n in enumerate(ev.names) if n != reference
                         for name, iv in ev.paired(k, ev.names.index(reference)).items()])


def render(ev: Evaluation, header: dict[str, str]) -> str:
    lines = [f"# Strategy comparison: {header.get('event', '')}", ""]
    for k, v in header.items():
        if k != "event":
            lines.append(f"- **{k}:** {v}")
    lines.append(f"- **Simulations:** {ev.n_simulations} per strategy, master seed {ev.master_seed}, the same random "
                 f"numbers for every strategy (common random numbers); intervals at {ev.confidence:.0%}")
    lines.append("")
    lines.append("**Strategies** (the first is the reference):")
    for name, label in zip(ev.names, ev.labels):
        lines.append(f"- **{name}:** {label}")
    lines.append("")
    objs = [ev.objectives(s) for s in range(len(ev.names))]
    for who in (*ev.car_ids, "team"):
        lines.append(f"## {who if who != 'team' else 'Team (both cars)'}")
        lines.append("")
        lines.append("| Objective | " + " | ".join(ev.names) + " |")
        lines.append("|---|" + "---|" * len(ev.names))
        for name in objs[0][who]:
            lines.append(f"| {name} | " + " | ".join(_fmt(name, o[who][name]) for o in objs) + " |")
        lines.append("")
    if len(ev.names) > 1:
        lines.append(f"## Against the reference ({ev.names[0]}), simulation by simulation")
        lines.append("")
        lines.append("Strategy minus reference. **Bold**: the interval excludes 0, so the difference is distinguishable "
                     "from zero. pp: percentage points.")
        lines.append("")
        keys = list(ev.paired(1).keys())
        lines.append("| Strategy | " + " | ".join(keys) + " | variance reduction (team points) |")
        lines.append("|---|" + "---|" * (len(keys) + 1))
        for s in range(1, len(ev.names)):
            p = ev.paired(s)
            cells = []
            for k in keys:
                text = _fmt(k, p[k], signed=True)
                cells.append(f"**{text}**" if p[k].excludes_zero else text)
            lines.append(f"| {ev.names[s]} | " + " | ".join(cells) + f" | {ev.variance_reduction(s):.1f}x |")
        lines.append("")
    lines.append("## Why: where each car's time goes (means over simulations)")
    lines.append("")
    cols = ("stops", "pit_s", "tyre_s", "traffic_s", "neutral_s", "points vs reference, with a neutralisation",
            "points vs reference, without")
    heads = ("stops", "pit lane and stationary (s)", "tyres: compound and wear (s)", "traffic (s)",
             "neutralisations (s)", "points vs reference: races with a neutralisation", "races without")
    lines.append("| Strategy | Car | " + " | ".join(heads) + " |")
    lines.append("|---|---|" + "---|" * len(heads))
    for s in range(len(ev.names)):
        ex = ev.explanation(s)
        for car in ev.car_ids:
            row = ex[car]
            vals = [f"{row[c]:.2f}" if c == "stops" else (f"{row[c]:+.2f}" if c.startswith("points") else f"{row[c]:.1f}")
                    for c in cols]
            lines.append(f"| {ev.names[s]} | {car} | " + " | ".join(vals) + " |")
    share = float(ev.neutral[0].mean())
    lines += ["", f"A Safety Car, VSC or red flag came in {share:.0%} of the reference's simulations. Tyre time is "
              "measured from the race's reference lap, so it can be negative on a fast compound.", ""]
    return "\n".join(lines)


# --- the optimiser's report ---------------------------------------------------------------------------

def rules_text(plan: Plan) -> str:
    r = dict(plan.rules)
    if not r:
        return "followed exactly"
    out = []
    if "safety_car_min_stint_laps" in r:
        out.append(f"SC stop from {r['safety_car_min_stint_laps']} laps")
    if "vsc_window_laps" in r:
        out.append(f"VSC stop within {r['vsc_window_laps']}")
    if r.get("late_compound") and r.get("late_laps_left"):
        out.append(f"late SC: {r['late_compound']} in the last {r['late_laps_left']}")
    if r.get("red_flag_change"):
        out.append("red-flag change")
    return "; ".join(out) or "no early stops"


def _cell(name: str, iv: Interval, *, signed: bool = False) -> str:
    text = _fmt(name, iv, signed=signed)
    return f"**{text}**" if signed and iv.excludes_zero else text


def _verdict(iv: Interval) -> str:
    return "distinguishable from zero" if iv.excludes_zero else "not distinguishable from zero"


def render_optimisation(o: Optimisation, header: dict[str, str]) -> str:
    objective = " + ".join(f"{w:g} x {m}" for m, w in o.weights.items())
    tyres = list(o.evaluations)
    best = {t: o.best(t) for t in tyres}
    lines = [f"# Strategy optimisation: {header.get('event', '')}", ""]
    lines += [f"- **{k}:** {v}" for k, v in header.items() if k != "event"]
    lines += [f"- **Objective:** {objective} ({'both cars together' if o.mode == 'joint' else 'each car on its own'}); "
              "every objective is reported separately below",
              f"- **Search:** master seed {o.master_seed}, {o.races:,} races in all", f"- **Final evaluation:** "
              f"{next(iter(o.evaluations.values())).n_simulations:,} simulations per strategy on new random numbers (seed "
              f"{o.final_seed}), the same for every strategy; intervals at {next(iter(o.evaluations.values())).confidence:.0%}", ""]

    lines += ["## Result", ""]
    for t in tyres:
        ev, k = o.evaluations[t], o.candidates
        i, ref = ev.names.index(best[t]), ev.names.index(REFERENCE)
        line = f"- **Under the {TYRE_LABEL.get(t, t)}, the best is {best[t]}** ({' / '.join(p.text for p in k[best[t]])})"
        if best[t] != REFERENCE:
            iv = ev.paired(i, ref)["team points"]
            line += f": {_fmt('', iv, signed=True)} team points against the {REFERENCE}, {_verdict(iv)}"
        manual = [m for m in o.manual if m != best[t]]
        if manual:
            m = max(manual, key=lambda x: o.value(t, x).mean())
            iv = ev.paired(i, ev.names.index(m))["team points"]
            line += f"; {_fmt('', iv, signed=True)} against {m}, the best manual strategy, {_verdict(iv)}"
            if not any(p.rules for p in k[m]):
                line += f" ({m} is followed exactly, without the contingency rules the others have)"
        lines.append(line + ".")
        if t == "lap_time" and best[t] != REFERENCE:
            lines.append("  - **Treat this gain with suspicion.** The rivals plan as real teams did, which is not what these tyre "
                         "costs reward. The gain assumes every rival is wrong about its own tyres.")
        counts = {n: next(x for x, c in k.items() if c == cand) for n, cand in o.found[t].by_stops.items()}
        if len(counts) == 2:
            iv = ev.paired(ev.names.index(counts[2]), ev.names.index(counts[1]))["team points"]
            lines.append(f"  - Best two-stop ({counts[2]}) against best one-stop ({counts[1]}): {_fmt('', iv, signed=True)} team "
                         f"points, {_verdict(iv)}.")
            fit, cost = o.environments[t].inputs.fit, o.probe[t]["traffic_s_per_stop"]
            if fit is not None and iv.value > 0:
                lines[-1] += (f" **This edge is not reliable:** the engine charges about {cost:.0f} s of traffic for an extra stop, "
                              f"and teams behave as if it costs {fit.values['stop_premium']:.0f} s beyond the pit loss.")
        iv = ev.paired(ref, ev.names.index(EXACT))["team points"]
        lines.append(f"  - The contingency rules alone are worth {_fmt('', iv, signed=True)} team points to the {REFERENCE}.")
    if len(tyres) > 1:
        same = len(set(best.values())) == 1
        worst = sorted((max(o.regret(x).values()), x) for x in o.candidates)
        lines.append(f"- **The two sets of tyre costs {'agree' if same else 'disagree'}.** " + (
            "" if same else "Which plan is best depends on how fast softs wear, which the data do not settle (R-27). ")
            + "The smallest worst-case loss, measured from the best under each set, is "
            + ", then ".join(f"{loss:.2f} points ({x})" for loss, x in worst[:3]) + ".")
    lines += ["", "## Strategies", "", "| Strategy | From | Car | Plan | Contingency rules |", "|---|---|---|---|---|"]
    ids = next(iter(o.evaluations.values())).car_ids
    for name, cand in o.candidates.items():
        origin = ("the model" if name in (REFERENCE, EXACT) else "you" if name in o.manual else
                  f"optimised, {TYRE_LABEL['lap_time' if name.startswith('L') else 'plan_choice']}")
        for car, plan in zip(ids, cand):
            lines.append(f"| {name} | {origin} | {car.split(':')[1]} | {plan.text} | {rules_text(plan)} |")
    lines.append("")
    for t in tyres:
        ev = o.evaluations[t]
        front, ref = o.front(t), ev.names.index(REFERENCE)
        lines += [f"## Under the {TYRE_LABEL.get(t, t)}", "",
                  "| Strategy | team points | against the reference | " + " | ".join(FRONT[1:])
                  + " | P(both classified) | " + " | ".join(f"{c.split(':')[1]} points" for c in ids)
                  + " | below the best | Pareto front |", "|---|" + "---|" * (len(FRONT) + 4 + len(ids))]
        for s, name in sorted(enumerate(ev.names), key=lambda x: -o.value(t, x[1]).mean()):
            obj = ev.objectives(s)
            diff = "–" if s == ref else _cell("", ev.paired(s, ref)["team points"], signed=True)
            cells = [_fmt(FRONT[0], obj["team"][FRONT[0]]), diff] + [_fmt(k, obj["team"][k]) for k in FRONT[1:]]
            cells += [_fmt("P(both classified)", obj["team"]["P(both classified)"])]
            cells += [_fmt("", obj[c]["expected points"]) for c in ids]
            cells += [f"{o.regret(name)[t]:.2f}", "yes" if name in front else ""]
            lines.append(f"| {name} | " + " | ".join(cells) + " |")
        lines += ["", "Differences are taken simulation by simulation; **bold** excludes zero. The Pareto front holds the "
                  "strategies no other one matches or beats on all of: " + ", ".join(FRONT) + " (point estimates).", ""]
        lines += ["Where the time goes (means over simulations):", "",
                  "| Strategy | Car | stops | pit (s) | tyres (s) | traffic (s) | neutralisations (s) | points vs reference: "
                  "races with a neutralisation | races without |", "|---|---|---|---|---|---|---|---|---|"]
        for s, name in enumerate(ev.names):
            ex = ev.explanation(s, ref)
            for car in ids:
                r = ex[car]
                lines.append(f"| {name} | {car.split(':')[1]} | {r['stops']:.2f} | {r['pit_s']:.1f} | {r['tyre_s']:.1f} | "
                             f"{r['traffic_s']:.1f} | {r['neutral_s']:.1f} | "
                             f"{r['points vs reference, with a neutralisation']:+.2f} | {r['points vs reference, without']:+.2f} |")
        lines.append("")
    lines += ["## Stop windows", "", "Laps the search could not tell apart from each car's best plan (teammate on the "
              "reference plan). The exact lap matters less than being inside the window.", "",
              "| Tyre costs | Car | Plan | Windows |", "|---|---|---|---|"]
    for t in tyres:
        f = o.found[t]
        for car, plan, w in zip(ids, f.independent, f.windows):
            lines.append(f"| {TYRE_LABEL.get(t, t)} | {car.split(':')[1]} | {plan.text} | "
                         + ", ".join(f"stop {i}: laps {a}–{b}" if a != b else f"stop {i}: lap {a}"
                                     for i, (a, b) in enumerate(w, start=1)) + " |")
    lines += ["", "## What an extra stop costs in the engine (R-27)", ""]
    for t in tyres:
        p, prem = o.probe[t], o.environments[t].inputs.fit
        lines.append(f"- **{TYRE_LABEL.get(t, t).capitalize()}:** splitting the reference's last stint in two costs each car "
                     f"{p['traffic_s_per_stop']:.1f} s in traffic per extra stop, and changes its points by {p['points_per_car']:+.2f}.")
    if prem is not None:
        lines.append(f"- **Teams behave as if a stop costs {prem.values['stop_premium']:.0f} s** beyond its pit loss (the plan-choice "
                     "fit). Whatever the engine's traffic does not reproduce makes extra stops look too cheap here.")
    lines += ["", "## The search", "", "| Tyre costs | Phase | Simulations each | Plans in | Kept | Cut by the budget | Best so far "
              "(search seed) |", "|---|---|---|---|---|---|---|"]
    lines += [f"| {TYRE_LABEL.get(r.tyres, r.tyres)} | {r.phase} | {r.simulations} | {r.tested} | {r.kept} | "
              f"{r.cut_by_budget or ''} | {r.best} ({r.best_value:.2f}) |" for r in o.rounds]
    lines += ["", f"A plan is dropped when it is worse than the best so far at {o.settings.confidence:.0%} confidence, and no better "
              "on points, wins or podiums. The search's own values are optimistic, because the best is picked for them; the "
              "final evaluation uses new random numbers for that reason.", ""]
    return "\n".join(lines)
