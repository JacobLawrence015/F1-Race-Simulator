"""RaceResult -> table columns (numpy only, so it runs cheaply inside worker processes).

Tables (CONTRACTS.md 6.3): simulations, classification, laps, stints, pit_stops, events, attribution.
Only completed laps become rows, so no stored lap value is missing. Missing classification positions
stay missing (NaN here, nullable NA in Parquet); they are never written as 0.
"""
from __future__ import annotations

import numpy as np

from f1sim.models.race import ATTRIBUTION_COMPONENTS, RaceResult, result_hash

DETAIL_TABLES = ("laps", "stints", "pit_stops", "events", "attribution")


def result_to_columns(result: RaceResult, attribution_cars: tuple[int, ...], *,
                      detail: bool = True) -> dict[str, dict[str, np.ndarray]]:
    sim = result.simulation_index
    n, laps = len(result.car_ids), result.n_laps
    c = result.classification
    failed = result.integrity_failures
    out: dict[str, dict[str, np.ndarray]] = {
        "simulations": {
            "sim": np.array([sim], dtype=np.int32),
            "result_hash": np.array([result_hash(result)], dtype=object),
            "integrity_failed": np.array([len(failed)], dtype=np.int16),
            "failed_checks": np.array(["; ".join(f"{o.check}: {o.message}" for o in failed)], dtype=object),
        },
        "classification": {
            "sim": np.full(n, sim, dtype=np.int32),
            "car_index": np.arange(n, dtype=np.int16),
            "position": c.position.astype(np.float64),
            "classified": c.classified.astype(bool),
            "finish_status": np.array(c.finish_status, dtype=object),
            "laps_completed": c.laps_completed.astype(np.int16),
            "total_time_s": c.total_time_s.astype(np.float64),
            "time_penalties_s": c.time_penalties_s.astype(np.float64),
            "points": c.points.astype(np.float64),
        },
    }
    if not detail:
        return out

    lt = result.laps
    car, lap = np.nonzero(lt.completed)
    comp_names = np.array(result.compounds, dtype=object)
    out["laps"] = {
        "sim": np.full(car.size, sim, dtype=np.int32),
        "car_index": car.astype(np.int16),
        "lap": (lap + 1).astype(np.int16),
        "lap_time_s": lt.lap_time_s[car, lap],
        "s1_s": lt.sector_time_s[car, lap, 0],
        "s2_s": lt.sector_time_s[car, lap, 1],
        "s3_s": lt.sector_time_s[car, lap, 2],
        "cumulative_time_s": lt.cumulative_time_s[car, lap],
        "position": lt.position[car, lap].astype(np.int16),
        "gap_to_leader_s": lt.gap_to_leader_s[car, lap],
        "compound": comp_names[lt.compound[car, lap].astype(np.int64)],
        "tyre_age_laps": lt.tyre_age_laps[car, lap].astype(np.int16),
        "fuel_kg": lt.fuel_kg[car, lap],
        "pit_in": lt.pit_in[car, lap],
        "pit_out": lt.pit_out[car, lap],
        "in_traffic": lt.in_traffic[car, lap],
        "soc_mj": lt.soc_mj[car, lap],                 # NaN (stored as missing) when energy is not modelled
        "energy_mode": lt.energy_mode[car, lap].astype(np.int16),
        "overtake": lt.overtake[car, lap],
    }

    stint_rows = {k: [] for k in ("car_index", "stint_number", "compound", "lap_start", "lap_end", "laps",
                                  "tyre_age_at_start_laps")}
    pit_rows = {k: [] for k in ("car_index", "lap", "race_time_s", "compound_before", "compound_after",
                                "lane_loss_s", "stationary_s")}
    for i in range(n):
        done = int(c.laps_completed[i])
        start = 0
        stint = 1
        for l in range(done):
            last = l == done - 1
            if lt.pit_in[i, l] or last:
                stint_rows["car_index"].append(i)
                stint_rows["stint_number"].append(stint)
                stint_rows["compound"].append(result.compounds[int(lt.compound[i, start])])
                stint_rows["lap_start"].append(start + 1)
                stint_rows["lap_end"].append(l + 1)
                stint_rows["laps"].append(l - start + 1)
                stint_rows["tyre_age_at_start_laps"].append(int(lt.tyre_age_laps[i, start]))
                stint += 1
                start = l + 1
            if lt.pit_in[i, l]:
                pit_rows["car_index"].append(i)
                pit_rows["lap"].append(l + 1)
                pit_rows["race_time_s"].append(float(lt.cumulative_time_s[i, l]))
                pit_rows["compound_before"].append(result.compounds[int(lt.compound[i, l])])
                after = lt.compound[i, l + 1] if l + 1 < done else np.nan
                pit_rows["compound_after"].append(result.compounds[int(after)] if not np.isnan(after) else None)
                pit_rows["lane_loss_s"].append(float(result.attribution["pit_lane"][i, l]))
                pit_rows["stationary_s"].append(float(result.attribution["pit_stationary"][i, l]))
    out["stints"] = _rows(stint_rows, sim, {"car_index": np.int16, "stint_number": np.int16, "compound": object,
                                            "lap_start": np.int16, "lap_end": np.int16, "laps": np.int16,
                                            "tyre_age_at_start_laps": np.int16})
    out["pit_stops"] = _rows(pit_rows, sim, {"car_index": np.int16, "lap": np.int16, "race_time_s": np.float64,
                                             "compound_before": object, "compound_after": object,
                                             "lane_loss_s": np.float64, "stationary_s": np.float64})

    ev = result.events
    out["events"] = {
        "sim": np.full(len(ev), sim, dtype=np.int32),
        "sequence": np.arange(len(ev), dtype=np.int32),
        "lap": np.array([e.lap for e in ev], dtype=np.int16),
        "race_time_s": np.array([e.race_time_s for e in ev], dtype=np.float64),
        "kind": np.array([e.kind for e in ev], dtype=object),
        # None (missing) for race-level events; stored as a nullable integer, never as -1 or 0
        "car_index": np.array([e.car_index for e in ev], dtype=object),
        "other_car_index": np.array([e.other_car_index for e in ev], dtype=object),
        "detail": np.array([e.detail for e in ev], dtype=object),
    }

    cars = [i for i in attribution_cars]
    mask = lt.completed[cars] if cars else np.zeros((0, laps), dtype=bool)
    a_car, a_lap = np.nonzero(mask)
    a_car_index = np.array(cars, dtype=np.int16)[a_car] if cars else np.zeros(0, dtype=np.int16)
    attribution = {
        "sim": np.full(a_car.size, sim, dtype=np.int32),
        "car_index": a_car_index,
        "lap": (a_lap + 1).astype(np.int16),
    }
    for name in ATTRIBUTION_COMPONENTS:
        attribution[name] = result.attribution[name][a_car_index.astype(np.int64), a_lap]
    out["attribution"] = attribution
    return out


def _rows(rows: dict[str, list], sim: int, dtypes: dict[str, type]) -> dict[str, np.ndarray]:
    """Lists -> arrays with a fixed dtype per column, so tables from different races always join cleanly."""
    size = len(next(iter(rows.values())))
    cols = {"sim": np.full(size, sim, dtype=np.int32)}
    for key, values in rows.items():
        cols[key] = np.array(values, dtype=dtypes[key])
    return cols


def concat_columns(parts: list[dict[str, dict[str, np.ndarray]]]) -> dict[str, dict[str, np.ndarray]]:
    """Join the per-simulation columns of many races, table by table, in the order given."""
    out: dict[str, dict[str, np.ndarray]] = {}
    if not parts:
        return out
    for table in parts[0]:
        cols = parts[0][table].keys()
        out[table] = {col: np.concatenate([p[table][col] for p in parts]) for col in cols}
    return out
