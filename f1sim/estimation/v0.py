"""Model v0: a race template and parameter layers for a real event, from a `DataView` (D-038).

Inputs are the pre-race facts (`prerace.read_prerace`), the stationary pit times of earlier races
visible in the same view, the user-supplied overtaking priors, the regulations in force, and the
assumed values in `config/model_v0.yaml`.

Pace: each starter's best qualifying lap `b_i` gives a gap `g_i = b_i - min(b)`. The team offset is
the mean gap of its starters, and the driver offset is the rest, so `car + driver = g_i` exactly. A
starter without a time gets the slowest time set plus `no_qualifying_time_penalty_s` (an assumption,
noted). Both offsets carry an assumed normal uncertainty, drawn once per simulation, so the race pace
order can differ from the qualifying order.

Strategy: every car runs MEDIUM, stops once at `round(laps x pit_lap_fraction)`, and finishes on HARD.
With no tyre model this is neutral by construction.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from f1sim.config.layers import LayeredParameters, Settings, read_yaml
from f1sim.config.regulations_loader import RegulationSet, load_regulations
from f1sim.data.asof import DataView
from f1sim.errors import ConfigError
from f1sim.estimation.prerace import PreRace
from f1sim.models.params import Layer, Origin, Param, Status, Uncertainty
from f1sim.models.template import Entry, RaceTemplate, StintSpec, StrategySpec

CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"
MODEL_V0_PATH = CONFIG_DIR / "model_v0.yaml"
PRIORS_PATH = CONFIG_DIR / "priors" / "overtaking_user_supplied.yaml"
COMPOUNDS = ("MEDIUM", "HARD")


@dataclass(frozen=True)
class V0Config:
    model_version: str
    assumed: dict[str, dict]
    stationary_window_s: tuple[float, float]
    source: str

    def value(self, key: str) -> float:
        return float(self.assumed[key]["value"])


def load_v0_config(path: Path | None = None) -> V0Config:
    path = Path(path or MODEL_V0_PATH)
    raw = read_yaml(path)
    try:
        assumed = dict(raw["assumed"])
        for key, entry in assumed.items():
            if not {"value", "units", "why"} <= set(entry):
                raise ConfigError(f"{path.name}: {key} needs value, units and why")
        lo, hi = raw["estimation"]["stationary_window_s"]
        return V0Config(str(raw["model_version"]), assumed, (float(lo), float(hi)), f"config:{path.name}")
    except (KeyError, TypeError, ValueError) as exc:
        raise ConfigError(f"{path.name}: malformed ({exc})") from None


@dataclass(frozen=True)
class V0Inputs:
    template: RaceTemplate
    layers: LayeredParameters
    regulations: RegulationSet
    notes: tuple[str, ...]


def _assumed(cfg: V0Config, name: str, key: str, *, value: float | None = None, sd: float | None = None,
             evidence: str | None = None) -> Param:
    entry = cfg.assumed[key]
    return Param(name=name, value=float(entry["value"] if value is None else value), units=str(entry["units"]),
                 status=Status.ASSUMED, origin=Origin.DEFAULT, layer=Layer.DEFAULT, source=f"{cfg.source}#{key}",
                 uncertainty=Uncertainty("normal", sd=sd) if sd is not None else None,
                 evidence=evidence or str(entry["why"]))


def _estimated(name: str, value, units: str, source: str, evidence: str, *, sd: float | None = None,
               sample_size: int | None = None, status: Status = Status.ESTIMATED,
               origin: Origin = Origin.DERIVED, snapshot_id: str | None = None) -> Param:
    return Param(name=name, value=value, units=units, status=status, origin=origin, layer=Layer.ESTIMATED,
                 source=source, uncertainty=Uncertainty("normal", sd=sd) if sd is not None else None,
                 sample_size=sample_size, evidence=evidence, snapshot_id=snapshot_id)


def stationary_times(view: DataView, window: tuple[float, float]) -> pd.DataFrame:
    """Normal race stops visible in the view: team_id, stationary_time_s (earlier races only, by construction)."""
    pits = view.table("pit_stops")
    pits = pits[pits["session_id"].str.endswith(":R") & pits["stationary_time_s"].between(*window)]
    if not len(pits):
        return pd.DataFrame({"team_id": pd.Series(dtype="string"), "stationary_time_s": pd.Series(dtype=float)})
    entries = view.table("entries")[["session_id", "driver_id", "team_id"]]
    merged = pits.merge(entries, on=["session_id", "driver_id"], how="inner")
    return merged[["team_id", "stationary_time_s"]].astype({"stationary_time_s": float})


def overtaking_prior(circuit_id: str, path: Path | None = None) -> tuple[dict[str, float], str]:
    raw = yaml.safe_load(Path(path or PRIORS_PATH).read_text(encoding="utf-8"))
    rows = {c["circuit_id"]: c for c in raw["circuits"]}
    keys = {"overtake.p_max": "maximum_chance", "overtake.steepness_per_s": "steepness_per_s",
            "overtake.threshold_s": "threshold_s"}
    if circuit_id in rows:
        return {k: float(rows[circuit_id][v]) for k, v in keys.items()}, f"prior for {circuit_id}"
    med = {k: float(np.median([float(c[v]) for c in rows.values()])) for k, v in keys.items()}
    return med, f"{circuit_id} not covered by the priors: median over the {len(rows)} circuits that are"


def build_inputs(view: DataView, pre: PreRace, settings: Settings, *, config: V0Config | None = None) -> V0Inputs:
    cfg = config or load_v0_config()
    snap = view.snapshot_id
    notes = list(pre.notes)
    regs = load_regulations(pre.season, pre.race_start.date(), pre.event_id)

    # --- pace from qualifying ---
    best = pre.quali_best_s.copy()
    if np.all(np.isnan(best)):
        raise ConfigError(f"{pre.event_id}: no qualifying times; model v0 cannot set pace")
    penalty = cfg.value("no_qualifying_time_penalty_s")
    filled = np.where(np.isnan(best), np.nanmax(best) + penalty, best)
    gap = filled - filled.min()
    teams = sorted(set(pre.team_ids))
    team_gap = {t: float(np.mean([gap[i] for i in range(pre.n) if pre.team_ids[i] == t])) for t in teams}
    q_source = f"snapshot:{snap}#qualifying/{pre.event_id}:Q"

    from f1sim.config.energy import energy_params

    defaults: list[Param] = list(regs.params.values()) + energy_params()
    estimated: list[Param] = []
    car_sd, drv_sd = cfg.value("car_offset_sd_s"), cfg.value("driver_offset_sd_s")
    for t in teams:
        n_t = sum(1 for x in pre.team_ids if x == t)
        estimated.append(_estimated(f"pace.car_offset_s.{t}", round(team_gap[t], 4), "s", q_source,
                                    f"mean gap of the team's {n_t} starter(s) to the fastest qualifying lap; "
                                    f"sd assumed (model_v0.yaml#car_offset_sd_s)", sd=car_sd, sample_size=n_t,
                                    snapshot_id=snap))
    for i, d in enumerate(pre.driver_ids):
        how = "best of Q1-Q3" if not np.isnan(best[i]) else f"no time set: slowest time + {penalty} s (assumed)"
        estimated.append(_estimated(f"pace.driver_offset_s.{d}", round(float(gap[i] - team_gap[pre.team_ids[i]]), 4),
                                    "s", q_source, f"gap to the fastest lap ({how}) minus the team offset; "
                                    f"sd assumed (model_v0.yaml#driver_offset_sd_s)", sd=drv_sd, sample_size=1,
                                    status=Status.ESTIMATED if not np.isnan(best[i]) else Status.ASSUMED,
                                    snapshot_id=snap))
        defaults.append(_assumed(cfg, f"pace.lap_noise_sd_s.{d}", "lap_noise_sd_s"))
    ratio = cfg.value("race_to_qualifying_ratio")
    defaults.append(Param("pace.reference_lap_s", round(float(filled.min()) * ratio, 4), "s", Status.ASSUMED,
                          Origin.DEFAULT, Layer.DEFAULT, f"{cfg.source}#race_to_qualifying_ratio",
                          evidence=f"fastest qualifying lap {filled.min():.3f} s x {ratio} (ratio assumed)"))

    # --- circuit ---
    estimated.append(_estimated("circuit.lap_length_m", pre.lap_length_m, "m", f"snapshot:{snap}#events/{pre.event_id}",
                                "FIA circuit map (D-031)", status=Status.MEASURED, origin=Origin.FIA_DOCUMENT,
                                snapshot_id=snap))
    if pre.sector_m is not None:
        total = sum(pre.sector_m)
        frac = tuple(round(s / total, 6) for s in pre.sector_m)
        frac = (frac[0], frac[1], round(1.0 - frac[0] - frac[1], 6))
        estimated.append(_estimated("circuit.sector_fraction", frac, "fraction", f"snapshot:{snap}#circuits/{pre.event_id}",
                                    "sector lengths from the FIA circuit map, as shares of their sum",
                                    status=Status.MEASURED, origin=Origin.FIA_DOCUMENT, snapshot_id=snap))
    else:
        defaults.append(Param("circuit.sector_fraction", (0.333334, 0.333333, 0.333333), "fraction", Status.ASSUMED,
                              Origin.DEFAULT, Layer.DEFAULT, "f1sim.estimation.v0",
                              evidence="no sector lengths published: equal thirds"))
        notes.append("no sector lengths: equal thirds assumed")

    # --- tyres, fuel ---
    for c in COMPOUNDS:
        defaults.append(_assumed(cfg, f"tyre.{c}.offset_s", "tyre_offset_s"))
        defaults.append(_assumed(cfg, f"tyre.{c}.deg_s_per_lap", "tyre_deg_s_per_lap"))
    for t in teams:
        defaults.append(Param(f"tyre.deg_multiplier.{t}", 1.0, "ratio", Status.ASSUMED, Origin.DEFAULT, Layer.DEFAULT,
                              f"{cfg.source}#tyre_deg_s_per_lap", evidence="no tyre model in v0"))
    start_kg = cfg.value("fuel_start_mass_kg")
    defaults.append(_assumed(cfg, "fuel.start_mass_kg", "fuel_start_mass_kg"))
    defaults.append(Param("fuel.burn_kg_per_lap", round((start_kg - 1.0) / pre.n_laps, 6), "kg/lap", Status.ASSUMED,
                          Origin.DEFAULT, Layer.DEFAULT, f"{cfg.source}#fuel_start_mass_kg",
                          evidence=f"(start mass - 1 kg) / {pre.n_laps} laps"))
    defaults.append(_assumed(cfg, "fuel.time_per_kg_s", "fuel_time_per_kg_s"))

    # --- pit stops ---
    defaults.append(_assumed(cfg, "pit.lane_loss_s", "pit_lane_loss_s"))
    stops = stationary_times(view, cfg.stationary_window_s)
    lo, hi = cfg.stationary_window_s
    for t in teams:
        own = stops.loc[stops["team_id"] == t, "stationary_time_s"]
        if len(own):
            estimated.append(_estimated(f"pit.stationary_s.{t}", round(float(own.median()), 3), "s",
                                        f"snapshot:{snap}#pit_stops (earlier races)",
                                        f"median of {len(own)} race stop(s) in earlier non-holdout races, "
                                        f"stationary {lo}-{hi} s", sample_size=int(len(own)), snapshot_id=snap))
        else:
            defaults.append(_assumed(cfg, f"pit.stationary_s.{t}", "pit_stationary_fallback_s"))
    if not len(stops):
        notes.append("no earlier race stops: every team's stationary time assumed")

    # --- traffic, start ---
    defaults.append(_assumed(cfg, "traffic.min_gap_s", "min_gap_s"))
    defaults.append(_assumed(cfg, "start.grid_slot_gap_s", "grid_slot_gap_s"))
    prior, how = overtaking_prior(pre.circuit_id)
    for name, value in prior.items():
        estimated.append(Param(name, value, {"overtake.p_max": "probability", "overtake.steepness_per_s": "1/s",
                                             "overtake.threshold_s": "s"}[name], Status.ASSUMED, Origin.USER_SUPPLIED,
                               Layer.ESTIMATED, "config:priors/overtaking_user_supplied.yaml", evidence=how))
    if "not covered" in how:
        notes.append(how)

    # --- template ---
    pit_lap = int(min(pre.n_laps - 1, max(1, round(pre.n_laps * cfg.value("pit_lap_fraction")))))
    entries = tuple(Entry(c, t, d, k) for c, t, d, k in zip(pre.car_ids, pre.team_ids, pre.driver_ids, pre.driver_codes))
    order = sorted(range(pre.n), key=lambda i: int(pre.grid_slot[i]))
    primary = tuple(d for d in settings.primary_driver_ids if d in pre.driver_ids)
    template = RaceTemplate(
        event_id=pre.event_id, event_name=pre.name, season=pre.season, round=pre.round, circuit_id=pre.circuit_id,
        race_start=pre.race_start, n_laps=pre.n_laps, entries=entries, grid=tuple(pre.car_ids[i] for i in order),
        grid_kind="official", compounds=COMPOUNDS, compound_is_dry=(True, True),
        strategies=tuple(StrategySpec(c, "v0-one-stop", 0, (StintSpec("MEDIUM", pit_lap), StintSpec("HARD", None)))
                         for c in pre.car_ids),
        primary_team_id=settings.primary_team_id, primary_driver_ids=primary, synthetic=False, dataset_id=snap,
    )
    return V0Inputs(template, LayeredParameters(tuple(defaults), tuple(estimated)), regs, tuple(notes))
