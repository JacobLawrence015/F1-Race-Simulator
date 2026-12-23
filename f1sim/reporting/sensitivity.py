"""The sensitivity report and its graph (brief 8, 14; MATHS.md 18; DECISIONS.md D-063)."""
from __future__ import annotations

import math
from typing import Sequence

from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator

from f1sim.models.template import RaceTemplate
from f1sim.reporting import style as s
from f1sim.reporting.header import banner, table
from f1sim.validation.sensitivity import Sensitivity

CHANCE = 0.0455                       # a normal beyond two standard errors, either way


def _change(row, side: str, digits: int = 2) -> str:
    v = row[side]
    if math.isnan(v):
        return "–"
    if row[f"{side}_races"] == 0:
        return "0"
    return f"{s.signed(v, digits)} [{s.signed(row[f'{side}_low'], digits)}, {s.signed(row[f'{side}_high'], digits)}]"


def render(r: Sensitivity, facts: Sequence[str], template: RaceTemplate, *, gain: str | None, top: int) -> str:
    """Markdown. `gain`: the strategy whose gain over the model's plan is the outcome; None: the team's points."""
    t, base = r.table(), r.base
    what = f"points {gain} gains over the model's plan" if gain else "expected team points"
    counted = t[(t["down_races"] > 0) | (t["up_races"] > 0)]
    inert, flagged = t[(t["down_races"] == 0) & (t["up_races"] == 0)], t[t["matters"]]
    cars = " and ".join(r.cars)
    show = (lambda v: s.signed(v, 2)) if gain else "{:.2f}".format
    lines = [*banner(template.synthetic), f"# Which estimates matter: {template.event_name}", "", *facts, "",
             f"**The outcome:** {what} ({cars}), {show(base.value)} [{show(base.low)}, {show(base.high)}] as estimated.", "",
             "Each parameter is moved down and up by one step and the same races are run again. A step is one standard deviation (sd) where the "
             "data give one. The others are judgements from `config/sensitivity.yaml`, so compare their sizes with care. A row for \"the other\" teams or "
             "drivers moves all of them the same way at once, which is more than their separate errors would do. Intervals cover the number of "
             "simulations.", "",
             f"**{len(flagged)} of {len(t)} matter:** a change of more than twice its standard error. With {len(counted)} that change anything, two "
             f"tries each, about {2 * CHANCE * len(counted):.0f} would pass by chance alone, so trust the large ones.", ""]
    heads = ["Parameter", "Status", "Value", "Step", "Change if lower", "Change if higher"] + ([] if gain else ["Places if lower", "if higher"]) + ["Matters"]
    rows = []
    for _, x in counted.head(top).iterrows():
        place = [] if gain else ["–" if math.isnan(x[f"{k}_place"]) else s.signed(x[f"{k}_place"], 2) for k in ("down", "up")]
        rows.append([f"`{x['parameter']}`", x["status"], x["value"], x["step"] + ("" if x["step_from_data"] else " (judged)"),
                     _change(x, "down"), _change(x, "up"), *place, "yes" if x["matters"] else "no"])
    lines += [f"## The {min(top, len(counted))} largest", "", *table(heads, rows)]
    if not gain:
        lines += ["Places: the change in the two cars' average place, a car not classified counting as last. Above 0 is worse.", ""]
    rest = counted.iloc[top:]
    if len(rest):
        lines += ["## The rest", "", f"The largest change among the other {len(rest)} is {rest['largest'].iloc[0]:.2f} points"
                  + (f"; {int(rest['matters'].sum())} of them pass the test above" if rest["matters"].any() else "") + ": "
                  + ", ".join(f"`{p}` {v:.2f}" for p, v in zip(rest["parameter"], rest["largest"])) + ".", ""]
    if len(inert):
        lines += [f"## No change to the {'gain' if gain else 'points'} in any race", "", ", ".join(f"`{p}`" for p in sorted(inert["parameter"]))
                  + (". They are not used in this race, or they change both plans alike." if gain else
                     ". They are not used in this race, or they change nothing that decides these cars' points. Where every car runs the same "
                     "plan, tyre wear and pit loss cost them all the same; `--strategy` shows what they do to a plan's gain."), ""]
    if r.skipped:
        by: dict[str, list[str]] = {}
        for name, why in r.skipped.items():
            by.setdefault(why, []).append(name)
        lines += ["## Not moved", ""] + [f"- {', '.join(f'`{n}`' for n in sorted(names)[:6])}{f' and {len(names) - 6} more' if len(names) > 6 else ''}: {why}."
                                         for why, names in by.items()] + [""]
    return "\n".join(lines)


@s.styled
def sensitivity_chart(r: Sensitivity, template: RaceTemplate, facts: Sequence[str], *, gain: str | None, top: int) -> Figure:
    """The change in the outcome when each of the largest parameters is moved down and up."""
    t = r.table()
    t = t[(t["down_races"] > 0) | (t["up_races"] > 0)].head(top)
    what = f"the points {gain} gains over the model's plan" if gain else "expected team points"
    fig, (ax,) = s.page(f"Which estimates matter: {template.event_name}",
                        f"The change in {what} when one parameter moves by its step and the same races are run again. As estimated: "
                        f"{r.base.value:.2f}. Pale bars are {r.confidence:.0%} intervals for the number of simulations run. Steps marked * are judgements. "
                        "\"The other\" teams or drivers all move the same way at once.",
                        list(facts), synthetic=template.synthetic, height=max(1.2, 0.4 * len(t)), left=3.9, right=0.4,
                        legend=[s.dot(s.SERIES[1], "parameter lower"), s.dot(s.SERIES[0], "parameter higher")])
    ax.axvline(0, color=s.INK2, lw=1.1, ls=(0, (5, 3)), zorder=1)
    for i, (_, x) in enumerate(t.iterrows()):
        for side, colour, dy in (("down", s.SERIES[1], -0.13), ("up", s.SERIES[0], 0.13)):
            if math.isnan(x[side]):
                continue
            ax.plot([x[f"{side}_low"], x[f"{side}_high"]], [i + dy] * 2, color=colour, alpha=0.35, lw=5, solid_capstyle="butt", zorder=2)
            ax.plot(x[side], i + dy, "o", color=colour, ms=4.5, zorder=3)
        for dy, text, look in ((5.0, x["parameter"], {"fontsize": 8.5}),
                               (-5.5, f"{x['value']}, {x['step']}{'' if x['step_from_data'] else ' *'}", {"fontsize": 7, "color": s.INK2})):
            ax.annotate(text, (0, i), xycoords=("axes fraction", "data"), xytext=(-8, dy), textcoords="offset points", ha="right", va="center",
                        annotation_clip=False, **look)
    ax.set_yticks(range(len(t)), [""] * len(t))
    ax.set_ylim(len(t) - 0.4, -0.6)
    ax.set_xlabel("Change in points")
    ax.grid(axis="x")
    ax.spines["left"].set_visible(False)
    ax.xaxis.set_major_locator(MaxNLocator(8))
    return fig
