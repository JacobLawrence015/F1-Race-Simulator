"""Driver traits and a team's effective performance profile over the season (MATHS.md 6 and 7; D-049).

Everything comes from the completed non-holdout races, read through a DataView. Each value carries its
sample size. Fractions of lap time are also shown as seconds on a 90 s lap ("s/90").

**Driver traits:**
- **Race pace within the team.** The driver's race-fit effect minus the team's, as a fraction of the
  race's median pace. The mean over races, shrunk toward 0 by empirical Bayes across drivers.
- **Qualifying gap to the teammate,** in the last segment both reached (Q3, else Q2, else Q1). The mean
  over events.
- **Consistency.** The median over races of the robust residual spread of representative laps.
- **Tyre management.** A degradation multiplier against the field. Per race, x = the fitted field
  degradation at each lap's tyre age. Within each of the driver's stints, x and the lap residual are
  centred, and m = 1 + sum(xc * rc) / sum(xc^2). Centring inside the stint matters: without it the
  driver's own effect absorbs part of their slope. A planted 0.7 then read 0.91 (tests/
  test_season_profiles.py). The sums are pooled over races and shrunk toward 1 with the weight of a
  typical driver's evidence (the median sum(xc^2)). Below 1 means the driver's tyres wore more slowly
  than the field's.
- **Starts.** Places gained from the grid to the end of lap 1, minus the average gain from that grid
  slot in the same races. Pit-lane starts are left out.
- **Retirements and non-starts.** Counts only: Jolpica gives no cause ("Retired").
- **Not estimated:** wet weather (3 wet races), overtaking and defending (Stage 5), and performance
  under pressure (MATHS.md 6).

**Team profile:**
- gaps to the field by segment type, per event and pooled, in qualifying and in the race, with
  bootstrap intervals over events (D-047);
- top speed on the longest straight, and the clipping cost there;
- the team degradation multiplier;
- the qualifying-to-race conversion (v1's correction);
- stationary pit times;
- retirements.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from f1sim.data.asof import DataView
from f1sim.errors import LeakageError, MissingDataError
from f1sim.estimation.history import RaceFacts, race_facts
from f1sim.estimation.v1 import deltas, eb_shrink

REF_LAP = 90.0


@dataclass(frozen=True)
class Season:
    view: DataView
    events: tuple[str, ...]
    facts: dict[str, RaceFacts]          # race facts with a linear fit (others skipped)
    team_of: dict[str, str]              # driver -> team at their latest race


def load_season(view: DataView, holdout: set[str]) -> Season:
    ev = view.table("events").sort_values("round")
    done = ev[ev["completed"].fillna(False).astype(bool) & ~ev["event_id"].isin(holdout)]
    facts, team_of = {}, {}
    for e in done["event_id"]:
        f = race_facts(view, e, cross_validate=False)
        if "linear" in f.fits:
            facts[e] = f
        team_of.update(f.driver_team)
    return Season(view, tuple(done["event_id"]), facts, team_of)


def _residuals(f: RaceFacts) -> pd.DataFrame:
    fit = f.fit("linear")
    laps = f.rep.laps[f.rep.laps["driver_id"].isin(fit.driver_effect)].copy()
    k = laps["compound"].map({c: v[0] for c, v in fit.deg.items()}).astype(float)
    off = laps["compound"].map(fit.compound_offset).astype(float)
    pred = (fit.mu + laps["driver_id"].map(fit.driver_effect) + off + k * laps["tyre_age"]
            + fit.trend_s_per_lap * laps["lap_number"])
    return laps.assign(x=k * laps["tyre_age"], r=laps["lap_time_s"] - pred)


def deg_multipliers(season: Season, by: str = "driver_id") -> pd.DataFrame:
    """Degradation multiplier against the field, pooled over races and shrunk toward 1 (see module doc)."""
    acc: dict[str, list[float]] = {}
    for f in season.facts.values():
        df = _residuals(f)
        grp = df.groupby(["driver_id", "stint_number"])
        df = df.assign(xc=df["x"] - grp["x"].transform("mean"), rc=df["r"] - grp["r"].transform("mean"))
        if by == "team_id":
            df = df.assign(team_id=df["driver_id"].map(f.driver_team))
        for key, g in df.groupby(by):
            a = acc.setdefault(str(key), [0.0, 0.0, 0])
            a[0] += float((g["xc"] ** 2).sum())
            a[1] += float((g["xc"] * g["rc"]).sum())
            a[2] += len(g)
    if not acc:
        return pd.DataFrame(columns=["multiplier", "raw", "laps"])
    lam = float(np.median([a[0] for a in acc.values()]))
    rows = {k: {"multiplier": 1.0 + a[1] / (a[0] + lam), "raw": 1.0 + a[1] / a[0] if a[0] > 0 else np.nan, "laps": a[2]}
            for k, a in acc.items()}
    return pd.DataFrame(rows).T


def race_pace_within_team(season: Season) -> pd.DataFrame:
    groups: dict[str, list[float]] = {}
    for f in season.facts.values():
        fit = f.fit("linear")
        for d, e in fit.driver_effect.items():
            groups.setdefault(d, []).append((e - fit.team_effect[fit.driver_team[d]]) / fit.mu)
    shrunk = eb_shrink(groups)
    return pd.DataFrame({d: {"within_team_frac": shrunk.get(d, 0.0), "raw_mean_frac": float(np.mean(v)),
                             "pace_races": len(v)} for d, v in groups.items()}).T


def quali_gap_to_teammate(season: Season) -> pd.DataFrame:
    rows: dict[str, list[float]] = {}
    for e in season.events:
        q = season.view.table("qualifying", session_id=f"{e}:Q")
        for _, g in q.groupby("team_id"):
            if len(g) != 2:
                continue
            a, b = g.iloc[0], g.iloc[1]
            for seg in ("q3_s", "q2_s", "q1_s"):
                if pd.notna(a[seg]) and pd.notna(b[seg]):
                    ta, tb = float(a[seg]), float(b[seg])
                    if max(ta, tb) > 1.07 * min(ta, tb):         # not a representative lap (D-044)
                        break
                    rows.setdefault(str(a["driver_id"]), []).append((ta - tb) / tb)
                    rows.setdefault(str(b["driver_id"]), []).append((tb - ta) / ta)
                    break
    return pd.DataFrame({d: {"quali_gap_frac": float(np.mean(v)), "events": len(v)} for d, v in rows.items()}).T


def consistency(season: Season) -> pd.DataFrame:
    vals: dict[str, list[float]] = {}
    for f in season.facts.values():
        fit = f.fit("linear")
        for d, s in fit.residual_sd.items():
            if np.isfinite(s):
                vals.setdefault(d, []).append(s / fit.mu)
    return pd.DataFrame({d: {"consistency_frac": float(np.median(v)), "cons_races": len(v)} for d, v in vals.items()}).T


def start_gains(season: Season) -> pd.DataFrame:
    rows = []
    for e in season.events:
        grid = season.view.table("grids", event_id=e)
        grid = grid[(grid["session_code"] == "R") & (grid["grid_kind"] == "official") & grid["position"].notna()]
        try:
            lp = season.view.table("lap_positions", session_id=f"{e}:R")
        except LeakageError:
            continue
        lap1 = lp[lp["lap_number"] == 1].set_index("driver_id")["position"]
        for r in grid.itertuples(index=False):
            if r.driver_id in lap1.index and pd.notna(lap1[r.driver_id]):
                rows.append({"event": e, "driver_id": r.driver_id, "slot": int(r.position),
                             "gain": int(r.position) - int(lap1[r.driver_id])})
    df = pd.DataFrame(rows)
    if not len(df):
        return pd.DataFrame(columns=["start_excess", "starts"])
    expected = df.groupby("slot")["gain"].mean()
    df["excess"] = df["gain"] - df["slot"].map(expected)
    return df.groupby("driver_id").agg(start_excess=("excess", "mean"), starts=("excess", "size"))


def retirements(season: Season) -> pd.DataFrame:
    rows = []
    for e in season.events:
        res = season.view.table("results", session_id=f"{e}:R")
        for r in res.itertuples(index=False):
            rows.append({"driver_id": r.driver_id, "team_id": r.team_id, "dns": r.finish_status == "DNS",
                         "retired": r.finish_status == "RETIRED", "started": r.finish_status != "DNS"})
    df = pd.DataFrame(rows)
    return df


def driver_table(season: Season) -> pd.DataFrame:
    parts = [race_pace_within_team(season), quali_gap_to_teammate(season), consistency(season),
             deg_multipliers(season).rename(columns={"multiplier": "tyre_multiplier", "raw": "tyre_raw", "laps": "tyre_laps"}),
             start_gains(season)]
    df = pd.concat(parts, axis=1)
    ret = retirements(season).groupby("driver_id").agg(entered=("started", "size"), retired=("retired", "sum"),
                                                        dns=("dns", "sum"))
    df = df.join(ret, how="left")
    df["team_id"] = [season.team_of.get(d, "") for d in df.index]
    return df.sort_values(["team_id"])


def _fmt_frac(x) -> str:
    if x is None or pd.isna(x):
        return "-"
    return f"{100 * x:+.2f}% ({x * REF_LAP:+.3f} s)"


def _n(x) -> int:
    return 0 if x is None or pd.isna(x) else int(x)


def render_drivers(df: pd.DataFrame, season: Season) -> str:
    lines = [
        f"# Driver traits, 2026 (completed non-holdout races)", "",
        f"Generated by `f1sim profiles drivers` from snapshot `{season.view.snapshot_id}` over {len(season.events)} races "
        f"({len(season.facts)} with a race fit). Method: `f1sim/estimation/season_profiles.py` (MATHS.md 6, DECISIONS.md D-049). "
        "Percentages are of lap time; seconds in brackets are on a 90 s lap. Negative pace and gap values mean faster; "
        "a tyre multiplier below 1 means slower wear than the field; a positive start value means more places gained on "
        "lap 1 than the average from the same grid slot.", "",
        "| Driver | Team | race pace within team (races) | qualifying gap to teammate (events) | consistency (races) | "
        "tyre multiplier (laps) | start, places (starts) | retired / DNS of entered |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for d, r in df.iterrows():
        cons = r.get("consistency_frac")
        cons_s = "-" if pd.isna(cons) else f"{100 * cons:.2f}% ({cons * REF_LAP:.3f} s) ({_n(r.get('cons_races'))})"
        tm = "-" if pd.isna(r.get("tyre_multiplier")) else f"{r['tyre_multiplier']:.2f} ({_n(r.get('tyre_laps'))})"
        st = "-" if pd.isna(r.get("start_excess")) else f"{r['start_excess']:+.2f} ({_n(r.get('starts'))})"
        lines.append(f"| {d} | {r.get('team_id', '')} | {_fmt_frac(r.get('within_team_frac'))} ({_n(r.get('pace_races'))}) | "
                     f"{_fmt_frac(r.get('quali_gap_frac'))} ({_n(r.get('events'))}) | {cons_s} | {tm} | {st} | "
                     f"{_n(r.get('retired'))} / {_n(r.get('dns'))} of {_n(r.get('entered'))} |")
    lines += ["", "## Not estimated", "",
              "- Wet-weather pace: three scored races had wet running; too few for a driver estimate.",
              "- Overtaking and defending: Stage 5 (battle model).",
              "- Performance under pressure: no measure found that separates it from traffic effects (MATHS.md 6).",
              "- Causes of retirement: the race results give only 'Retired'.", "",
              "## How to read this", "",
              "- Car and driver cannot be separated: these are deviations around the team, so a driver paired with a fast "
              "teammate looks slower.",
              "- Race pace within the team is shrunk toward 0 by empirical Bayes; the raw mean is in the data, not shown.",
              "- Tyre multipliers rest on the race fits' degradation slopes, which are small at many circuits; values far "
              "from 1 with few laps are noise."]
    return "\n".join(lines) + "\n"


# --- team profile ------------------------------------------------------------------------------------

def _boot_mean(values: np.ndarray, replicates: int = 2000, seed: int = 0) -> tuple[float, float, float]:
    v = np.asarray(values, dtype=float)
    v = v[np.isfinite(v)]
    if v.size == 0:
        return float("nan"), float("nan"), float("nan")
    if v.size == 1:
        return float(v[0]), float("nan"), float("nan")
    rng = np.random.Generator(np.random.PCG64(np.random.SeedSequence(seed, spawn_key=(0x7EA,))))
    means = v[rng.integers(0, v.size, size=(replicates, v.size))].mean(axis=1)
    lo, hi = np.quantile(means, [0.025, 0.975])
    return float(v.mean()), float(lo), float(hi)


def team_event_rows(season: Season, team: str, progress=lambda s: None) -> pd.DataFrame:
    """Per event and session: the team's segment-type gaps to the field median (fractions), top speed and
    clipping cost on the longest straight against the field median."""
    from f1sim.estimation import segments as sg
    from f1sim.estimation.explain import _speeds
    from f1sim.estimation.profiles import clipping, event_traces, segment_table, team_profile

    rows = []
    for e in season.events:
        ev = season.view.table("events", event_id=e).iloc[0]
        try:
            seg = sg.load(int(ev["season"]), str(ev["circuit_id"]))
            et = event_traces(season.view, e, float(ev["lap_length_m"]))
        except MissingDataError as exc:
            progress(f"{e}: skipped ({exc})")
            continue
        for session, code, traces in (("qualifying", "Q", et.quali), ("race", "R", et.race)):
            usable = sum(len(v) for v in traces.values())
            if usable < 20 or usable < 0.5 * et.candidates[code]:      # e.g. the stale 2026 Hungary race (D-047)
                progress(f"{e} {session}: left out, {usable} of {et.candidates[code]} laps usable")
                continue
            ent = season.view.table("entries", session_id=f"{e}:{code}")
            dt = dict(zip(ent["driver_id"], ent["team_id"]))
            prof = team_profile(segment_table(traces, seg, dt), seg)
            if team not in prof.by_kind_frac.index:
                continue
            row = {"event": e, "session": session}
            for k, v in (prof.by_kind_frac.loc[team] - prof.by_kind_frac.median()).items():
                row[f"gap_{k}"] = float(v)
            row["gap_lap"] = float(prof.lap_gap[team] / prof.field.sum())
            sp = _speeds(traces, seg, dt)
            top = [c for c in sp.columns if c.startswith("top speed")]
            if top and team in sp.index:
                col = max(top, key=lambda c: sp[c].median())                    # the fastest straight
                row["top_speed_vs_field_kph"] = float(sp.loc[team, col] - sp[col].median())
            cl = clipping(traces, seg, dt)
            if len(cl):
                longest = cl[cl["length_m"] == cl["length_m"].max()].set_index("team_id")
                if team in longest.index:
                    row["clip_vs_field"] = float(longest.loc[team, "clip"] - longest["clip"].median())
                    row["clip_loss_vs_field_s"] = float(longest.loc[team, "time_loss_s"] - longest["time_loss_s"].median())
            rows.append(row)
        progress(f"{e}: done")
    return pd.DataFrame(rows)


def render_team(team: str, season: Season, events: pd.DataFrame, drivers: pd.DataFrame) -> str:
    lines = [f"# {team}: effective performance profile, 2026", "",
             f"Generated by `f1sim profiles team {team}` from snapshot `{season.view.snapshot_id}` over the "
             f"{len(season.events)} completed non-holdout races (MATHS.md 7, DECISIONS.md D-049). No aerodynamic or "
             "power-unit figure is invented: every number is an observable quantity, with its sample size. Gaps are "
             f"{team} minus the field median; negative is faster. Brackets are 95% bootstrap intervals over events.", ""]
    lines += ["## Time by segment type (share of the field's time in that type)", "",
              "| Session | events | straight | braking | corner | traction | whole lap |", "|---|---|---|---|---|---|---|"]
    for session in ("qualifying", "race"):
        sub = events[events["session"] == session] if len(events) else events
        if not len(sub):
            continue
        cells = []
        for col in ("gap_straight", "gap_braking", "gap_corner", "gap_traction", "gap_lap"):
            m, lo, hi = _boot_mean(sub[col].to_numpy() if col in sub else np.array([]))
            cells.append("-" if not np.isfinite(m) else (f"{100 * m:+.2f}%" + ("" if not np.isfinite(lo) else f" [{100 * lo:+.2f}, {100 * hi:+.2f}]")))
        lines.append(f"| {session} | {len(sub)} | " + " | ".join(cells) + " |")
    lines += ["", "## Straight-line speed and energy-limited running (longest straight of each event)", "",
              "| Session | events | top speed vs field (km/h) | clipping index vs field (points) | clipping time loss vs field (s per lap) |",
              "|---|---|---|---|---|"]
    for session in ("qualifying", "race"):
        sub = events[events["session"] == session] if len(events) else events
        if not len(sub):
            continue
        a = _boot_mean(sub.get("top_speed_vs_field_kph", pd.Series(dtype=float)).to_numpy())
        b = _boot_mean(100 * sub.get("clip_vs_field", pd.Series(dtype=float)).to_numpy())
        c = _boot_mean(sub.get("clip_loss_vs_field_s", pd.Series(dtype=float)).to_numpy())
        f = lambda t, d: "-" if not np.isfinite(t[0]) else (f"{t[0]:+.{d}f}" + ("" if not np.isfinite(t[1]) else f" [{t[1]:+.{d}f}, {t[2]:+.{d}f}]"))  # noqa: E731
        lines.append(f"| {session} | {len(sub)} | {f(a, 1)} | {f(b, 2)} | {f(c, 3)} |")
    team_deg = deg_multipliers(season, by="team_id")
    corr = []
    for fct in season.facts.values():
        dt, _ = deltas(fct)
        if team in dt:
            corr.append(dt[team])
    stops = season.view.table("pit_stops")
    stops = stops[stops["session_id"].str.endswith(":R") & stops["stationary_time_s"].between(1.5, 6.0)]
    ent = season.view.table("entries")[["session_id", "driver_id", "team_id"]]
    stops = stops.merge(ent, on=["session_id", "driver_id"])
    own = stops.loc[stops["team_id"] == team, "stationary_time_s"].astype(float)
    ret = retirements(season)
    tr = ret[ret["team_id"] == team]
    m_corr = _boot_mean(np.array(corr))
    if team in team_deg.index:
        deg_line = (f"- Degradation multiplier against the field: {team_deg.loc[team, 'multiplier']:.2f} over "
                    f"{int(team_deg.loc[team, 'laps'])} representative race laps (shrunk toward 1; raw "
                    f"{team_deg.loc[team, 'raw']:.2f}). Below 1 means slower wear than the field.")
    else:
        deg_line = "- Degradation multiplier: no data."
    lines += ["", "## Tyres, race conversion, pit stops, reliability", "", deg_line,
              f"- Qualifying-to-race conversion (race pace gap minus qualifying gap, centred per race): mean "
              f"{100 * m_corr[0]:+.3f}% of lap time [{100 * m_corr[1]:+.3f}, {100 * m_corr[2]:+.3f}] over {len(corr)} races "
              f"({m_corr[0] * REF_LAP:+.3f} s on a 90 s lap). Negative means better in the race than in qualifying.",
              f"- Stationary pit time: median {own.median():.2f} s, middle half {own.quantile(0.25):.2f} to "
              f"{own.quantile(0.75):.2f} s, {len(own)} stops; field median {stops['stationary_time_s'].astype(float).median():.2f} s.",
              f"- Retirements: {int(tr['retired'].sum())} and {int(tr['dns'].sum())} non-starts in {int(tr['started'].sum())} "
              f"starts (field: {int(ret['retired'].sum())} in {int(ret['started'].sum())}). Causes are not in the data.", ""]
    mine = drivers[drivers["team_id"] == team] if len(drivers) else drivers
    if len(mine):
        lines += ["## Drivers", "", "See `2026-driver-profiles.md` for every driver. Here:", ""]
        for d, r in mine.iterrows():
            tm = "-" if pd.isna(r.get("tyre_multiplier")) else f"{r['tyre_multiplier']:.2f}"
            st = "-" if pd.isna(r.get("start_excess")) else f"{r['start_excess']:+.2f} places over {_n(r.get('starts'))} starts"
            lines.append(f"- {d}: race pace within the team {_fmt_frac(r.get('within_team_frac'))} over {_n(r.get('pace_races'))} "
                         f"races; qualifying gap to teammate {_fmt_frac(r.get('quali_gap_frac'))} over {_n(r.get('events'))} "
                         f"events; tyre multiplier {tm}; start {st}.")
    if len(events):
        lines += ["", "## Per event (the rows behind the pooled tables)", "",
                  "| Event | session | whole lap | straight | corner | top speed (km/h) | clipping (points) | clipping loss (s) |",
                  "|---|---|---|---|---|---|---|---|"]
        g = lambda r, c, s=100, d=2: "-" if c not in r or pd.isna(r[c]) else f"{s * r[c]:+.{d}f}"  # noqa: E731
        for r in events.sort_values(["event", "session"]).to_dict("records"):
            lines.append(f"| {r['event']} | {r['session']} | {g(r, 'gap_lap')}% | {g(r, 'gap_straight')}% | "
                         f"{g(r, 'gap_corner')}% | {g(r, 'top_speed_vs_field_kph', 1, 1)} | {g(r, 'clip_vs_field')} | "
                         f"{g(r, 'clip_loss_vs_field_s', 1, 3)} |")
    lines += ["", "## Limits", "",
              "- Both cars are treated as one specification; car and driver cannot be separated (MATHS.md 7).",
              "- Segment-type gaps rest on telemetry at about 4 Hz and on segment labels from each event's qualifying trace "
              "(D-047). A session with fewer than half its offered laps usable (stale or missing telemetry, such as the "
              "Hungary race) is left out.",
              "- Race laps differ between teams in fuel, tyres and traffic.",
              "- The clipping index is evidence of energy-limited running, not a battery measurement."]
    return "\n".join(lines) + "\n"
