"""Past experiments side by side: `f1sim experiments compare` (brief 14; DECISIONS.md D-058).

Two experiments on the same race, the same cars and the same master seed share their random numbers, so they are
compared simulation by simulation, as strategies are (MATHS.md 16). Any other two are treated as independent:
the difference of means with a Welch interval. The report says which was used, and lists what differs between
the experiments' inputs.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats as st

from f1sim.errors import ConfigError
from f1sim.experiments import storage
from f1sim.models.params import ResolvedParameterSet
from f1sim.reporting.aggregate import value_text
from f1sim.reporting.header import experiment_header, num, pct, plans_text, table
from f1sim.reporting.stats import Estimate, mean_interval, team_table, wilson

SHOWN = 25                         # parameter differences listed


@dataclass(frozen=True)
class Loaded:
    folder: Path
    manifest: dict[str, Any]
    entries: pd.DataFrame
    classification: pd.DataFrame

    @property
    def label(self) -> str:
        return self.manifest["name"]

    def outcomes(self) -> dict[str, tuple[np.ndarray, bool]]:
        """Outcome -> (one value per simulation, NaN where it does not apply; whether it is a yes or no)."""
        out: dict[str, tuple[np.ndarray, bool]] = {}
        n = self.manifest["n_simulations"]
        t = team_table(self.classification, self.entries, self.manifest["primary"]["team_id"]).reindex(range(n))
        out["team points"] = t["points"].to_numpy(dtype=float), False
        best = t["best"].astype("Float64").to_numpy(dtype=float, na_value=np.nan)
        out["either car wins"] = (best == 1).astype(float), True
        out["either car on the podium"] = (best <= 3).astype(float), True
        for d in self.manifest["primary"]["driver_ids"]:
            e = self.entries[self.entries["driver_id"] == d].iloc[0]
            rows = self.classification[self.classification["car_index"] == e["car_index"]].sort_values("sim")
            pos, who = rows["position"].astype("Float64").to_numpy(dtype=float, na_value=np.nan), e["driver_code"]
            out[f"{who} points"] = rows["points"].to_numpy(dtype=float), False
            out[f"{who} position when classified"] = pos, False
            out[f"{who} wins"] = (pos == 1).astype(float), True
            out[f"{who} on the podium"] = (pos <= 3).astype(float), True
            out[f"{who} classified"] = np.isfinite(pos).astype(float), True
        return out


def load(folder: Path) -> Loaded:
    return Loaded(folder, storage.read_manifest(folder), storage.read_table(folder, "entries"), storage.read_table(folder, "classification"))


def why_not_paired(a: Loaded, b: Loaded) -> str | None:
    """None when simulation i of both used the same random numbers."""
    ma, mb = a.manifest, b.manifest
    if ma["event_id"] != mb["event_id"]:
        return "they are different races"
    if ma["master_seed"] != mb["master_seed"]:
        return "their master seeds differ"
    if ma["model_version"] != mb["model_version"]:
        return "different engine versions made them"
    if a.entries["car_id"].tolist() != b.entries["car_id"].tolist():
        return "their cars differ"
    if ma["sample_parameter_uncertainty"] != mb["sample_parameter_uncertainty"]:
        return "only one sampled the parameters' uncertainty"
    return None


def difference(x: np.ndarray, y: np.ndarray, paired: bool, confidence: float) -> Estimate:
    """Mean of y minus mean of x. Paired: over the simulations where both have a value."""
    if paired:
        n = min(x.size, y.size)
        d = y[:n] - x[:n]
        return mean_interval(d[np.isfinite(d)], confidence)
    x, y = x[np.isfinite(x)], y[np.isfinite(y)]
    if x.size < 2 or y.size < 2:
        return Estimate(math.nan, math.nan, math.nan, 0)
    vx, vy = float(x.var(ddof=1)) / x.size, float(y.var(ddof=1)) / y.size
    d = float(y.mean() - x.mean())
    if vx + vy == 0:
        return Estimate(d, d, d, x.size + y.size)
    df = (vx + vy) ** 2 / (vx ** 2 / (x.size - 1) + vy ** 2 / (y.size - 1))
    half = float(st.t.ppf(0.5 + confidence / 2, df)) * math.sqrt(vx + vy)
    return Estimate(d, d - half, d + half, x.size + y.size)


def _value(x: np.ndarray, yes_no: bool, confidence: float) -> str:
    x = x[np.isfinite(x)]
    return pct(wilson(int(x.sum()), x.size, confidence)) if yes_no else num(mean_interval(x, confidence))


def _grid(a: Loaded, b: Loaded, shown: int = 5) -> str | None:
    """Whose starting place differs between two runs of the same cars, the largest moves first."""
    x, y = (r.entries.set_index("driver_code")["grid_position"].astype(int) for r in (a, b))
    if set(x.index) != set(y.index):
        return None
    moves = sorted(((abs(int(x[d] - y[d])), int(x[d]), d) for d in x.index if x[d] != y[d]), key=lambda m: (-m[0], m[1]))
    if not moves:
        return None
    text = ", ".join(f"{d} P{x[d]} against P{y[d]}" for _, _, d in moves[:shown])
    return text + (f" and {len(moves) - shown} more" if len(moves) > shown else "")


def _inputs(a: Loaded, b: Loaded) -> list[str]:
    pa, pb = (ResolvedParameterSet.from_dict(storage.read_inputs(x.folder)["params"]) for x in (a, b))
    diffs = pb.diff(pa)
    values = [d for d in diffs if d.kind != "changed" or d.baseline.value != d.current.value or d.baseline.uncertainty != d.current.uncertainty]
    lines = []
    for key, label in (("scenario", "Scenario"), ("data_snapshot_id", "Data snapshot"), ("estimation_model", "Model"), ("model_version", "Engine"),
                       ("n_simulations", "Simulations"), ("master_seed", "Master seed")):
        va, vb = (x.manifest.get(key) or "not recorded" for x in (a, b))
        if va != vb:
            lines.append(f"- **{label}:** {va} against {vb}")
    if grid := _grid(a, b):
        lines.append(f"- **Grid:** {grid}")
    if a.manifest["strategies"] != b.manifest["strategies"]:
        lines.append(f"- **Plans:** {plans_text(a.manifest['strategies'])} against {plans_text(b.manifest['strategies'])}")
    if not values:
        return lines + ["- **Parameters:** the same values.", ""] if lines else ["Nothing: the inputs are the same.", ""]
    mine = a.manifest["primary"]["car_ids"]
    shared = [d.name for d in values if not any(car in d.name for car in mine)]      # not the primary cars' own strategy
    if shared and a.manifest["strategies"] != b.manifest["strategies"]:
        lines.append(f"- **These differences are not the effect of the plans alone:** {len(shared)} other inputs changed too, such as "
                     f"`{shared[0]}`. `f1sim compare` runs strategies in one and the same race.")
    lines += [f"- **Parameters:** {len(values)} differ" + (f"; the first {SHOWN} are:" if len(values) > SHOWN else ":"), ""]
    show = lambda p: "–" if p is None else value_text(p.value) + (f" ± {p.uncertainty.sd:.3g}" + (" (t4 scale)" if p.uncertainty.kind == "t4" else "") if p.uncertainty and p.uncertainty.sd else "")  # noqa: E731
    return lines + table(["Parameter", a.label, b.label], [[f"`{d.name}`", show(d.baseline), show(d.current)] for d in values[:SHOWN]])


def render_comparison(folders: list[Path], confidence: float) -> str:
    """The first experiment is the reference."""
    if len(folders) < 2:
        raise ConfigError("give at least two experiments to compare")
    if len(set(folders)) != len(folders):
        raise ConfigError("the same experiment is given twice")
    runs = [load(f) for f in folders]
    ref = runs[0]
    primaries = {tuple(r.manifest["primary"]["driver_ids"]) for r in runs}
    if len(primaries) > 1:
        raise ConfigError("the experiments report different primary drivers")
    names = [r.label if [x.label for x in runs].count(r.label) == 1 else f"{r.label} ({r.manifest['experiment_id'][:16]})" for r in runs]
    lines = ["# Experiments compared", ""]
    for r, name in zip(runs, names):
        lines += [f"## {name}" + (" (the reference)" if r is ref else ""), "", *experiment_header(r.manifest), ""]
    out = [r.outcomes() for r in runs]
    lines += ["## Outcomes", ""] + table(["Outcome"] + names, [[k] + [_value(o[k][0], o[k][1], confidence) for o in out] for k in out[0]])
    for r, name, o in zip(runs[1:], names[1:], out[1:]):
        reason = why_not_paired(ref, r)
        lines += [f"## {name} minus {names[0]}", "",
                  "Compared simulation by simulation: both used the same random numbers." if reason is None else
                  f"Compared as independent runs, because {reason}. Small differences are harder to see this way.", ""]
        rows = []
        for k, (y, yes_no) in o.items():
            d = difference(out[0][k][0], y, reason is None, confidence)
            clear = not math.isnan(d.low) and (d.low > 0 or d.high < 0)
            text = pct(d, signed=True) if yes_no else num(d, signed=True)
            rows.append([k, f"**{text}**" if clear else text, "distinguishable from zero" if clear else "not distinguishable from zero"])
        lines += table(["Outcome", f"Difference ({confidence:.0%} interval)", ""], rows)
        lines += ["What differs in the inputs:", ""] + _inputs(ref, r)
    return "\n".join(lines)
