"""What one completed race taught, read through a DataView (D-044). Used as history by model v1.

For an earlier race j, `race_facts` reads its qualifying, its race laps (filtered to representative laps),
its compound nominations and its race-session entries, and fits `racepace.fit_race`. All of it was
published after race j and before any later race's start, so it is identical in every later view. A
backtest computes it through the view of the first race that needs it (`FactsCache`).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

import numpy as np

from f1sim.data.asof import DataView
from f1sim.errors import MissingDataError
from f1sim.estimation.laps import LapFilterSettings, RepresentativeLaps, representative_laps
from f1sim.estimation.prerace import best_qualifying
from f1sim.estimation.racepace import RaceFit, fit_race


@dataclass
class RaceFacts:
    event_id: str
    round: int
    race_start: datetime
    driver_team: dict[str, str]
    quali_best: dict[str, float]              # NaN for no time
    nominations: dict[str, str]               # role -> C-number
    rep: RepresentativeLaps
    fits: dict[str, RaceFit] = field(default_factory=dict)   # form -> fit
    cv: dict[str, tuple[float, float]] = field(default_factory=dict)

    @property
    def quali_median(self) -> float:
        v = np.array([t for t in self.quali_best.values() if np.isfinite(t)])
        return float(np.median(v)) if v.size else float("nan")

    @property
    def pole(self) -> float:
        v = np.array([t for t in self.quali_best.values() if np.isfinite(t)])
        return float(v.min()) if v.size else float("nan")

    def fit(self, form: str) -> RaceFit:
        if form not in self.fits:
            self.fits[form] = fit_race(f"{self.event_id}:R", self.rep.laps, self.driver_team, form=form)
        return self.fits[form]

    def quali_fractions(self) -> tuple[dict[str, float], dict[str, float]]:
        """(team, driver) qualifying gaps to the field median, as fractions of the median best lap."""
        return quali_fractions(self.quali_best, self.driver_team)


QUALI_VALID_FACTOR = 1.07   # a "best" lap slower than 107% of the median is not a representative lap (D-044)


def valid_quali(best: dict[str, float]) -> dict[str, float]:
    """Best laps that count: finite and within 107% of the median of the finite ones."""
    times = {d: t for d, t in best.items() if np.isfinite(t)}
    if not times:
        return {}
    med = float(np.median(list(times.values())))
    return {d: t for d, t in times.items() if t <= QUALI_VALID_FACTOR * med}


def quali_fractions(best: dict[str, float], driver_team: dict[str, str]) -> tuple[dict[str, float], dict[str, float]]:
    times = {d: t for d, t in valid_quali(best).items() if d in driver_team}
    if not times:
        return {}, {}
    med = float(np.median(list(times.values())))
    drv = {d: (t - med) / med for d, t in times.items()}
    team: dict[str, list[float]] = {}
    for d, f in drv.items():
        team.setdefault(driver_team[d], []).append(f)
    return {t: float(np.mean(v)) for t, v in team.items()}, drv


def race_facts(view: DataView, event_id: str, *, settings: LapFilterSettings = LapFilterSettings(),
               cross_validate: bool = True) -> RaceFacts:
    ev = view.table("events", event_id=event_id)
    if not len(ev):
        raise MissingDataError(f"unknown event {event_id}")
    sid = f"{event_id}:R"
    entries = view.table("entries", session_id=sid)
    driver_team = dict(zip(entries["driver_id"], entries["team_id"]))
    rep = representative_laps(sid, view.table("laps", session_id=sid), view.table("stints", session_id=sid),
                              view.table("race_control", session_id=sid), race=True, settings=settings)
    q = view.table("qualifying", session_id=f"{event_id}:Q")
    nom = view.table("compound_nominations", event_id=event_id)
    noms = {} if not len(nom) else {r: str(nom.iloc[0][r.lower()]) for r in ("HARD", "MEDIUM", "SOFT")}
    facts = RaceFacts(event_id, int(ev.iloc[0]["round"]), ev.iloc[0]["race_start"].to_pydatetime(), driver_team,
                      best_qualifying(q), noms, rep)
    try:
        base = fit_race(sid, rep.laps, driver_team, form="linear", cross_validate=cross_validate)
    except MissingDataError:
        return facts                      # too few representative laps (a wet race, say): no fit
    facts.fits["linear"] = base
    facts.cv = dict(base.cv)
    return facts


class FactsCache:
    """Race facts computed once per backtest, through the view of the first race that needs them."""

    def __init__(self, settings: LapFilterSettings = LapFilterSettings()) -> None:
        self.settings = settings
        self._facts: dict[str, RaceFacts] = {}

    def get(self, view: DataView, event_id: str) -> RaceFacts:
        if event_id not in self._facts:
            self._facts[event_id] = race_facts(view, event_id, settings=self.settings)
        return self._facts[event_id]

    def __contains__(self, event_id: str) -> bool:
        return event_id in self._facts

    def put(self, event_id: str, facts: RaceFacts) -> None:
        self._facts[event_id] = facts


def usable(facts: list[RaceFacts]) -> list[RaceFacts]:
    return [f for f in facts if "linear" in f.fits]
