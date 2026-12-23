"""Integrity checks run after every simulated race (CONTRACTS.md 5.3).

Each check returns a CheckOutcome: `passed`, `failed` (with the first problem found) or `not_applicable`
(the quantity is not modelled yet). Tests turn a failure into IntegrityError; normal runs count them.
"""
from __future__ import annotations

import math

import numpy as np

from f1sim.errors import IntegrityError
from f1sim.models.race import (
    ATTRIBUTION_COMPONENTS, DNS, DSQ, RED_FLAG, RETIRED, SAFETY_CAR, VSC, CheckOutcome, RaceConfig, RaceResult,
)


def _stopped(res: RaceResult, i: int) -> bool:
    """Retired or did not start: such a car may complete fewer laps than the flag implies (Stage 5a)."""
    return res.classification.finish_status[i] in (RETIRED, DNS)

TIME_TOL_S = 1e-6      # accumulated float error over a race is ~1e-10 s; anything above this is a defect
SUM_TOL_S = 1e-9


def _ok(name: str) -> CheckOutcome:
    return CheckOutcome(name, "passed")


def _fail(name: str, message: str) -> CheckOutcome:
    return CheckOutcome(name, "failed", message)


def _positions_unique(cfg: RaceConfig, res: RaceResult) -> CheckOutcome:
    name = "1_positions_unique"
    c = res.classification
    pos = c.position[c.classified]
    k = int(c.classified.sum())
    if np.any(np.isnan(pos)) or sorted(pos.astype(int).tolist()) != list(range(1, k + 1)):
        return _fail(name, f"classified positions are not 1..{k}: {sorted(pos.tolist())}")
    if not np.all(np.isnan(c.position[~c.classified])):
        return _fail(name, "an unclassified car has a position")
    return _ok(name)


def _order_consistent(cfg: RaceConfig, res: RaceResult) -> CheckOutcome:
    name = "2_order_consistent"
    c = res.classification
    cars = np.flatnonzero(c.classified)
    by_pos = cars[np.argsort(c.position[cars])]
    total = c.total_time_s + c.time_penalties_s
    for a, b in zip(by_pos[:-1], by_pos[1:]):
        la, lb = c.laps_completed[a], c.laps_completed[b]
        if la < lb or (la == lb and total[a] > total[b]):
            return _fail(name, f"{res.car_ids[a]} is classified ahead of {res.car_ids[b]} with fewer laps or more time")
    return _ok(name)


def _lap_counts(cfg: RaceConfig, res: RaceResult) -> CheckOutcome:
    name = "3_lap_counts"
    lt, c = res.laps, res.classification
    for i in range(cfg.cars.n):
        done = int(c.laps_completed[i])
        row = lt.completed[i]
        if (done < 1 and not _stopped(res, i)) or not row[:done].all() or row[done:].any():
            return _fail(name, f"{res.car_ids[i]}: completed laps are not 1..{done} without gaps")
        if c.finish_status[i] == DNS and done != 0:
            return _fail(name, f"{res.car_ids[i]}: did not start but completed {done} laps")
        if not np.all(np.isfinite(lt.lap_time_s[i, :done])) or not np.all(np.isnan(lt.lap_time_s[i, done:])):
            return _fail(name, f"{res.car_ids[i]}: a lap time is missing inside, or present after, the completed laps")
    for lap in range(cfg.n_laps):
        pos = lt.position[lt.completed[:, lap], lap]
        if sorted(pos.astype(int).tolist()) != list(range(1, len(pos) + 1)):
            return _fail(name, f"lap {lap + 1}: positions at the line are not 1..{len(pos)}")
    return _ok(name)


def _lapped_cars(cfg: RaceConfig, res: RaceResult) -> CheckOutcome:
    name = "4_lapped_cars"
    lt, c = res.laps, res.classification
    laps = cfg.n_laps
    if all(_stopped(res, i) for i in range(cfg.cars.n)):
        return CheckOutcome(name, "not_applicable", "every car stopped: there is no chequered flag")
    if int(c.laps_completed.max()) != laps:
        return _fail(name, f"the leader completed {int(c.laps_completed.max())} laps, not {laps}")
    flag = float(np.nanmin(lt.cumulative_time_s[:, laps - 1]))
    for i in range(cfg.cars.n):
        done = int(c.laps_completed[i])
        if _stopped(res, i):
            if done and lt.cumulative_time_s[i, done - 1] > flag + TIME_TOL_S and done < laps:
                return _fail(name, f"{res.car_ids[i]} retired after the chequered flag yet completed only {done} laps")
            continue
        last = lt.cumulative_time_s[i, done - 1]
        started_last = cfg.cars.start_offset_s[i] if done == 1 else lt.cumulative_time_s[i, done - 2]
        if last < flag - TIME_TOL_S:
            return _fail(name, f"{res.car_ids[i]} stopped after lap {done} before the chequered flag")
        if started_last >= flag:
            return _fail(name, f"{res.car_ids[i]} started lap {done} after the chequered flag")
    return _ok(name)


def _cumulative_time(cfg: RaceConfig, res: RaceResult) -> CheckOutcome:
    name = "5_cumulative_time"
    lt = res.laps
    for i in range(cfg.cars.n):
        done = int(res.classification.laps_completed[i])
        if done == 0:
            if not np.isnan(res.classification.total_time_s[i]):
                return _fail(name, f"{res.car_ids[i]}: no lap completed but a total time is set")
            continue
        expected = cfg.cars.start_offset_s[i] + np.cumsum(lt.lap_time_s[i, :done])
        err = np.max(np.abs(expected - lt.cumulative_time_s[i, :done]))
        if err > TIME_TOL_S:
            return _fail(name, f"{res.car_ids[i]}: cumulative time differs from the sum of lap times by {err:.3g} s")
        if abs(lt.cumulative_time_s[i, done - 1] - res.classification.total_time_s[i]) > TIME_TOL_S:
            return _fail(name, f"{res.car_ids[i]}: total time differs from its last crossing")
    return _ok(name)


def _lap_time_sums(cfg: RaceConfig, res: RaceResult) -> CheckOutcome:
    name = "6_lap_time_sums"
    lt = res.laps
    mask = lt.completed
    sector_err = np.abs(lt.sector_time_s.sum(axis=2) - lt.lap_time_s)[mask]
    if sector_err.size and sector_err.max() > SUM_TOL_S:
        return _fail(name, f"sector times differ from the lap time by up to {sector_err.max():.3g} s")
    if set(res.attribution) != set(ATTRIBUTION_COMPONENTS):
        return _fail(name, f"attribution components are {sorted(res.attribution)}")
    total = sum(res.attribution[c] for c in ATTRIBUTION_COMPONENTS)
    comp_err = np.abs(total - lt.lap_time_s)[mask]
    if comp_err.size and comp_err.max() > SUM_TOL_S:
        return _fail(name, f"attribution components differ from the lap time by up to {comp_err.max():.3g} s")
    if np.any(res.attribution["traffic"][mask] < -SUM_TOL_S):
        return _fail(name, "a car gained time from traffic")
    return _ok(name)


def _tyre_age(cfg: RaceConfig, res: RaceResult) -> CheckOutcome:
    name = "7_tyre_age"
    lt = res.laps
    track = res.track_status
    for i, plan in enumerate(cfg.plans):
        done = int(res.classification.laps_completed[i])
        if done == 0:
            continue
        pol = cfg.policy_of(i)                      # the car's own policy (Stage 6a), else the race's
        age, comp, pit = (x[i, :done].tolist() for x in (lt.tyre_age_laps, lt.compound, lt.pit_in))      # plain values: faster one by one
        wx = cfg.weather
        weather_start = (wx is not None and age[0] == 0 and wx.family[int(comp[0])] != wx.family[plan.start_compound])
        if (age[0] != plan.start_tyre_age_laps or comp[0] != plan.start_compound) and not weather_start:
            return _fail(name, f"{res.car_ids[i]}: lap 1 tyre does not match the plan")
        fitted = dict(plan.stops)
        # with a policy a stop may come at another lap, or be the late stop (D-053); with weather, any compound (D-055)
        allowed = {c for _, c in plan.stops} | ({pol.late_compound} if pol is not None and pol.late_compound >= 0 else set())
        if wx is not None:
            allowed |= set(range(len(cfg.tyres.compounds)))
        for lap in range(1, done):
            red_change = ((wx is not None or (pol is not None and pol.red_flag_change)) and track is not None
                          and int(track[lap - 1]) == RED_FLAG and not pit[lap - 1])
            if pit[lap - 1]:
                right = comp[lap] == fitted.get(lap) if pol is None and wx is None else comp[lap] in allowed
                if age[lap] != 0 or not right:
                    return _fail(name, f"{res.car_ids[i]}: tyre not reset correctly after the stop on lap {lap}")
            elif red_change and (age[lap] == 0 or comp[lap] != comp[lap - 1]):
                if age[lap] != 0 or (comp[lap] != comp[lap - 1] and comp[lap] not in allowed):
                    return _fail(name, f"{res.car_ids[i]}: tyre not changed correctly under the red flag on lap {lap}")
            elif age[lap] != age[lap - 1] + 1 or comp[lap] != comp[lap - 1]:
                return _fail(name, f"{res.car_ids[i]}: tyre age or compound changed without a stop on lap {lap + 1}")
    return _ok(name)


def _fuel_energy(cfg: RaceConfig, res: RaceResult) -> CheckOutcome:
    """Fuel never rises or goes negative. With energy modelled: state of charge stays in its window, it moves by
    exactly the mode run each lap, and Recharge never exceeds the limit (plus the Overtake allowance)."""
    name = "8_fuel_energy"
    lt = res.laps
    en = cfg.energy
    tol = 1e-9
    for i in range(cfg.cars.n):
        done = int(res.classification.laps_completed[i])
        fuel = lt.fuel_kg[i, :done]
        if np.any(np.diff(fuel) > 0) or np.any(fuel < 0):
            return _fail(name, f"{res.car_ids[i]}: fuel rose or went negative")
        if en is None:
            continue
        soc, rec, mode = lt.soc_mj[i, :done], lt.recharge_mj[i, :done], lt.energy_mode[i, :done].astype(int)
        if np.any(soc < -tol) or np.any(soc > en.soc_window_mj + tol):
            return _fail(name, f"{res.car_ids[i]}: state of charge left its window")
        allowed = en.recharge_limit_mj + np.where(lt.overtake[i, :done], en.overtake_extra_mj, 0.0)
        if np.any(rec > allowed + tol):
            return _fail(name, f"{res.car_ids[i]}: Recharge exceeded the limit on a lap")
        expected = soc[:-1] + en.mode_delta_mj[i, mode[:-1] + 1]
        if done > 1 and np.max(np.abs(expected - soc[1:])) > tol:
            return _fail(name, f"{res.car_ids[i]}: state of charge did not follow the energy modes")
        if abs(float(lt.soc_mj[i, 0]) - float(en.start_soc_mj[i])) > tol:
            return _fail(name, f"{res.car_ids[i]}: state of charge did not start at its configured value")
    if en is None:
        return CheckOutcome(name, "passed", "fuel checked; energy is not modelled in this race")
    return _ok(name)


def _tyre_rule(cfg: RaceConfig, res: RaceResult) -> CheckOutcome:
    name = "9_tyre_rule"
    c, lt = res.classification, res.laps
    breach = {e.car_index for e in res.events if e.kind == "TYRE_RULE_BREACH"}
    for i in range(cfg.cars.n):
        if _stopped(res, i):
            continue                      # the two-specification rule (TYR-05) binds cars that run to the flag
        done = int(c.laps_completed[i])
        ran = {int(x) for x in lt.compound[i, :done]}
        used = {x for x in ran if cfg.tyres.is_dry[x]}
        wet_tyres = any(not cfg.tyres.is_dry[x] for x in ran)    # B6.3.6: the rule does not bind such a car
        satisfied = wet_tyres or len(used) >= cfg.rules.dry_specs_required
        if c.classified[i] and not satisfied:
            return _fail(name, f"{res.car_ids[i]} is classified but used {len(used)} dry specification(s)")
        if not satisfied and (i not in breach or c.finish_status[i] != DSQ):
            return _fail(name, f"{res.car_ids[i]} broke the tyre rule without a TYRE_RULE_BREACH and DSQ")
    return _ok(name)


def _points_sum(cfg: RaceConfig, res: RaceResult) -> CheckOutcome:
    name = "10_points_sum"
    k = int(res.classification.classified.sum())
    expected = sum(cfg.rules.points[: min(k, len(cfg.rules.points))])
    got = float(res.classification.points.sum())
    if not math.isclose(got, expected, abs_tol=1e-9):
        return _fail(name, f"points sum to {got}, the table gives {expected}")
    return _ok(name)


def _neutralised_order(cfg: RaceConfig, res: RaceResult) -> CheckOutcome:
    """Under a Safety Car or VSC nobody passes: among cars that neither pitted nor stopped across two laps,
    the order at the line on a neutralised lap is the order on the lap before."""
    name = "11_neutralised_order"
    track = res.track_status
    if track is None:
        return CheckOutcome(name, "not_applicable", "neutralisations are not modelled in this race")
    lt = res.laps
    for lap in range(1, cfg.n_laps):
        if int(track[lap]) not in (SAFETY_CAR, VSC):
            continue
        cars = np.flatnonzero(lt.completed[:, lap] & lt.completed[:, lap - 1] & ~lt.pit_in[:, lap]
                              & ~lt.pit_in[:, lap - 1] & ~lt.pit_out[:, lap - 1])
        before = cars[np.argsort(lt.cumulative_time_s[cars, lap - 1], kind="stable")]
        after = cars[np.argsort(lt.cumulative_time_s[cars, lap], kind="stable")]
        if not np.array_equal(before, after):
            return _fail(name, f"lap {lap + 1}: the order changed under a neutralisation")
    return _ok(name)


CHECKS = (
    _positions_unique, _order_consistent, _lap_counts, _lapped_cars, _cumulative_time,
    _lap_time_sums, _tyre_age, _fuel_energy, _tyre_rule, _points_sum, _neutralised_order,
)


def check_integrity(config: RaceConfig, result: RaceResult) -> tuple[CheckOutcome, ...]:
    outcomes = []
    for check in CHECKS:
        try:
            outcomes.append(check(config, result))
        except Exception as exc:  # a crash inside a check is itself a failed check, never a pass
            outcomes.append(_fail(check.__name__.lstrip("_"), f"check raised {type(exc).__name__}: {exc}"))
    return tuple(outcomes)


def raise_on_failure(result: RaceResult) -> None:
    """Raise IntegrityError listing every failed check (used by tests and `--strict-integrity`)."""
    failures = result.integrity_failures
    if failures:
        lines = "; ".join(f"{o.check}: {o.message}" for o in failures)
        raise IntegrityError(f"simulation {result.simulation_index} failed integrity checks: {lines}")
