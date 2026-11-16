"""Overtaking calibration for model v3 (MATHS.md 8; DECISIONS.md D-052).

**What is counted.** On-track passes: between the end of lap l - 1 and the end of lap l, two cars swap
order at the line. Counted only when:
- l >= 2 (the start is not modelled);
- neither car pitted at the end of either lap;
- neither lap is under, or straight after, a Safety Car, VSC or red flag.

`count_swaps` applies this rule to real laps (`observed_passes`) and to a simulated race
(`simulated_passes`), so the two are counted the same way.

**The calibration.** The user's per-circuit priors keep their shape (`overtaking_prior`). For race k, one
scale s multiplies every circuit's maximum chance, p_max = min(1, s x prior p_max). Each earlier race j is
simulated at a grid of scales with model v2's inputs from j's own race-start view, and s is chosen so that
the simulated pass counts match the real ones:

    s = argmin  sum_j (log(sim_j(s) + 1) - log(obs_j + 1))^2 + w0 (log s)^2

Here sim_j is interpolated linearly in log s between grid points, and w0 is the prior's weight in races.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from f1sim.data.asof import DataView
from f1sim.estimation.incidents import neutral_periods
from f1sim.models.race import GREEN, RaceResult

SCALES = (0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0)


def count_swaps(position: np.ndarray, pit_in: np.ndarray, neutral: set[int]) -> int:
    """Pairs that swap order at the line between consecutive laps (module docstring).

    `position` (n, L): order at the line at the end of each lap, NaN where the lap was not completed.
    `pit_in` (n, L): the car entered the pits at the end of that lap. `neutral`: 1-based laps under, or
    straight after, a neutralisation.
    """
    n, laps = position.shape
    total = 0
    for lap in range(1, laps):                          # lap index; 1-based lap number lap + 1 >= 2
        number = lap + 1
        if number in neutral or number - 1 in neutral:
            continue
        before, after = position[:, lap - 1], position[:, lap]
        ok = np.isfinite(before) & np.isfinite(after) & ~pit_in[:, lap] & ~pit_in[:, lap - 1]
        idx = np.flatnonzero(ok)
        if idx.size < 2:
            continue
        seq = after[idx[np.argsort(before[idx], kind="stable")]]
        total += int(np.sum(seq[:, None] > seq[None, :], where=np.triu(np.ones((seq.size, seq.size), bool), 1)))
    return total


def _neutral_from_status(track: np.ndarray | None) -> set[int]:
    if track is None:
        return set()
    out = set()
    for lap, code in enumerate(track.tolist()):
        if code != GREEN:
            out.add(lap + 1)
            out.add(lap + 2)                             # the lap straight after
    return out


def simulated_passes(result: RaceResult) -> float:
    """On-track passes in one simulated race (module level, so worker processes can use it)."""
    lt = result.laps
    pos = np.where(lt.completed, lt.position, np.nan).astype(float)
    return float(count_swaps(pos, lt.pit_in.astype(bool), _neutral_from_status(result.track_status)))


def observed_passes(view: DataView, event_id: str) -> int:
    """On-track passes in a real race, counted the same way."""
    sid = f"{event_id}:R"
    laps = view.table("laps", session_id=sid)
    neutral = set()
    for kind, lap, length, *_ in neutral_periods(view.table("race_control", session_id=sid)):
        neutral.update(range(lap, lap + length + 1))      # the period and the lap straight after
    laps = laps[laps["lap_number"].notna()]
    drivers = sorted(laps["driver_id"].unique())
    n_laps = int(laps["lap_number"].max())
    pos = np.full((len(drivers), n_laps), np.nan)
    pit = np.zeros((len(drivers), n_laps), dtype=bool)
    row = {d: i for i, d in enumerate(drivers)}
    for r in laps.itertuples(index=False):
        i, j = row[r.driver_id], int(r.lap_number) - 1
        if pd.notna(r.position) and pd.notna(r.lap_time_s):
            pos[i, j] = float(r.position)
        pit[i, j] = bool(r.is_pit_in) if pd.notna(r.is_pit_in) else False
    return count_swaps(pos, pit, neutral)


@dataclass(frozen=True)
class PassFacts:
    event_id: str
    observed: int
    simulated: dict[float, float]            # scale -> mean simulated passes


def fit_scale(facts: list[PassFacts], prior_weight: float) -> tuple[float, float]:
    """(scale, simulated-over-observed ratio at scale 1 over the earlier races). Scale 1 with no history."""
    if not facts:
        return 1.0, float("nan")
    grid = np.exp(np.linspace(np.log(SCALES[0]), np.log(SCALES[-1]), 241))
    logs = np.log(np.array(SCALES))
    loss = prior_weight * np.log(grid) ** 2
    for f in facts:
        sim = np.array([f.simulated[s] for s in SCALES])
        at = np.interp(np.log(grid), logs, np.log(sim + 1.0))
        loss = loss + (at - np.log(f.observed + 1.0)) ** 2
    ratio = float(sum(f.simulated[1.0] for f in facts) / max(1, sum(f.observed for f in facts)))
    return float(grid[int(np.argmin(loss))]), ratio
