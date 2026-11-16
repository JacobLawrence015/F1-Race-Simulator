"""Incident and neutralisation estimates for model v2 (MATHS.md 11 and 12; DECISIONS.md D-050, D-051).

**Facts per earlier race,** read through the race-start view of the race being predicted:
- retirements by team, with their laps and the team's car-laps;
- lap-1 retirements, non-starts and starts;
- Safety Car, VSC and red-flag periods, with laps and durations;
- the lap-time ratios under a Safety Car and a VSC, against the race's representative laps.

**Estimates for race k,** walk-forward:
- **Retirement hazard per lap after lap 1, by team.** The team's retirements over its car-laps, shrunk
  toward the field rate with `team_hazard_weight_laps` car-laps of weight. The field rate is itself shrunk toward
  a weak prior. The uncertainty is the gamma posterior's sd, drawn per simulation and clipped at 0.
- **Lap-1 hazard and non-start probability,** field-wide, with beta priors.
- **Neutralisations.** A period within one lap of a retirement counts as triggered by it. P(kind |
  retirement) is matched periods over retirements, with a beta prior. The rest are independent periods
  per race, with a gamma prior.
- **Circuit factor** (2023-2025 history, D-051). For each kind, (events at the circuit + kappa x global
  history rate) / ((past races + kappa) x global history rate): relative risk, shrunk toward 1. It scales
  both the trigger probabilities and the independent rates. Circuits with no history (Madrid, Sepang)
  get 1.
- **Durations** from the earlier races' periods, or assumed defaults before there are three.
- **Lap-time ratios** from the earlier races, with a weak prior.

Priors and assumed values are in `config/model_v2.yaml`. They were set after the Stage 5 exploration
printed 2026 totals (LOG.md, session 4); they carry little weight for that reason.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from f1sim.data.asof import DataView
from f1sim.errors import LeakageError, MissingDataError

if TYPE_CHECKING:
    from f1sim.estimation.v2 import V2Config

KINDS = ("SC", "VSC", "RED")

@dataclass
class IncidentFacts:
    event_id: str
    n_laps: int
    starts: int
    dns: int
    lap1_retirements: int
    retirements_by_team: dict[str, int]       # after lap 1; lap-1 retirements are in `lap1_retirements`
    car_laps_by_team: dict[str, int]
    periods: list[tuple[str, int, int]]        # (kind, deployment lap, laps)
    matched: dict[str, int]                    # periods within one lap of a retirement
    ratios: dict[str, list[float]] = field(default_factory=dict)

    @property
    def retirements(self) -> int:
        return sum(self.retirements_by_team.values()) + self.lap1_retirements


_DEPLOY = {"SC": "SC_DEPLOYED", "VSC": "VSC_DEPLOYED", "RED": "RED_FLAG"}
_END = {"SC": "SC_IN", "VSC": "VSC_ENDING"}
_STARTS = set(_DEPLOY.values())


def neutral_periods(rc: pd.DataFrame) -> list[tuple[str, int, int, pd.Timestamp, pd.Timestamp | None, bool]]:
    """(kind, deployment lap, laps, start time, end time, ended by a red flag) from race-control messages.

    A Safety Car or VSC ends at its own end message ("SAFETY CAR IN THIS LAP", "VSC ENDING"), and its last
    lap is the end message's lap. It ends earlier at the next deployment of any kind, a red flag included
    (its laps are then the laps before that one's lap, at least 1). A red flag counts one lap.
    """
    rc = rc[rc["lap_number"].notna()].sort_values(["time", "sequence"])
    out = []
    rows = list(rc.itertuples(index=False))
    for i, r in enumerate(rows):
        kind = next((k for k, v in _DEPLOY.items() if v == r.kind), None)
        if kind is None:
            continue
        lap = int(r.lap_number)
        if kind == "RED":
            out.append((kind, lap, 1, r.time, None, False))
            continue
        length, end_t, by_red = 1, None, False
        for later in rows[i + 1:]:
            if later.kind == _END[kind]:
                length, end_t = max(1, int(later.lap_number) - lap + 1), later.time
                break
            if later.kind in _STARTS:
                by_red = later.kind == "RED_FLAG"
                length, end_t = max(1, int(later.lap_number) - lap), later.time   # the next one takes over
                break
        out.append((kind, lap, length, r.time, end_t, by_red))
    return out


def incident_facts(view: DataView, event_id: str) -> IncidentFacts:
    """One earlier race's facts (module docstring).

    Lap-time ratios: under a VSC, the clean laps that start after its deployment message and end before
    its ending message. A Safety Car's "in this lap" message comes at the start of its last lap, which is
    also slow, so for a Safety Car the window is the whole laps after the deployment lap up to its last
    lap, by lap number. Each window's median clean lap is divided by the race's median clean lap.
    """
    sid = f"{event_id}:R"
    res = view.table("results", session_id=sid)
    if not len(res):
        raise MissingDataError(f"{event_id}: no race result")
    rc = view.table("race_control", session_id=sid)
    started = res[res["finish_status"] != "DNS"]
    ret = started[started["finish_status"] == "RETIRED"]
    ret_laps = (ret["laps_completed"].astype(int) + 1).tolist()
    found = neutral_periods(rc)
    matched = {k: 0 for k in KINDS}
    for kind, lap, *_ in found:
        if any(abs(lap - rl) <= 1 for rl in ret_laps):
            matched[kind] += 1
    ratios: dict[str, list[float]] = {"SC": [], "VSC": []}
    try:
        laps = view.table("laps", session_id=sid)
    except LeakageError:
        laps = pd.DataFrame()
    if len(laps):
        clean = laps[laps["lap_time_s"].notna() & laps["lap_start"].notna()
                     & ~laps["is_pit_in"].fillna(False).astype(bool) & ~laps["is_pit_out"].fillna(False).astype(bool)]
        green = float(clean["lap_time_s"].astype(float).median())
        end_t = clean["lap_start"] + pd.to_timedelta(clean["lap_time_s"].astype(float), unit="s")
        for kind, lap, length, t0, t1, by_red in found:
            if kind == "VSC" and t1 is not None and not by_red:
                inside = clean[(clean["lap_start"] >= t0) & (end_t <= t1)]
            elif kind == "SC":
                inside = clean[clean["lap_number"].between(lap + 1, lap + length - 1)]
            else:
                continue
            if len(inside):
                ratios[kind].append(float(inside["lap_time_s"].astype(float).median()) / green)
    return IncidentFacts(
        event_id=event_id, n_laps=int(res["laps_completed"].max()), starts=int(len(started)),
        dns=int((res["finish_status"] == "DNS").sum()), lap1_retirements=sum(1 for x in ret_laps if x == 1),
        retirements_by_team=ret[ret["laps_completed"] > 0].groupby("team_id").size().astype(int).to_dict(),
        car_laps_by_team=started.groupby("team_id")["laps_completed"].sum().astype(int).to_dict(),
        periods=[(k, lap, length) for k, lap, length, *_ in found], matched=matched, ratios=ratios,
    )


@lru_cache(maxsize=4)
def _history(raw_root: str) -> pd.DataFrame:
    from f1sim.data.history import neutralisation_history

    try:
        return neutralisation_history(Path(raw_root))
    except MissingDataError:
        return pd.DataFrame(columns=["circuit_key", "sc", "vsc", "red"])


def circuit_factors(view: DataView, event_id: str, kappa: float = 3.0) -> tuple[dict[str, float], int]:
    """Relative neutralisation risk of the event's circuit from the 2023-2025 history, and its past races."""
    from f1sim.data.history import circuit_key_of

    ev = view.table("events", event_id=event_id).iloc[0]
    hist = _history(str(view.raw_root))
    if not len(hist) or pd.isna(ev["openf1_meeting_key"]):
        return {"SC": 1.0, "VSC": 1.0, "RED": 1.0}, 0
    try:
        key = circuit_key_of(view.raw_root, int(ev["season"]), int(ev["openf1_meeting_key"]))
    except MissingDataError:
        key = None
    past = hist[hist["circuit_key"] == key] if key is not None else hist.iloc[0:0]
    out = {}
    for kind, col in (("SC", "sc"), ("VSC", "vsc"), ("RED", "red")):
        g = float(hist[col].mean())
        out[kind] = 1.0 if g <= 0 else (float(past[col].sum()) + kappa * g) / ((len(past) + kappa) * g)
    return out, int(len(past))


@dataclass(frozen=True)
class IncidentEstimate:
    hazard_by_team: dict[str, tuple[float, float]]    # team -> (per-lap hazard, sd)
    field_hazard: float
    lap1_hazard: float
    dns_prob: float
    p_given_retirement: dict[str, float]
    independent_rate: dict[str, float]
    sc_laps: tuple[int, ...]
    vsc_laps: tuple[int, ...]
    ratios: dict[str, float]
    circuit_factor: dict[str, float]
    circuit_races: int
    races: int


def estimate(history: list[IncidentFacts], teams: list[str], cfg: "V2Config",
             factors: dict[str, float] | None = None, circuit_races: int = 0, *,
             team_hazards: bool = True, neutralisations: bool = True) -> IncidentEstimate:
    """Walk-forward incident estimates for one race from the earlier races' facts (module docstring).

    `team_hazards=False` gives every team the field hazard; `neutralisations=False` sets every Safety Car,
    VSC and red-flag probability and rate to 0 (the declared variants v2c and v2b, D-050).
    """
    factors = dict(factors or {k: 1.0 for k in KINDS})
    later = sum(sum(h.retirements_by_team.values()) for h in history)
    car_laps = sum(sum(h.car_laps_by_team.values()) for h in history)
    p0, w0 = cfg.p("field_hazard_per_lap")
    field_h = (later + p0 * w0) / (car_laps + w0)
    w_team = cfg.a("team_hazard_weight_laps")
    hazard = {}
    for t in teams:
        r = sum(h.retirements_by_team.get(t, 0) for h in history) if team_hazards else 0
        n = sum(h.car_laps_by_team.get(t, 0) for h in history) if team_hazards else 0
        a, b = r + w_team * field_h, n + w_team            # gamma posterior: shape a, rate b
        hazard[t] = (a / b, float(np.sqrt(a)) / b)
    starts = sum(h.starts for h in history)
    lp, lw = cfg.p("lap1_hazard")
    lap1 = (sum(h.lap1_retirements for h in history) + lp * lw) / (starts + lw)
    dp, dw = cfg.p("dns_prob")
    dns_n = sum(h.dns for h in history)
    dns = (dns_n + dp * dw) / (starts + dns_n + dw)
    rets = sum(h.retirements for h in history)
    p_given, indep = {}, {}
    for kind in KINDS:
        m = sum(h.matched[kind] for h in history)
        total = sum(1 for h in history for p in h.periods if p[0] == kind)
        pp, pw = cfg.p(f"p_{kind.lower()}_given_retirement")
        ip, iw = cfg.p(f"rate_{kind.lower()}_per_race")
        p_given[kind] = min(1.0, (m + pp * pw) / (rets + pw) * factors[kind]) if neutralisations else 0.0
        indep[kind] = (max(0, total - m) + ip * iw) / (len(history) + iw) * factors[kind] if neutralisations else 0.0
    s = sum(p_given.values())
    if s > 1.0:
        p_given = {k: v / s for k, v in p_given.items()}
    need = int(cfg.a("min_periods_for_durations"))
    laps = {}
    for kind in ("SC", "VSC"):
        seen = tuple(sorted(p[2] for h in history for p in h.periods if p[0] == kind))
        laps[kind] = seen if len(seen) >= need else tuple(cfg.default_durations[kind])
    ratios = {}
    for kind in ("SC", "VSC"):
        vals = [x for h in history for x in h.ratios.get(kind, [])]
        rp, rw = cfg.p(f"{kind.lower()}_ratio")
        ratios[kind] = (sum(vals) + rp * rw) / (len(vals) + rw)
    return IncidentEstimate(hazard, field_h, lap1, dns, p_given, indep, laps["SC"], laps["VSC"], ratios,
                            factors, circuit_races, len(history))
