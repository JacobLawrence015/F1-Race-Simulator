"""Pit-stop estimates for model v3 (MATHS.md 9; DECISIONS.md D-052).

**Facts per earlier 2026 race,** read through race k's own view. Only green-flag stops after lap 3 count;
earlier stops are mostly repairs after lap-1 damage, which the engine does not model:
- each stop's team and stationary time;
- its lane time;
- its lap-based lane loss: in-lap + out-lap - 2 x the median of the driver's clean green laps within
  five laps, minus the stationary time.

**Stationary times.** `stationary_cut_s` (assumed) separates the main body from delays.
- **Body:** each team's median, as a log-mean shrunk toward the field's with `team_weight_stops`, and one
  pooled log sd with a weak prior.
- **Delay:** its probability has a beta prior. Its size is drawn from the earlier races' excesses over
  the team median, or from assumed defaults until there are enough.

**Lane loss per circuit.** The circuit's median 2023-2025 lane time (D-051) minus a bypass offset b.
- b is the median over earlier 2026 races of (lane time - lap-based lane loss), with a weak prior.
- A circuit with no history (Madrid, Sepang) uses the earlier races' median lap-based lane loss.
- Before any 2026 race, it uses the assumed v1 value.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from f1sim.data.asof import DataView
from f1sim.errors import MissingDataError
from f1sim.estimation.incidents import neutral_periods

MIN_LAP = 4
MAX_LANE_S = 60.0          # longer "stops" are red-flag suspensions, not stops


@dataclass
class StopFacts:
    event_id: str
    stops: pd.DataFrame      # team_id, stationary_s, lane_s, lane_loss_s (lap-based; NaN where not measurable)


def stop_facts(view: DataView, event_id: str) -> StopFacts:
    sid = f"{event_id}:R"
    pits = view.table("pit_stops", session_id=sid)
    laps = view.table("laps", session_id=sid)
    neutral = set()
    for kind, lap, length, *_ in neutral_periods(view.table("race_control", session_id=sid)):
        neutral.update(range(lap, lap + length + 1))
    entries = view.table("entries", session_id=sid)[["driver_id", "team_id"]]
    pits = pits.merge(entries, on="driver_id", how="left")
    lap_t = laps.set_index(["driver_id", "lap_number"])["lap_time_s"].astype(float)
    pit_flag = laps["is_pit_in"].fillna(False).astype(bool) | laps["is_pit_out"].fillna(False).astype(bool)
    clean = laps[laps["lap_time_s"].notna() & ~pit_flag & ~laps["lap_number"].isin(neutral) & (laps["lap_number"] > 1)]
    rows = []
    for s in pits.itertuples(index=False):
        lap = int(s.lap_number)
        if lap < MIN_LAP or lap in neutral or lap + 1 in neutral:
            continue
        stat = float(s.stationary_time_s) if pd.notna(s.stationary_time_s) else np.nan
        lane = float(s.lane_time_s) if pd.notna(s.lane_time_s) and float(s.lane_time_s) < MAX_LANE_S else np.nan
        loss = np.nan
        tin, tout = lap_t.get((s.driver_id, lap), np.nan), lap_t.get((s.driver_id, lap + 1), np.nan)
        near = clean[(clean["driver_id"] == s.driver_id) & clean["lap_number"].between(lap - 5, lap + 6)]["lap_time_s"]
        if np.isfinite(tin) and np.isfinite(tout) and np.isfinite(stat) and len(near) >= 4:
            loss = tin + tout - 2 * float(near.astype(float).median()) - stat
        rows.append({"team_id": s.team_id, "stationary_s": stat, "lane_s": lane, "lane_loss_s": loss})
    return StopFacts(event_id, pd.DataFrame(rows, columns=["team_id", "stationary_s", "lane_s", "lane_loss_s"]))


@lru_cache(maxsize=4)
def _lane_history(raw_root: str) -> pd.DataFrame:
    """circuit_key, lane_s for every 2023-2025 Grand Prix stop in the frozen history."""
    from f1sim.data.history import SEASONS, _latest_calendar, grand_prix_races
    from f1sim.data.raw_cache import RawCache
    from f1sim.data.sources import openf1

    cache = RawCache(Path(raw_root))
    rows = []
    for season in SEASONS:
        try:
            meetings, sessions = _latest_calendar(cache, season)
        except MissingDataError:
            continue
        for m, s in grand_prix_races(meetings, sessions):
            url = f"{openf1.BASE}/pit?session_key={s['session_key']}"
            if not cache.has(openf1.SOURCE, url):
                continue
            body, entry = cache.read(openf1.SOURCE, url)
            for r in json.loads(body.decode("utf-8")) if entry.http_status == 200 else []:
                if r.get("pit_duration") is not None and float(r["pit_duration"]) < MAX_LANE_S:
                    rows.append({"circuit_key": m.get("circuit_key"), "lane_s": float(r["pit_duration"])})
    return pd.DataFrame(rows, columns=["circuit_key", "lane_s"])


def circuit_lane_time(view: DataView, event_id: str) -> tuple[float | None, int]:
    """Median 2023-2025 lane time at the event's circuit, and the number of stops behind it."""
    from f1sim.data.history import circuit_key_of

    ev = view.table("events", event_id=event_id).iloc[0]
    if pd.isna(ev["openf1_meeting_key"]):
        return None, 0
    hist = _lane_history(str(view.raw_root))
    try:
        key = circuit_key_of(view.raw_root, int(ev["season"]), int(ev["openf1_meeting_key"]))
    except MissingDataError:
        return None, 0
    lanes = hist.loc[hist["circuit_key"] == key, "lane_s"]
    return (float(lanes.median()), int(len(lanes))) if len(lanes) else (None, 0)


@dataclass(frozen=True)
class PitEstimate:
    stationary_by_team: dict[str, tuple[float, int]]    # team -> (median s, stops)
    log_sd: float
    delay_prob: float
    delays_s: tuple[float, ...]
    lane_loss_s: float
    lane_how: str
    stops: int


def estimate_pits(history: list[StopFacts], teams: list[str], cfg, lane_time: float | None, lane_stops: int,
                  fallback_lane_loss: float) -> PitEstimate:
    """`cfg` is the model v3 config (`estimation.v3.V3Config`)."""
    frames = [h.stops for h in history if len(h.stops)]
    stops = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=["team_id", "stationary_s", "lane_s", "lane_loss_s"])
    stat = stops[stops["stationary_s"].notna() & (stops["stationary_s"] > 0)]
    cut = cfg.a("stationary_cut_s")
    body = stat[stat["stationary_s"] <= cut]
    m0, w0 = cfg.p("stationary_median_s")
    field_log = (float(np.log(body["stationary_s"]).sum()) + w0 * np.log(m0)) / (len(body) + w0)
    w_team = cfg.a("team_weight_stops")
    by_team = {}
    for t in teams:
        own = body.loc[body["team_id"] == t, "stationary_s"]
        by_team[t] = (float(np.exp((float(np.log(own).sum()) + w_team * field_log) / (len(own) + w_team))), int(len(own)))
    s0, sw = cfg.p("stationary_log_sd")
    if len(body) > len(by_team):
        resid = np.log(body["stationary_s"]) - np.log(body["team_id"].map(lambda t: by_team.get(t, (np.exp(field_log),))[0]))
        ss = float((resid ** 2).sum())
        log_sd = float(np.sqrt((ss + sw * s0 ** 2) / (len(body) + sw)))
    else:
        log_sd = s0
    q0, qw = cfg.p("delay_prob")
    tail = stat[stat["stationary_s"] > cut]
    delay_prob = (len(tail) + q0 * qw) / (len(stat) + qw)
    excess = tuple(sorted(round(float(r.stationary_s - by_team.get(r.team_id, (np.exp(field_log),))[0]), 2)
                          for r in tail.itertuples()))
    delays = excess if len(excess) >= int(cfg.a("min_delays")) else tuple(cfg.default_delays)
    # lane loss
    per_race = []
    for h in history:
        d = h.stops[h.stops["lane_s"].notna() & h.stops["lane_loss_s"].notna()]
        if len(d) >= 3:
            per_race.append((float((d["lane_s"] - d["lane_loss_s"]).median()), float(d["lane_loss_s"].median())))
    b0, bw = cfg.p("bypass_offset_s")
    if per_race:
        offsets = sorted(x for x, _ in per_race)
        offset = (float(np.median(offsets)) * len(offsets) + b0 * bw) / (len(offsets) + bw)
        losses = float(np.median([y for _, y in per_race]))
    else:
        offset, losses = b0, fallback_lane_loss
    if lane_time is not None:
        lane_loss = lane_time - offset
        how = f"2023-2025 lane time {lane_time:.2f} s ({lane_stops} stops) minus offset {offset:.2f} s ({len(per_race)} races)"
    elif per_race:
        lane_loss = losses
        how = f"no circuit history: median lap-based lane loss over {len(per_race)} earlier races"
    else:
        lane_loss = fallback_lane_loss
        how = "no circuit history and no earlier race: assumed"
    return PitEstimate(by_team, log_sd, float(delay_prob), delays, float(max(0.0, lane_loss)), how, int(len(stat)))
