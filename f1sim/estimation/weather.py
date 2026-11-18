"""Weather from the notices published before the start (MATHS.md 13; DECISIONS.md D-055; P-007).

The data hold no weather forecast, and the weather observed during race k would leak. What they do hold,
and what P-007 lets a backtest read, are race control's notices before the start (`DataView.pre_start_notices`):
- **"RISK OF RAIN FOR THE F1 RACE IS X%"**, at 16 of the 17 scored 2026 races;
- **"LOW GRIP CONDITIONS"** or **"NORMAL GRIP CONDITIONS"**: the last one before the start says whether the
  race starts on a wet track.

**In-race rain.** The risk is read as the probability R of rain at some point in the race. A per-lap rain
probability p is solved so that the rain chain of `models.race.WeatherConfig` (persistence rho) has
P(at least one rain lap in L laps) = min(0.99, s x R):

    (1 - p) x (1 - p (1 - rho)) ^ (L - 1) = 1 - min(0.99, s R)

The scale s is fitted walk-forward (`fit_rain_scale`). In the earlier races, a race had **tyre-changing rain**
if race control declared Low Grip Conditions after lap 1, or at least three cars went from slicks to
intermediates or wets after lap 3 (`weather_facts`). The model's probability of the same thing, for each
earlier race and a candidate s, is the share of simulated rain paths (the chain alone, from a dry track) in
which wetness reaches the Low Grip threshold from lap 3 on. s is the maximum a posteriori value over a grid,
with a log-normal prior.

In 2026, tyre-changing rain came at 1 of 17 races (Interlagos), while the risks add up to about 3.3.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np

from f1sim.data.asof import DataView
from f1sim.errors import LeakageError

DRY_ROLES = ("HARD", "MEDIUM", "SOFT")
RISK = re.compile(r"RISK OF RAIN .*? IS (\d+(?:\.\d+)?)\s*%", re.IGNORECASE)
MIN_SWITCHERS = 3
SWITCH_AFTER_LAP = 3


@dataclass(frozen=True)
class PreStartWeather:
    rain_risk: float | None          # fraction; None: no notice
    low_grip: bool                   # the last grip notice before the start declared Low Grip Conditions
    notices: int


def prestart_weather(view: DataView, event_id: str) -> PreStartWeather:
    try:
        pre = view.pre_start_notices(event_id)
    except LeakageError:
        return PreStartWeather(None, False, 0)
    pre = pre.sort_values(["time", "sequence"]) if len(pre) else pre
    risk = None
    for m in pre.loc[pre["kind"] == "RAIN_RISK", "message"] if len(pre) else []:
        hit = RISK.search(str(m))
        if hit:
            risk = min(1.0, float(hit.group(1)) / 100.0)
    grip = pre[pre["kind"].isin(["LOW_GRIP_ON", "LOW_GRIP_OFF"])] if len(pre) else pre
    low = bool(len(grip)) and str(grip.iloc[-1]["kind"]) == "LOW_GRIP_ON"
    return PreStartWeather(risk, low, int(len(pre)))


@dataclass(frozen=True)
class WeatherFacts:
    """One earlier race: what was known before it, and whether tyre-changing rain came."""

    event_id: str
    n_laps: int
    rain_risk: float | None
    low_grip_start: bool
    rain_in_race: bool


def weather_facts(view: DataView, event_id: str) -> WeatherFacts:
    sid = f"{event_id}:R"
    pre = prestart_weather(view, event_id)
    res = view.table("results", session_id=sid)
    n = int(res["laps_completed"].max())
    rc = view.table("race_control", session_id=sid)
    lgc = bool(((rc["kind"] == "LOW_GRIP_ON") & (rc["lap_number"] > 1)).any())
    st = view.table("stints", session_id=sid)
    role = st["compound_role"]
    wet = st[role.notna() & ~role.isin(DRY_ROLES) & (st["stint_number"] > 1) & (st["lap_start"] > SWITCH_AFTER_LAP)]
    switchers = int(wet["driver_id"].nunique())
    return WeatherFacts(event_id, n, pre.rain_risk, pre.low_grip, lgc or switchers >= MIN_SWITCHERS)


def lap_rain_prob(risk: float, n_laps: int, persistence: float) -> float:
    """The per-lap p giving P(at least one rain lap in n_laps) = risk under the chain (module docstring)."""
    target = 1.0 - min(0.99, max(0.0, risk))
    if target >= 1.0:
        return 0.0

    def dry_all(p: float) -> float:
        return (1.0 - p) * (1.0 - p * (1.0 - persistence)) ** (n_laps - 1)

    lo, hi = 0.0, 1.0
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        if dry_all(mid) > target:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


@dataclass(frozen=True)
class ChainSettings:
    persistence: float
    wet_rates: tuple[float, ...]
    dry_rate: float
    lgc_wetness: float
    draws: int = 4000
    seed: int = 20261117


def event_probability(risk: float, n_laps: int, cs: ChainSettings, u: np.ndarray, pick: np.ndarray) -> float:
    """P(wetness reaches the Low Grip threshold from lap 3 on), from a dry track, over the simulated paths."""
    p = lap_rain_prob(risk, n_laps, cs.persistence)
    if p <= 0.0:
        return 0.0
    rho = cs.persistence
    draws = u.shape[0]
    rain = np.zeros((draws, n_laps), dtype=bool)
    prev = np.zeros(draws, dtype=bool)
    for l in range(n_laps):
        q = np.full(draws, p) if l == 0 else np.where(prev, p + rho * (1 - p), p * (1 - rho))
        rain[:, l] = u[:, l] < q
        prev = rain[:, l]
    rates = np.asarray(cs.wet_rates)[np.minimum((pick * len(cs.wet_rates)).astype(int), len(cs.wet_rates) - 1)]
    wet = np.zeros(draws)
    hit = np.zeros(draws, dtype=bool)
    for l in range(n_laps):
        if l >= SWITCH_AFTER_LAP - 1:
            hit |= wet >= cs.lgc_wetness
        wet = np.clip(np.where(rain[:, l], wet + rates, wet - cs.dry_rate), 0.0, 1.0)
    return float(hit.mean())


SCALES = np.exp(np.linspace(np.log(0.05), np.log(3.0), 121))


def fit_rain_scale(facts: list[WeatherFacts], cs: ChainSettings, prior_log_sd: float) -> tuple[float, int, int, float]:
    """(s, races with a rain risk used, races with tyre-changing rain among them, sum of their risks)."""
    used = [f for f in facts if f.rain_risk is not None]
    if not used:
        return 1.0, 0, 0, 0.0
    max_laps = max(f.n_laps for f in used)
    rng = np.random.default_rng(cs.seed)
    u, pick = rng.random((cs.draws, max_laps)), rng.random(cs.draws)
    logpost = []
    for s in SCALES:
        ll = 0.0
        for f in used:
            q = min(1 - 1e-4, max(1e-4, event_probability(f.rain_risk * s, f.n_laps, cs, u[:, :f.n_laps], pick)))
            ll += np.log(q) if f.rain_in_race else np.log(1 - q)
        logpost.append(ll - 0.5 * (np.log(s) / prior_log_sd) ** 2)
    s = float(SCALES[int(np.argmax(logpost))])
    return s, len(used), sum(f.rain_in_race for f in used), float(sum(f.rain_risk for f in used))


class WeatherFactsCache:
    def __init__(self) -> None:
        self._facts: dict[str, WeatherFacts] = {}

    def get(self, view: DataView, event_id: str) -> WeatherFacts:
        if event_id not in self._facts:
            self._facts[event_id] = weather_facts(view, event_id)
        return self._facts[event_id]
