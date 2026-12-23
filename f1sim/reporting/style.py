"""The look every graph shares, and the facts every graph carries (DECISIONS.md D-060).

A graph leaves the project as one image file, so what a report says in its header is printed on the image: the
title, how to read it, and a footer with the run's facts. A synthetic run has the banner across the top.

Colours were checked by calculation for normal and colour-blind sight (OKLab distance under simulated protan
and deutan vision), not by eye:
- the primary team's cars and the car they are compared with take SERIES in order, in every graph;
- every other car is CONTEXT grey;
- BETTER and WORSE are used only for a difference whose interval excludes 0; UNCLEAR is one whose interval does not;
- COMPOUND follows the sidewall colours. The tyre's letter is always printed too.
"""
from __future__ import annotations

import functools
import re
from collections.abc import Callable, Sequence
from pathlib import Path

import matplotlib
from matplotlib import font_manager
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.font_manager import FontProperties
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle
from matplotlib.textpath import TextPath

from f1sim.demo import BANNER
from f1sim.errors import ConfigError

SURFACE, INK, INK2, GRID, AXIS = "#ffffff", "#191919", "#666666", "#e7e7e7", "#c2c2c2"
SERIES = ("#257de0", "#f47230", "#00b894")
CONTEXT, BAND = "#c2c2c2", "#efefef"
BETTER, WORSE, UNCLEAR = "#257de0", "#ec4647", "#a3a3a3"
WARNING = "#fbb315"
RAMP = ("#ffffff", "#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e")
COMPOUND = {"SOFT": "#dc3c3d", "MEDIUM": "#f2a600", "HARD": "#c2c2c2", "INTERMEDIATE": "#00a888", "WET": "#257de0"}
ON_COMPOUND = {"SOFT": "#ffffff", "MEDIUM": INK, "HARD": INK, "INTERMEDIATE": INK, "WET": "#ffffff"}

WIDTH, DPI = 10.0, 160
IMAGE_FORMATS = ("png", "svg")
_MARGIN = 0.3                                            # inches


@functools.cache
def _rc() -> dict[str, object]:
    installed = {f.name for f in font_manager.fontManager.ttflist}
    return {
        "font.family": ["Segoe UI" if "Segoe UI" in installed else "DejaVu Sans"], "font.size": 9, "text.color": INK,
        "axes.edgecolor": AXIS, "axes.linewidth": 0.8, "axes.labelcolor": INK2, "axes.labelsize": 8.5, "axes.titlesize": 9.5,
        "axes.titleweight": "bold", "axes.titlelocation": "left", "axes.spines.top": False, "axes.spines.right": False,
        "axes.axisbelow": True, "grid.color": GRID, "grid.linewidth": 0.7, "grid.linestyle": "-", "xtick.color": AXIS,
        "ytick.color": AXIS, "xtick.labelcolor": INK2, "ytick.labelcolor": INK2, "xtick.labelsize": 8.5, "ytick.labelsize": 8.5,
        "xtick.major.width": 0.8, "ytick.major.width": 0.8, "xtick.major.size": 3, "ytick.major.size": 0,
        "lines.linewidth": 1.6, "lines.solid_capstyle": "round", "lines.solid_joinstyle": "round", "svg.hashsalt": "f1sim",
    }


def styled(draw: Callable) -> Callable:
    """Run a drawing function under this style without changing matplotlib's settings for anyone else."""
    @functools.wraps(draw)
    def inner(*args, **kwargs):
        with matplotlib.rc_context(_rc()):
            return draw(*args, **kwargs)
    return inner


def facts_of(header: Sequence[str]) -> list[str]:
    """A report header's Markdown bullets as plain text, for the footer. The banner is drawn on its own."""
    skip = ("Plans:", "Integrity:", "Run time:")
    lines = [re.sub(r"[*`]", "", h[2:]) for h in header if h.startswith("- ")]
    return [x for x in lines if not x.startswith(skip)]


def mark(colour: str, label: str) -> Line2D:
    return Line2D([], [], color=colour, lw=2.4, label=label)


def swatch(colour: str, label: str) -> Patch:
    return Patch(facecolor=colour, label=label)


def dot(colour: str, label: str) -> Line2D:
    return Line2D([], [], color=colour, marker="o", markersize=6, lw=0, label=label)


@functools.lru_cache(maxsize=4096)
def _width(text: str, size: float, bold: bool = False) -> float:
    """Inches that `text` takes when printed at `size` points."""
    font = FontProperties(family=_rc()["font.family"], weight="bold" if bold else "normal")
    return float(TextPath((0, 0), text, size=size, prop=font).get_extents().width) / 72


def wrap(text: str, size: float, inches: float = WIDTH - 2 * _MARGIN) -> list[str]:
    """Lines no wider than `inches`, measured in the font they are printed in."""
    lines, line = [], ""
    for word in text.split():
        longer = f"{line} {word}".strip()
        if line and _width(longer, size) > inches:
            lines.append(line)
            longer = word
        line = longer
    return [*lines, line] if line else lines


def signed(value: float, digits: int) -> str:
    """With its sign, and the minus sign the axes use."""
    return f"{value:+.{digits}f}".replace("-", "\N{MINUS SIGN}")


def page(title: str, reading: str, header: Sequence[str], *, synthetic: bool, height: float, rows: int = 1, cols: int = 1,
         left: float = 0.65, right: float = 0.35, legend: Sequence[object] = (), hspace: float = 0.5, wspace: float = 0.35,
         ratios: Sequence[float] | None = None, sharex: bool | str = False, sharey: bool | str = False,
         panel_titles: bool = False) -> tuple[Figure, list[Axes]]:
    """A figure with its title, how to read it, the legend and the footer placed; `height` (inches) is the plot area.
    `hspace` and `wspace` are inches between panels. Returns the axes row by row."""
    notes = wrap(reading, 9)
    foot = wrap(" · ".join(facts_of(header)), 6.8)
    top = 0.28 + (0.32 if synthetic else 0.0) + 0.3 + 0.19 * len(notes) + (0.3 if legend else 0.0) + (0.32 if panel_titles else 0.14)
    bottom = 0.76 + 0.145 * len(foot)
    total = top + height + bottom
    fig = Figure(figsize=(WIDTH, total), dpi=DPI, facecolor=SURFACE)
    y = 1 - 0.24 / total
    if synthetic:
        fig.add_artist(Rectangle((0, 1 - 0.32 / total), 1, 0.32 / total, transform=fig.transFigure, facecolor=WARNING, edgecolor="none"))
        fig.text(0.5, 1 - 0.16 / total, BANNER, ha="center", va="center", fontsize=11, fontweight="bold")
        y -= 0.32 / total
    x = _MARGIN / WIDTH
    fig.text(x, y, title, ha="left", va="top", fontsize=13, fontweight="bold")
    y -= 0.3 / total
    for line in notes:
        fig.text(x, y, line, ha="left", va="top", fontsize=9, color=INK2)
        y -= 0.19 / total
    if legend:
        fig.legend(handles=list(legend), loc="upper left", bbox_to_anchor=(x - 0.004, y), ncols=len(legend), frameon=False, fontsize=8.5,
                   labelcolor=INK2, handlelength=1.4, handleheight=0.8, columnspacing=1.6, borderaxespad=0.0, borderpad=0.25)
    for i, line in enumerate(foot):
        fig.text(x, (0.12 + 0.145 * (len(foot) - 1 - i)) / total, line, ha="left", va="bottom", fontsize=6.8, color=INK2)
    inner_h, inner_w = height - hspace * (rows - 1), WIDTH - left - right - wspace * (cols - 1)
    grid = {"left": left / WIDTH, "right": 1 - right / WIDTH, "top": 1 - top / total, "bottom": bottom / total,
            "hspace": hspace / (inner_h / rows), "wspace": wspace / (inner_w / cols)}
    if ratios:
        grid["height_ratios"] = list(ratios)
    axes = fig.subplots(rows, cols, squeeze=False, sharex=sharex, sharey=sharey, gridspec_kw=grid)
    return fig, [ax for row in axes for ax in row]


def spread(values: Sequence[float], gap: float) -> list[float]:
    """The values moved apart so that neighbours are at least `gap` from each other, moved as little as is simple."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    groups: list[tuple[float, list[int]]] = []           # (centre, members)
    for i in order:
        groups.append((float(values[i]), [i]))
        while len(groups) > 1:
            (c1, m1), (c2, m2) = groups[-2], groups[-1]
            if c2 - c1 >= gap * (len(m1) + len(m2)) / 2:
                break
            groups[-2:] = [((c1 * len(m1) + c2 * len(m2)) / (len(m1) + len(m2)), m1 + m2)]
    out = [0.0] * len(values)
    for centre, members in groups:
        for k, i in enumerate(members):
            out[i] = centre + gap * (k - (len(members) - 1) / 2)
    return out


@styled
def save(fig: Figure, path: Path, title: str, header: Sequence[str] = ()) -> Path:
    """Write the image; its format is the suffix. The facts are also in the file's metadata."""
    path = Path(path)
    kind = path.suffix.lower().lstrip(".")
    if kind not in IMAGE_FORMATS:
        raise ConfigError(f"a graph is saved as {' or '.join(IMAGE_FORMATS)}, not {path.name!r}")
    path.parent.mkdir(parents=True, exist_ok=True)
    meta: dict[str, object] = {"Title": title, "Description": " | ".join(facts_of(header))}
    if kind == "svg":
        meta["Date"] = None                              # the same run gives the same file
    fig.savefig(path, format=kind, dpi=DPI, metadata=meta)
    return path
