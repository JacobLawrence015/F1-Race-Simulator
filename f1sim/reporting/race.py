"""One simulated race in detail: `f1sim inspect` (brief 14; DECISIONS.md D-058).

The race is run again from its manifest, checked against the stored result hash, and tabulated exactly as an
experiment is. An experiment made by an older engine cannot be run again; its stored tables are shown instead,
and those hold the time split only for the primary team's cars.

**Where the time went.** The engine records every lap as a sum of causes. Over the laps two cars both
completed, the gap between them is therefore exactly the difference in their starting slots plus the
difference in each cause, and the table shows those parts, by stint. It is a sum, not a model: a cause can
only be read as "worth" its seconds as the race was run. Car and driver pace are one row, because two drivers
share a car and the data do not separate them (MATHS.md 1.2). Under a Safety Car every car laps at the queue's pace,
so what a car loses in one row can come back in the neutralisation row.

**By track segment.** The engine runs whole laps, and its sector times are a fixed split of each lap. Which
segments a car gains and loses on is measured from telemetry instead (`f1sim segments explain`).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

import pandas as pd

from f1sim.errors import ConfigError, IntegrityError
from f1sim.experiments import storage
from f1sim.experiments.records import result_to_columns
from f1sim.models.race import RaceResult
from f1sim.reporting.header import lap_clock, race_clock, table

TABLES = ("classification", "laps", "pit_stops", "events", "attribution")
CAUSES = {                                 # cause -> (label, the engine's components); together they cover every one but the reference
    "start": ("starting slot", ()),
    "pace": ("car and driver pace", ("car", "driver")),      # shown as one: two drivers share a car, so the split is not measured
    "compound": ("tyre compound", ("tyre_compound",)),
    "wear": ("tyre wear", ("tyre_degradation",)),
    "fuel": ("fuel load", ("fuel",)),
    "energy": ("energy modes", ("energy",)),
    "noise": ("lap-to-lap variation", ("noise",)),
    "traffic": ("traffic", ("traffic",)),
    "neutral": ("Safety Car, VSC and red flag", ("neutralisation",)),
    "lane": ("pit lane", ("pit_lane",)),
    "stationary": ("stationary in the pits", ("pit_stationary",)),
}
_TITLES = {
    "SC_START": "Safety Car out", "SC_END": "Safety Car in", "VSC_START": "Virtual Safety Car", "VSC_END": "VSC ends",
    "RED_FLAG": "Red flag", "RETIREMENT": "retires", "DNS": "did not start", "RAIN_START": "Rain starts", "RAIN_END": "Rain stops",
    "LOW_GRIP_ON": "Low Grip Conditions", "LOW_GRIP_OFF": "Low Grip Conditions end", "TYRE_RULE_BREACH": "breaks the tyre rule",
    "FINISH": "takes the chequered flag",
}


class Stint(NamedTuple):
    number: int
    compound: str
    first: int                           # laps, 1-based and inclusive
    last: int
    start_age: int


@dataclass(frozen=True)
class RaceView:
    sim: int
    n_laps: int
    entries: pd.DataFrame                # car_index, car_id, team_id, driver_id, driver_code, grid_position
    frames: dict[str, pd.DataFrame]      # one race's rows of TABLES
    origin: str                          # how the race was obtained, for the report

    def code(self, car: int) -> str:
        return str(self.entries.loc[self.entries["car_index"] == car, "driver_code"].iloc[0])

    def car_of(self, name: str) -> int:
        """A car index from a driver code, driver id or car id."""
        e = self.entries
        hit = e[(e["car_id"] == name) | (e["driver_id"] == name.lower()) | (e["driver_code"] == name.upper())]
        if len(hit) != 1:
            raise ConfigError(f"{name!r} is not a driver in this race ({', '.join(e['driver_code'])})")
        return int(hit["car_index"].iloc[0])

    def rows(self, name: str, car: int) -> pd.DataFrame:
        f = self.frames[name]
        return f[(f["car_index"] == car).fillna(False)]

    def stints(self, car: int) -> list[Stint]:
        """Runs of laps on one set of tyres, from the lap table. The stored `stints` table ends a stint only at a
        pit stop, so it misses a change under a red flag."""
        out: list[Stint] = []
        for r in self.rows("laps", car).sort_values("lap").itertuples(index=False):
            lap, age = int(r.lap), int(r.tyre_age_laps)
            if out and out[-1].compound == r.compound and age == out[-1].start_age + lap - out[-1].first:
                out[-1] = out[-1]._replace(last=lap)
            else:
                out.append(Stint(len(out) + 1, str(r.compound), lap, lap, age))
        return out


def frames_of(result: RaceResult) -> dict[str, pd.DataFrame]:
    """The tables an experiment would store for this race, with the time split of every car."""
    cols = result_to_columns(result, tuple(range(len(result.car_ids))))
    return {name: storage.columns_to_frame(name, cols[name]) for name in TABLES}


def entries_frame(template) -> pd.DataFrame:
    return pd.DataFrame({"car_index": range(len(template.entries)), "car_id": [e.car_id for e in template.entries],
                         "team_id": [e.team_id for e in template.entries], "driver_id": [e.driver_id for e in template.entries],
                         "driver_code": [e.driver_code for e in template.entries],
                         "grid_position": [template.grid.index(e.car_id) + 1 for e in template.entries]})


def from_experiment(folder: Path, sim: int) -> RaceView:
    """Race `sim` of a stored experiment, run again when this engine made it, else from its tables."""
    from f1sim.experiments.experiment import MODEL_VERSION, reproduce_race
    from f1sim.models.race import result_hash

    m = storage.read_manifest(folder)
    if not 0 <= sim < m["n_simulations"]:
        raise ConfigError(f"simulation index must be 0..{m['n_simulations'] - 1}")
    entries, n_laps = storage.read_table(folder, "entries"), storage.read_inputs(folder)["template"]["n_laps"]
    if m["model_version"] == MODEL_VERSION:
        result = reproduce_race(folder, sim)
        stored = storage.read_table(folder, "simulations", sim=sim)["result_hash"].iloc[0]
        if result_hash(result) != stored:
            raise IntegrityError("the race run again differs from the stored one")
        return RaceView(sim, n_laps, entries, frames_of(result), "run again from the manifest; it matches the stored result hash")
    if "laps" not in m["tables"]:
        raise ConfigError(f"the experiment has no lap tables, and its engine ({m['model_version']}) is not this one ({MODEL_VERSION})")
    return RaceView(sim, n_laps, entries, {t: storage.read_table(folder, t, sim=sim) for t in TABLES},
                    f"read from the stored tables: engine {m['model_version']} made it, and this code has {MODEL_VERSION}")


def pick(classification: pd.DataFrame, entries: pd.DataFrame, cars: list[int], which: str) -> int:
    """The primary team's best, median or worst race: by its points, then its positions, then the index."""
    if which not in ("best", "median", "worst"):
        raise ConfigError(f"pick must be best, median or worst, not {which!r}")
    c = classification[classification["car_index"].isin(cars)]
    pos = c["position"].astype("Float64").fillna(len(entries) + 1).astype(float)
    t = c.assign(place=pos).groupby("sim").agg(points=("points", "sum"), place=("place", "sum")).reset_index()
    order = t.sort_values(["points", "place", "sim"], ascending=[False, True, True])["sim"].tolist()
    return int(order[{"best": 0, "median": (len(order) - 1) // 2, "worst": -1}[which]])


# --- where the time went ---------------------------------------------------------------------------------

@dataclass(frozen=True)
class TimeSplit:
    car: int
    against: int
    laps: int                            # laps both completed
    gap_s: float                         # car minus the other after those laps; positive: behind
    own: dict[str, float]                # cause -> the car's own seconds
    other: dict[str, float]
    by_stint: tuple[tuple[int, int, dict[str, float]], ...]   # (first lap, last lap, cause -> difference)

    def difference(self, cause: str) -> float:
        return self.own[cause] - self.other[cause]


def causes_of(attribution: pd.DataFrame) -> pd.DataFrame:
    """The attribution table's components summed into CAUSES (but the starting slot), row by row. A component the
    table lacks is left out of its cause; a cause with none of its components is 0."""
    return pd.DataFrame({c: attribution[[p for p in parts if p in attribution]].astype("Float64").sum(axis=1).astype(float)
                         for c, (_, parts) in CAUSES.items() if parts}, index=attribution.index)


def time_split(view: RaceView, car: int, against: int) -> TimeSplit | None:
    """None when either car's causes are not stored, or they share no lap."""
    a, b = (view.rows("attribution", c).set_index("lap").sort_index() for c in (car, against))
    la, lb = (view.rows("laps", c).set_index("lap").sort_index() for c in (car, against))
    n = min(len(a), len(b))
    if n == 0:
        return None
    slot = [float(x["cumulative_time_s"].iloc[0] - x["lap_time_s"].iloc[0]) for x in (la, lb)]
    a, b = (causes_of(x.loc[1:n]) for x in (a, b))                # an older engine lacks some components: they were 0
    own, other = {"start": slot[0], **a.sum().to_dict()}, {"start": slot[1], **b.sum().to_dict()}
    gap = float(la.loc[n, "cumulative_time_s"] - lb.loc[n, "cumulative_time_s"])
    split = sum(own.values()) - sum(other.values())               # the reference lap is the same for both, so it cancels
    if abs(split - gap) > 1e-6:
        raise IntegrityError(f"the causes add up to {split:.6f} s, not the gap of {gap:.6f} s")
    d = a - b
    stints = [(s.first, min(s.last, n)) for s in view.stints(car) if s.first <= n]
    return TimeSplit(car, against, n, gap, own, other, tuple((x, y, d.loc[x:y].sum().to_dict()) for x, y in stints))


# --- the report ------------------------------------------------------------------------------------------

def gap_text(r, winner_time: float, winner_laps: int) -> str:
    if r.finish_status in ("RETIRED", "DNS"):
        return r.finish_status.lower() if r.finish_status == "RETIRED" else "did not start"
    if r.laps_completed < winner_laps:
        k = winner_laps - r.laps_completed
        return f"+{k} lap{'s' if k > 1 else ''}"
    return race_clock(r.total_time_s) if r.total_time_s == winner_time else f"+{r.total_time_s - winner_time:.3f} s"


def _tyres(view: RaceView, car: int) -> str:
    return " ".join(f"{s.compound[0]}{s.last - s.first + 1}" for s in view.stints(car)) or "–"


def finishing_order(view: RaceView) -> pd.DataFrame:
    """The classification in finishing order, the unclassified last by distance."""
    c = view.frames["classification"].merge(view.entries, on="car_index")
    c["place"] = c["position"].astype("Float64").astype(float)
    return c.sort_values(["place", "laps_completed", "car_index"], ascending=[True, False, True], na_position="last")


def _result(view: RaceView) -> list[str]:
    order = finishing_order(view)
    top = order.iloc[0]
    fastest = view.frames["laps"].groupby("car_index")["lap_time_s"].min()
    stops = view.frames["pit_stops"].groupby("car_index").size()
    rows = []
    for r in order.itertuples(index=False):
        rows.append([str(r.position) if pd.notna(r.position) else "–", r.driver_code, r.team_id, r.grid_position, r.laps_completed,
                     gap_text(r, top.total_time_s, top.laps_completed), int(stops.get(r.car_index, 0)),
                     _tyres(view, r.car_index), lap_clock(float(fastest.get(r.car_index, math.nan))), f"{r.points:g}",
                     r.finish_status.replace("_", " ").lower()])
    return ["## Finishing order", ""] + table(["Pos", "Driver", "Team", "Grid", "Laps", "Time or gap", "Stops", "Tyres (laps)",
                                               "Fastest lap", "Points", "Status"], rows)


def _story(view: RaceView) -> list[str]:
    ev = view.frames["events"]
    rows = []
    for e in ev[ev["kind"].isin(_TITLES)].itertuples(index=False):
        title = _TITLES[e.kind]
        who = "" if pd.isna(e.car_index) else view.code(int(e.car_index)) + " "
        detail = f" (wetness {e.detail})" if e.kind.startswith("LOW_GRIP") and e.detail else ""
        rows.append(["start" if e.lap == 0 else e.lap, race_clock(float(e.race_time_s)), f"{who}{title}{detail}"])
    n_pass, n_stop = int((ev["kind"] == "OVERTAKE").sum()), int((ev["kind"] == "PIT_STOP").sum())
    return ["## What happened", ""] + table(["Lap", "Race time", "Event"], rows) + [f"{n_pass} passes on track and {n_stop} pit stops.", ""]


def _names(codes: list[str]) -> str:
    counts = {c: codes.count(c) for c in dict.fromkeys(codes)}
    return ", ".join(c if n == 1 else f"{c} x{n}" for c, n in counts.items()) or "nobody"


def _car(view: RaceView, car: int, against: int | None) -> list[str]:
    e = view.entries[view.entries["car_index"] == car].iloc[0]
    c = view.rows("classification", car).iloc[0]
    laps = view.rows("laps", car).sort_values("lap")
    where = f"P{c['position']}" if pd.notna(c["position"]) else c["finish_status"].replace("_", " ").lower()
    lines = [f"## {e['driver_code']} ({e['driver_id']}): {where} from P{e['grid_position']}", ""]
    if not len(laps):
        return lines + ["Did not complete a lap.", ""]
    ev = view.frames["events"]
    passes = ev[ev["kind"] == "OVERTAKE"]
    made = [view.code(int(x)) for x in passes.loc[passes["car_index"] == car, "other_car_index"]]
    lost = [view.code(int(x)) for x in passes.loc[passes["other_car_index"] == car, "car_index"]]
    at = {int(r.lap): int(r.position) for r in laps.itertuples()}
    lines += [f"- **Position:** P{e['grid_position']} on the grid, P{at[1]} after lap 1; best P{min(at.values())}, worst P{max(at.values())}.",
              f"- **On track:** passed {_names(made)}; passed by {_names(lost)}.", ""]
    rows = []
    for s in view.stints(car):
        t = laps[(laps["lap"] >= s.first) & (laps["lap"] <= s.last)]
        plain = t[~t["pit_in"] & ~t["pit_out"]]["lap_time_s"]
        rows.append([s.number, s.compound, f"{s.first}–{s.last}", s.start_age,
                     lap_clock(float(plain.median())) if len(plain) else "–", lap_clock(float(t["lap_time_s"].min())),
                     int(t["in_traffic"].sum())])
    lines += table(["Stint", "Tyre", "Laps", "Age at start", "Median lap (no pit laps)", "Fastest lap", "Laps in traffic"], rows)
    stops = view.rows("pit_stops", car)
    if len(stops):
        rows = [[p.lap, f"{p.compound_before} to {p.compound_after if pd.notna(p.compound_after) else '–'}", f"{p.lane_loss_s:.2f}",
                 f"{p.stationary_s:.2f}", f"P{at[p.lap]}", f"P{at[min(p.lap + 3, max(at))]}"] for p in stops.itertuples(index=False)]
        lines += table(["Stop at the end of lap", "Tyres", "Pit lane (s)", "Stationary (s)", "Position on that lap", "Three laps later"], rows)
    if against is None:
        return lines
    split = time_split(view, car, against)
    if split is None:
        return lines + [f"The time split against {view.code(against)} is not available: its causes were not stored.", ""]
    return lines + _split(view, split)


def _split(view: RaceView, s: TimeSplit) -> list[str]:
    me, them = view.code(s.car), view.code(s.against)
    word = "behind" if s.gap_s >= 0 else "ahead"
    diffs = {c: s.difference(c) for c in CAUSES}
    lost = sorted((c for c in diffs if diffs[c] > 0.5), key=lambda c: -diffs[c])[:3]
    won = sorted((c for c in diffs if diffs[c] < -0.5), key=lambda c: diffs[c])[:3]
    say = lambda cs: ", ".join(f"{CAUSES[c][0]} ({diffs[c]:+.1f} s)" for c in cs) or "nothing over half a second"  # noqa: E731
    lines = [f"**Against {them}: {abs(s.gap_s):.3f} s {word} after {s.laps} laps.** {me} lost most in {say(lost)}, and gained most in {say(won)}.", ""]
    heads = ["Cause (s; positive is time lost)", me, them, "Difference"] + [f"laps {a}–{b}" for a, b, _ in s.by_stint]
    rows = []
    for c, (label, _) in CAUSES.items():
        if s.own[c] == 0 and s.other[c] == 0:
            continue
        rows.append([label, f"{s.own[c]:.2f}", f"{s.other[c]:.2f}", f"{diffs[c]:+.2f}"]
                    + ["" if c == "start" else f"{d[c]:+.2f}" for _, _, d in s.by_stint])
    rows.append(["**Gap**", "", "", f"**{s.gap_s:+.2f}**"] + [f"{sum(d.values()):+.2f}" for _, _, d in s.by_stint])
    return lines + table(heads, rows)


def lap_table(view: RaceView, car: int) -> list[str]:
    laps = view.rows("laps", car).sort_values("lap")
    rows = []
    for r in laps.itertuples(index=False):
        notes = [t for t, on in (("pits", r.pit_in), ("out lap", r.pit_out), ("traffic", r.in_traffic),
                                 ("Overtake", bool(r.overtake) if pd.notna(r.overtake) else False)) if on]
        rows.append([r.lap, r.position, lap_clock(r.lap_time_s), f"{r.s1_s:.3f}", f"{r.s2_s:.3f}", f"{r.s3_s:.3f}",
                     f"{r.gap_to_leader_s:.3f}", r.compound, r.tyre_age_laps, f"{r.fuel_kg:.1f}", ", ".join(notes)])
    return [f"### Laps of {view.code(car)}", ""] + table(["Lap", "Pos", "Lap time", "S1", "S2", "S3", "Gap to leader (s)", "Tyre", "Age",
                                                          "Fuel (kg)", "Notes"], rows)


def render_race(view: RaceView, header: list[str], cars: list[int], *, against: int | None = None, laps: bool = False,
                title: str = "") -> str:
    """`cars` in detail, each against `against`, or by default the winner (the runner-up for the winner itself)."""
    order = finishing_order(view)["car_index"].tolist()
    lines = [f"# Simulated race {view.sim}: {title}", "", *header, f"- **This race:** simulation {view.sim}, {view.origin}", ""]
    lines += _result(view) + _story(view)
    split_cars = set(view.frames["attribution"]["car_index"].astype(int))
    for car in cars:
        rival = against if against is not None else next((c for c in order if c != car), None)
        if against is None and rival not in split_cars:              # stored tables: only the primary cars have causes
            rival = next((c for c in order if c != car and c in split_cars), rival)
        lines += _car(view, car, None if rival == car else rival)
        if laps:
            lines += lap_table(view, car)
    lines += ["## How to read this", "",
              "- One simulated race is one possible outcome, not a forecast. `f1sim report` summarises all of them.",
              "- The causes add up to the gap exactly, over the laps both cars completed. Under a Safety Car every car laps at the "
              "queue's pace, so time lost in one row can come back in the neutralisation row.",
              "- Car and driver pace are one row: two drivers share a car, so the data cannot say how much is the car's.",
              "- The engine runs whole laps: its sector times are a fixed split of each lap. Gains by track segment are measured from "
              "telemetry, not simulated (`f1sim segments explain`).", ""]
    return "\n".join(lines)
