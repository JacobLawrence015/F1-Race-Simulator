"""The strategy comparison report, as Markdown (brief 11.3; DECISIONS.md D-056)."""
from __future__ import annotations

import math

from f1sim.strategy.evaluate import Evaluation, Interval

PROB = {"P(win)", "P(podium)", "P(points)", "P(classified)", "retirement risk", "P(both classified)"}


def _fmt(name: str, iv: Interval, *, signed: bool = False) -> str:
    pct = name in PROB or name.endswith("P(win)") or name.endswith("P(podium)")
    scale, unit, nd = (100.0, " pp" if signed else "%", 1) if pct else (1.0, "", 2)
    sign = "+" if signed else ""
    v = f"{iv.value * scale:{sign}.{nd}f}{unit}"
    if math.isnan(iv.low):
        return v
    return f"{v} [{iv.low * scale:{sign}.{nd}f}, {iv.high * scale:{sign}.{nd}f}]"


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
