"""The graphs of brief section 14 (DECISIONS.md D-060; MATHS.md 15). Each function returns a matplotlib Figure.

- `finish`, `finish_all`: finishing-position distributions, from an experiment;
- `positions`, `gaps`, `stints`: one simulated race, lap by lap;
- `strategies`: strategies against a reference, simulation by simulation, with intervals;
- `calibration`: how often a backtest's forecasts came true;
- `segment_map`: where on the lap a team gains and loses, from telemetry.

The numbers are computed by the same functions as the reports'. Nothing is smoothed.
"""
from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from typing import NamedTuple

import numpy as np
import pandas as pd
from matplotlib.axes import Axes
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator, MultipleLocator

from f1sim.estimation.explain import SegmentComparison
from f1sim.reporting import style as s
from f1sim.reporting.race import RaceView, finishing_order, gap_text
from f1sim.reporting.stats import driver_stats, wilson
from f1sim.strategy.evaluate import Evaluation
from f1sim.validation.calibration import EVENTS, reliability

EVENT_LABEL = {"win": "Win", "podium": "Podium", "points": "Points", "retire": "Not classified"}


# --- where the cars finish --------------------------------------------------------------------------------

def finish_table(classification: pd.DataFrame, entries: pd.DataFrame, confidence: float) -> pd.DataFrame:
    """Per car and result (1..n, then missing for not classified): the share of simulations, with its interval."""
    n_sims, rows = int(classification["sim"].nunique()), []
    by_car = dict(tuple(classification.groupby("car_index")))
    for e in entries.itertuples(index=False):
        pos = by_car[e.car_index]["position"].astype("Float64").to_numpy(dtype=float, na_value=np.nan)
        for place in (*range(1, len(entries) + 1), None):
            k = int(np.isnan(pos).sum() if place is None else (pos == place).sum())
            p = wilson(k, n_sims, confidence)
            rows.append({"car_index": e.car_index, "driver_code": e.driver_code, "position": place, "simulations": k,
                         "probability": p.value, "low": p.low, "high": p.high})
    return pd.DataFrame(rows).astype({"position": "Int16"})


@s.styled
def finish(classification: pd.DataFrame, entries: pd.DataFrame, cars: Sequence[int], confidence: float, title: str,
           header: Sequence[str], synthetic: bool) -> Figure:
    """The distribution of each of the primary team's cars."""
    t = finish_table(classification, entries, confidence)
    stats = {d.car_index: d for d in driver_stats(classification, entries, confidence)}
    n = len(entries)
    fig, axes = s.page(f"Finishing positions: {title}",
                       f"The share of simulations in which each car finished in each place. Thin lines are {confidence:.0%} intervals for "
                       "the number of simulations run; they do not cover errors in the model.",
                       header, synthetic=synthetic, height=2.15 * len(cars) + 0.55 * (len(cars) - 1), rows=len(cars), hspace=0.55,
                       sharex=True, sharey=True, panel_titles=True)
    top = 100 * t[t["car_index"].isin(cars)]["high"].max()
    for k, (ax, car) in enumerate(zip(axes, cars)):
        d, rows = stats[car], t[t["car_index"] == car]
        x = np.array([*range(1, n + 1), n + 2.0])                      # a gap, then not classified
        y, low, high = (100 * rows[c].to_numpy(dtype=float) for c in ("probability", "low", "high"))
        ax.bar(x, y, width=0.62, color=[s.SERIES[k]] * n + [s.UNCLEAR])
        ax.vlines(x, low, high, color=s.INK, lw=0.8)
        for i in {int(np.argmax(y[:n])), n}:
            ax.annotate(f"{y[i]:.0f}%", (x[i], high[i]), xytext=(0, 3), textcoords="offset points", ha="center", fontsize=8.5)
        mean = "–" if math.isnan(d.mean_position.value) else f"P{d.mean_position.value:.1f}"
        ax.set_title(f"{d.driver_code}: average {mean} when classified; win {d.p_win.value:.0%}, podium {d.p_podium.value:.0%}, "
                     f"points {d.p_points.value:.0%}, not classified {d.p_not_classified.value:.0%}")
        ax.set_xticks(x, [*map(str, range(1, n + 1)), "Not\nclassified"])
        ax.tick_params(axis="x", length=0, labelbottom=True)
        ax.set_ylabel("% of simulations")
        ax.yaxis.set_major_locator(MaxNLocator(5, integer=True))
        ax.grid(axis="y")
        ax.set_xlim(0.3, n + 2.7)
        ax.set_ylim(0, top * 1.12)
    axes[-1].set_xlabel("Finishing position")
    return fig


@s.styled
def finish_all(classification: pd.DataFrame, entries: pd.DataFrame, cars: Sequence[int], confidence: float, title: str,
               header: Sequence[str], synthetic: bool) -> Figure:
    """Every car's distribution as a grid, in order of the average place with a car that is not classified last."""
    t, n = finish_table(classification, entries, confidence), len(entries)
    p = t.assign(place=t["position"].astype("Float64").fillna(n + 1).astype(int)).pivot(index="car_index", columns="place", values="probability")
    order = (p * p.columns.to_numpy()).sum(axis=1).sort_values(kind="stable").index
    grid = 100 * p.loc[order].to_numpy()
    fig, (ax,) = s.page(f"Finishing positions of every car: {title}",
                        "Each row is a car and adds up to 100%. Darker is more likely; places of 10% or more have their number. Rows are in order "
                        "of average result, counting a car that was not classified as last.",
                        header, synthetic=synthetic, height=0.27 * n, left=0.85, right=1.1)
    cmap, top = LinearSegmentedColormap.from_list("places", s.RAMP), max(20.0, float(grid.max()))
    x = np.array([*np.arange(0.5, n + 1), n + 0.9, n + 1.9])           # a gap before the last column
    shown = np.insert(grid, n, np.nan, axis=1)
    mesh = ax.pcolormesh(x, np.arange(n + 1) - 0.5, shown, cmap=cmap, vmin=0, vmax=top, edgecolors=s.SURFACE, linewidth=1.2)
    centre = [*range(1, n + 1), n + 1.4]
    for i, j in zip(*np.nonzero(grid >= 10)):
        ax.text(centre[j], i, f"{grid[i, j]:.0f}", ha="center", va="center", fontsize=7.5, color="#ffffff" if grid[i, j] > 0.52 * top else s.INK)
    codes = entries.set_index("car_index")["driver_code"]
    ax.set_yticks(range(n), [codes[c] for c in order])
    for tick, car in zip(ax.get_yticklabels(), order):
        tick.set(color=s.INK if car in cars else s.INK2, fontweight="bold" if car in cars else "normal")
    ax.set_xticks(centre, [*map(str, range(1, n + 1)), "Not\nclassified"])
    ax.tick_params(length=0)
    ax.invert_yaxis()
    ax.set_xlabel("Finishing position")
    for side in ("left", "bottom"):
        ax.spines[side].set_visible(False)
    box = ax.get_position()
    bar = fig.colorbar(mesh, cax=fig.add_axes((box.x1 + 0.025, box.y1 - 0.4 * box.height, 0.011, 0.4 * box.height)))
    bar.outline.set_visible(False)
    bar.ax.tick_params(length=0)
    bar.ax.yaxis.set_major_locator(MaxNLocator(5))
    bar.set_label("% of simulations")
    return fig


# --- one race, lap by lap ---------------------------------------------------------------------------------

class Band(NamedTuple):
    kind: str
    first: float
    last: float


def neutral_bands(view: RaceView) -> list[Band]:
    """The laps under a Safety Car or VSC, and the laps a red flag came on. An END event is on the first racing lap."""
    out, open_at, ev = [], {}, view.frames["events"].sort_values("lap", kind="stable")
    for e in ev.itertuples(index=False):
        kind, _, what = str(e.kind).partition("_")
        if kind in ("SC", "VSC") and what == "START":
            open_at[kind] = int(e.lap)
        elif kind in ("SC", "VSC") and what == "END" and kind in open_at:
            out.append(Band(kind, open_at.pop(kind), int(e.lap) - 1))
        elif e.kind == "RED_FLAG":
            out.append(Band("Red flag", int(e.lap), int(e.lap)))
    return sorted(out + [Band(k, lap, view.n_laps) for k, lap in open_at.items()], key=lambda b: b.first)


def _bands_text(bands: Sequence[Band]) -> str:
    return " Grey bands are neutralised laps." if bands else ""


def _draw_bands(ax: Axes, bands: Sequence[Band], n_laps: int) -> None:
    last = -math.inf
    for b in bands:
        ax.axvspan(b.first - 0.5, b.last + 0.5, color=s.BAND, lw=0, zorder=0)
        at = (b.first + b.last) / 2
        if at - last > 0.045 * n_laps:                                  # labels of bands this close would overlap
            ax.annotate(b.kind, (at, 1), xycoords=("data", "axes fraction"), xytext=(0, 3), textcoords="offset points", ha="center",
                        fontsize=7.5, color=s.INK2)
            last = at


def _palette(view: RaceView, cars: Sequence[int], against: int | None) -> dict[int, str]:
    chosen = [*cars[:2], *([] if against is None or against in cars else [against])]
    return dict(zip(chosen, (*s.SERIES[:len(cars[:2])], s.SERIES[2])))


def _race_legend(view: RaceView, colours: Mapping[int, str], pits: bool = True) -> list[object]:
    return [*(s.mark(c, view.code(i)) for i, c in colours.items()), s.mark(s.CONTEXT, "other cars"),
            *([s.dot(s.INK2, "pit stop")] if pits else [])]


def _out(view: RaceView) -> set[int]:
    c = view.frames["classification"]
    return set(c.loc[c["finish_status"] == "RETIRED", "car_index"].astype(int))


@s.styled
def positions(view: RaceView, cars: Sequence[int], against: int | None, title: str, header: Sequence[str], synthetic: bool) -> Figure:
    n, laps = len(view.entries), view.n_laps
    colours, bands = _palette(view, cars, against), neutral_bands(view)
    fig, (ax,) = s.page(f"Position by lap: {title}, simulation {view.sim}",
                        "One simulated race, which is one possible outcome and not a forecast. From the grid to the result, which includes "
                        f"penalties.{' A cross is a retirement.' if _out(view) else ''}{_bands_text(bands)}",
                        header, synthetic=synthetic, height=0.235 * n, left=0.75, right=0.75, legend=_race_legend(view, colours))
    _draw_bands(ax, bands, laps)
    result = view.frames["classification"].set_index("car_index")["position"]
    grid = view.entries.set_index("car_index")["grid_position"]
    out = _out(view)
    for car in sorted(view.entries["car_index"], key=lambda c: c in colours):          # the coloured cars on top
        rows, colour = view.rows("laps", car).sort_values("lap"), colours.get(car, s.CONTEXT)
        front = car in colours
        x, y = [0, *rows["lap"].astype(int)], [int(grid[car]), *rows["position"].astype(int)]
        if car in out:
            ax.plot(x[-1], y[-1], marker="x", color=colour if front else s.INK2, ms=5, mew=1.4, zorder=5)
            ax.annotate(view.code(car), (x[-1], y[-1]), xytext=(5, 0), textcoords="offset points", va="center", fontsize=7.5, color=s.INK2, zorder=6)
        elif pd.notna(result[car]):
            x, y = [*x, laps + 1.5], [*y, int(result[car])]
            ax.text(laps + 2.1, y[-1], view.code(car), va="center", fontsize=8.5, color=s.INK if front else s.INK2, fontweight="bold" if front else "normal")
        ax.plot(x, y, color=colour, lw=2.0 if front else 1.1, zorder=3 if front else 2)
        if front:
            stops = rows[rows["pit_in"]]
            ax.plot(stops["lap"], stops["position"], "o", color=colour, ms=7, mec=s.SURFACE, mew=1.4, zorder=4)
    ax.set_yticks(range(1, n + 1), [f"{view.code(int(c))}  {g}" for g, c in sorted((int(g), c) for c, g in grid.items())])
    for tick, car in zip(ax.get_yticklabels(), grid.sort_values().index):
        tick.set(color=s.INK if car in colours else s.INK2, fontweight="bold" if car in colours else "normal")
    ax.set_xlim(-0.5, laps + 1.5)
    ax.set_ylim(n + 0.6, 0.4)
    ax.set_xticks([x for x in range(0, laps - 3, 10)] + [laps + 1.5], ["Grid", *(str(x) for x in range(10, laps - 3, 10)), "Result"])
    ax.set_xlabel("Lap")
    ax.grid(axis="x")
    return fig


@s.styled
def gaps(view: RaceView, cars: Sequence[int], against: int | None, title: str, header: Sequence[str], synthetic: bool) -> Figure:
    colours, laps, bands = _palette(view, cars, against), view.frames["laps"], neutral_bands(view)
    front = laps[laps["car_index"].isin(list(colours))]
    limit = max(30.0, 1.12 * float(front["gap_to_leader_s"].max()) if len(front) else 0.0)
    hidden = int((laps.sort_values("lap").groupby("car_index")["gap_to_leader_s"].last() > limit).sum())
    more = "" if not hidden else (" 1 car ends further back than the graph shows." if hidden == 1 else
                                  f" {hidden} cars end further back than the graph shows.")
    fig, (ax,) = s.page(f"Gap to the leader by lap: {title}, simulation {view.sim}",
                        "Seconds behind the first car to complete each lap. When the leader pits, every gap shrinks at once; under a Safety Car "
                        f"the field closes up. One simulated race, not a forecast.{_bands_text(bands)}{more}",
                        header, synthetic=synthetic, height=4.4, right=0.75, legend=_race_legend(view, colours))
    _draw_bands(ax, bands, view.n_laps)
    out, ends = _out(view), {}
    for car in sorted(view.entries["car_index"], key=lambda c: c in colours):
        rows, colour = view.rows("laps", car).sort_values("lap"), colours.get(car, s.CONTEXT)
        if not len(rows):
            continue
        on_top = car in colours
        ax.plot(rows["lap"], rows["gap_to_leader_s"], color=colour, lw=2.0 if on_top else 1.0, zorder=3 if on_top else 2)
        last = rows.iloc[-1]
        if car in out and last["gap_to_leader_s"] <= limit:
            ax.plot(last["lap"], last["gap_to_leader_s"], marker="x", color=colour if on_top else s.INK2, ms=5, mew=1.4, zorder=5)
        if on_top:
            stops = rows[rows["pit_in"]]
            ax.plot(stops["lap"], stops["gap_to_leader_s"], "o", color=colour, ms=7, mec=s.SURFACE, mew=1.4, zorder=4)
            ends[car] = (float(last["lap"]), float(last["gap_to_leader_s"]))
    for (car, (x, y)), at in zip(ends.items(), s.spread([y for _, y in ends.values()], 0.05 * limit)):
        ax.annotate(view.code(car), (x, y), xytext=(view.n_laps * 1.025, at), va="center", fontsize=8.5, fontweight="bold", annotation_clip=False,
                    arrowprops={"arrowstyle": "-", "color": s.AXIS, "lw": 0.8, "shrinkA": 1, "shrinkB": 2})
    ax.set_xlim(0.5, view.n_laps + 0.5)
    ax.set_ylim(limit, -0.03 * limit)
    ax.xaxis.set_major_locator(MultipleLocator(10))
    ax.set_xlabel("Lap")
    ax.set_ylabel("Gap to the leader (s)")
    ax.grid(axis="y")
    return fig


@s.styled
def stints(view: RaceView, cars: Sequence[int], title: str, header: Sequence[str], synthetic: bool) -> Figure:
    order, bands = finishing_order(view), neutral_bands(view)
    used = [c for c in s.COMPOUND if (view.frames["laps"]["compound"] == c).any()]
    fig, (ax,) = s.page(f"Tyres by lap: {title}, simulation {view.sim}",
                        "Each bar is one set of tyres, with its compound's letter and its laps. Cars are in finishing order. "
                        f"One simulated race, not a forecast.{_bands_text(bands)}",
                        header, synthetic=synthetic, height=0.27 * len(order), left=0.95, right=1.15,
                        legend=[s.swatch(s.COMPOUND[c], f"{c[0]}  {c.capitalize()}") for c in used])
    _draw_bands(ax, bands, view.n_laps)
    top, names = order.iloc[0], []
    for i, r in enumerate(order.itertuples(index=False)):
        for st in view.stints(r.car_index):
            length = st.last - st.first + 1
            ax.barh(i, length, left=st.first - 0.5, height=0.62, color=s.COMPOUND[st.compound], edgecolor=s.SURFACE, linewidth=1.5, zorder=2)
            text = f"{st.compound[0]} {length}" if length >= 0.07 * view.n_laps else st.compound[0] if length >= 0.025 * view.n_laps else ""
            ax.text(st.first - 0.5 + length / 2, i, text, ha="center", va="center", fontsize=7.5, color=s.ON_COMPOUND[st.compound], zorder=3)
        names.append(f"{r.position if pd.notna(r.position) else '–'}  {r.driver_code}")
        ax.text(view.n_laps + 1.3, i, gap_text(r, top.total_time_s, top.laps_completed), va="center", fontsize=8, color=s.INK2)
    ax.set_yticks(range(len(order)), names)
    for tick, car in zip(ax.get_yticklabels(), order["car_index"]):
        tick.set(color=s.INK if car in cars else s.INK2, fontweight="bold" if car in cars else "normal")
    ax.set_ylim(len(order) - 0.4, -0.6)
    ax.set_xlim(0.5, view.n_laps + 0.5)
    ax.xaxis.set_major_locator(MultipleLocator(10))
    ax.set_xlabel("Lap")
    ax.spines["left"].set_visible(False)
    return fig


# --- strategies -------------------------------------------------------------------------------------------

def short_plan(label: str) -> str:
    """`leclerc MEDIUM@29,HARD / hamilton MEDIUM@29,HARD` -> `both cars M@29,H`"""
    text = re.sub("|".join(s.COMPOUND), lambda m: m.group()[0], label)
    plans = [part.partition(" ")[2] for part in text.split(" / ")]
    return f"both cars {plans[0]}" if len(plans) > 1 and len(set(plans)) == 1 else text


@s.styled
def strategies(panels: Mapping[str, Evaluation], reference: str, title: str, header: Sequence[str], synthetic: bool,
               note: str = "") -> Figure:
    """Team points of each strategy minus the reference's, one panel per set of tyre costs."""
    first = next(iter(panels.values()))
    names, labels = [n for n in first.names if n != reference], {n: short_plan(x) for n, x in zip(first.names, first.labels)}
    diffs = {k: [ev.paired(ev.names.index(n), ev.names.index(reference))["team points"] for n in names] for k, ev in panels.items()}
    fig, axes = s.page(f"Strategies against the {reference}: {title}",
                       f"Expected points for the team, minus those of the {reference} ({labels[reference]}) in the same simulations. M@29 is mediums "
                       f"to the end of lap 29. The pale bars are {first.confidence:.0%} intervals for the number of simulations run. {note}".strip(),
                       header, synthetic=synthetic, height=0.46 * len(names), cols=len(panels), left=2.9, right=0.35, wspace=0.3,
                       sharex=True, sharey=True, panel_titles=True,
                       legend=[s.dot(s.BETTER, "better"), s.dot(s.WORSE, "worse"), s.dot(s.UNCLEAR, "interval includes 0")])
    ends = [v for d in diffs.values() for iv in d for v in (iv.low, iv.high) if math.isfinite(v)] + [0.0]
    low, high = min(ends), max(ends)
    pad = 0.17 * ((high - low) or 1.0)
    for ax, (label, rows) in zip(axes, diffs.items()):
        ax.axvline(0, color=s.INK2, lw=1.1, ls=(0, (5, 3)), zorder=1)
        for i, iv in enumerate(rows):
            colour = s.UNCLEAR if not iv.excludes_zero else s.BETTER if iv.value > 0 else s.WORSE
            ax.plot([iv.low, iv.high], [i, i], color=colour, alpha=0.35, lw=7, solid_capstyle="butt", zorder=2)
            ax.plot(iv.value, i, "o", color=colour, ms=5, zorder=3)
            right = iv.value >= 0                                      # the number goes on the side away from the reference line
            ax.annotate(s.signed(iv.value, 2), (iv.high if right else iv.low, i), xytext=(6 if right else -6, 0), textcoords="offset points",
                        ha="left" if right else "right", va="center", fontsize=8.5)
        ax.set_title(label[0].upper() + label[1:])
        ax.set_xlabel("Team points against the reference")
        ax.grid(axis="x")
        ax.set_xlim(low - pad, high + pad)
        ax.set_ylim(len(names) - 0.4, -0.6)
        ax.spines["left"].set_visible(False)
        ax.xaxis.set_major_locator(MaxNLocator(6))
    axes[0].set_yticks(range(len(names)), [""] * len(names))
    for i, n in enumerate(names):
        for dy, text, look in ((5.5, n, {"fontsize": 9, "fontweight": "bold"}), (-5.5, labels[n], {"fontsize": 7, "color": s.INK2})):
            axes[0].annotate(text, (0, i), xycoords=("axes fraction", "data"), xytext=(-8, dy), textcoords="offset points", ha="right", va="center",
                             annotation_clip=False, **look)
    return fig


# --- calibration ------------------------------------------------------------------------------------------

@s.styled
def calibration(forecasts: pd.DataFrame, outcomes: pd.DataFrame, label: str, confidence: float, header: Sequence[str]) -> Figure:
    """Reliability of one predictor's win, podium, points and not-classified forecasts over a backtest's races."""
    t, races = reliability(forecasts, outcomes, confidence), outcomes["event_id"].nunique()
    fig, axes = s.page(f"Do the probabilities come true? {label} over {races} races",
                       "Forecasts are grouped by the probability they gave. On the dashed line, events happen as often as forecast; above it, more "
                       f"often. Lines are {confidence:.0%} intervals. They treat every car as independent, which cars in one race are not, so the true "
                       "ones are wider. The numbers along the bottom count forecasts.",
                       header, synthetic=False, height=7.3, rows=2, cols=2, left=0.8, hspace=0.85, wspace=0.8, panel_titles=True)
    for ax, event in zip(axes, EVENTS):
        g = t[t["event"] == event]
        ax.plot([0, 100], [0, 100], color=s.INK2, lw=1.1, ls=(0, (5, 3)), zorder=1)
        x, y = 100 * g["forecast"], 100 * g["happened"]
        ax.vlines(x, 100 * g["low"], 100 * g["high"], color=s.SERIES[0], lw=1.6, zorder=2)
        ax.plot(x, y, "o", color=s.SERIES[0], ms=8, mec=s.SURFACE, mew=1.4, zorder=3)
        for at, n in zip(s.spread(list(x), 7.0), g["forecasts"]):
            ax.text(at, -8, str(n), ha="center", va="center", fontsize=7.5, color=s.INK2)
        expected, count = (g["forecast"] * g["forecasts"]).sum(), int(round((g["happened"] * g["forecasts"]).sum()))
        ax.set_title(f"{EVENT_LABEL[event]}: {expected:.0f} expected, {count} happened")
        ax.set_xlim(-3, 103)
        ax.set_ylim(-13, 103)
        ax.set_xticks(range(0, 101, 20), [f"{v}%" for v in range(0, 101, 20)])
        ax.set_yticks(range(0, 101, 20), [f"{v}%" for v in range(0, 101, 20)])
        ax.set_xlabel("Forecast probability")
        ax.set_ylabel("How often it happened")
        ax.grid(axis="y")
    return fig


# --- where on the lap the time is ---------------------------------------------------------------------------

@s.styled
def segment_map(c: SegmentComparison, names: Mapping[str, str], title: str, header: Sequence[str]) -> Figure:
    """Speed, the time gained or lost in each segment, and its running total, along the lap."""
    seg, edges = c.segmentation, c.segmentation.boundaries_m
    team, rival = names.get(c.team, c.team), names.get(c.rival, c.rival)
    fig, (speed, each, total) = s.page(
        f"Where {team} gains and loses against {rival}: {title}",
        f"Measured from {c.session} telemetry, not simulated: {c.laps[0]} laps of {team} and {c.laps[1]} of {rival}, as the mean of each team's two "
        "drivers. Car and driver cannot be separated. A segment is grey when its 95% interval includes 0.",
        header, synthetic=False, height=7.0, rows=3, hspace=0.5, ratios=(1.15, 1.25, 1.0), sharex=True, panel_titles=True, left=0.75,
        legend=[s.mark(s.SERIES[0], team), s.mark(s.SERIES[1], rival), s.swatch(s.BETTER, f"{team} faster"),
                s.swatch(s.WORSE, f"{team} slower"), s.swatch(s.UNCLEAR, "not distinguishable")])
    for ax in (speed, each, total):
        for end in seg.sector_ends_m[:2]:
            ax.axvline(end, color=s.AXIS, lw=0.8, zorder=0)
        ax.grid(axis="y")
    grid, ours, theirs = c.speed
    speed.plot(grid, theirs, color=s.SERIES[1], lw=1.4)
    speed.plot(grid, ours, color=s.SERIES[0], lw=1.4)
    speed.set_title("Speed (km/h), median lap", pad=15)
    for k, (a, b) in enumerate(zip((0.0, *seg.sector_ends_m[:2]), seg.sector_ends_m), start=1):
        speed.annotate(f"Sector {k}", ((a + b) / 2, 1), xycoords=("data", "axes fraction"), xytext=(0, 1), textcoords="offset points", ha="center",
                       fontsize=8, color=s.INK2)
    d, low, high = 1000 * c.difference, 1000 * c.low, 1000 * c.high
    clear = (low > 0) | (high < 0)
    gap = 0.0012 * seg.lap_length_m
    colours = [s.UNCLEAR if not ok else s.BETTER if v < 0 else s.WORSE for v, ok in zip(d, clear)]
    middle, width = (edges[:-1] + edges[1:]) / 2, np.maximum(np.diff(edges) - gap, gap)
    each.bar(middle, d, width=width, color=colours, alpha=0.2, zorder=1)                                # how long the segment is
    each.bar(middle, d, width=np.minimum(width, 0.009 * seg.lap_length_m), color=colours, zorder=2)     # how much time it is
    each.vlines(middle, low, high, color=s.INK, lw=0.7, zorder=3)
    each.axhline(0, color=s.AXIS, lw=0.8, zorder=1)
    for i in sorted(np.flatnonzero(clear), key=lambda i: -abs(d[i]))[:5]:
        up = d[i] > 0
        each.annotate(s.signed(d[i], 0), (middle[i], high[i] if up else low[i]), xytext=(0, 3 if up else -3),
                      textcoords="offset points", ha="center", va="bottom" if up else "top", fontsize=8)
    each.margins(y=0.14)
    each.set_title(f"Each segment: {team} minus {rival} (ms per lap). Pale areas show the segment's length; the five largest coloured bars have their value")
    run = np.concatenate([[0.0], np.cumsum(c.difference)])
    total.plot(edges, run, color=s.INK, lw=1.6)
    total.axhline(0, color=s.AXIS, lw=0.8, zorder=1)
    total.margins(y=0.14)
    total.set_title(f"Running total (s): {s.signed(c.total.value, 3)} over the lap [{s.signed(c.total.low, 3)}, {s.signed(c.total.high, 3)}]; "
                    f"below 0, {team} is ahead")
    total.set_xlabel("Distance along the lap (m)")
    total.set_xlim(0, seg.lap_length_m)
    return fig
