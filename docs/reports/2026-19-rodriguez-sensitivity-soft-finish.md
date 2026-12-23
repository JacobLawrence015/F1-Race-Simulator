<!-- Written by: uv run f1sim sensitivity --event 2026-19-rodriguez --strategy templates/strategies/soft_finish.yaml -n 500 --seed 20261223 (Stage 8a, D-063). The number of workers does not change it. -->

# Which estimates matter: Mexico City Grand Prix

- **Event:** Mexico City Grand Prix (`2026-19-rodriguez`), official grid
- **Data snapshot:** `2026@20261112T160030Z-6be25813`
- **Race:** the race strategies are scored in: model v7b (lap-time tyre costs), rivals draw their plans and run the contingency rules (D-057); engine stage5d-weather
- **Regulations in force:** Section A Issue 03, Section B Issue 09, Section C Issue 21, Section F Issue 11
- **Scenario:** normal: the model as estimated, with no change (normal.yaml, sha256 3269616f65b5)
- **Parameters:** 163, of which 87% are estimated or assumed (18 measured, 103 estimated, 38 assumed, 4 user override)
- **Simulations:** 500 per setting, master seed 20261223; every setting has the same random numbers

**The outcome:** points soft-finish gains over the model's plan (LEC and HAM), +0.46 [−0.29, +1.22] as estimated.

Each parameter is moved down and up by one step and the same races are run again. A step is one standard deviation (sd) where the data give one. The others are judgements from `config/sensitivity.yaml`, so compare their sizes with care. A row for "the other" teams or drivers moves all of them the same way at once, which is more than their separate errors would do. Intervals cover the number of simulations.

**20 of 65 matter:** a change of more than twice its standard error. With 59 that change anything, two tries each, about 5 would pass by chance alone, so trust the large ones.

## The 15 largest

| Parameter | Status | Value | Step | Change if lower | Change if higher | Matters |
|---|---|---|---|---|---|---|
| `overtake.p_max` | assumed | 0.55 | 50% (judged) | −3.17 [−3.74, −2.60] | +0.98 [+0.58, +1.38] | yes |
| `tyre.HARD.deg_coefs` | estimated | (0.05444) | 20% (judged) | −2.82 [−3.20, −2.44] | +2.18 [+1.83, +2.53] | yes |
| `tyre.MEDIUM.deg_coefs` | estimated | (0.04419) | 20% (judged) | +1.22 [+0.92, +1.52] | −1.41 [−1.71, −1.11] | yes |
| `tyre.SOFT.offset_s` | estimated | -0.0779 | 0.2 s (judged) | +1.01 [+0.72, +1.30] | −1.37 [−1.66, −1.08] | yes |
| `incident.sc_ratio` | estimated | 1.388 | 0.1 ratio (judged) | +0.97 [+0.62, +1.32] | −1.34 [−1.71, −0.98] | yes |
| `tyre.deg_multiplier.ferrari` | assumed | 1 | 20% (judged) | −1.05 [−1.47, −0.62] | +1.20 [+0.77, +1.63] | yes |
| `tyre.deg_multiplier: the other 10 teams` | assumed | 1 | 20% (judged) | +0.60 [+0.20, +1.01] | −0.89 [−1.25, −0.52] | yes |
| `tyre.MEDIUM.offset_s` | estimated | -0.0445 | 0.2 s (judged) | +0.80 [+0.50, +1.09] | −0.87 [−1.15, −0.59] | yes |
| `tyre.SOFT.deg_coefs` | estimated | (0.02984) | 20% (judged) | +0.55 [+0.33, +0.76] | −0.77 [−1.02, −0.52] | yes |
| `pace.car_offset_s.ferrari` | estimated | -0.9604 | one sd, 0.311 s | −0.65 [−1.17, −0.13] | +0.53 [+0.02, +1.03] | yes |
| `incident.sc_catchup_ratio` | assumed | 1.2 | 0.05 ratio (judged) | −0.51 [−0.73, −0.28] | +0.54 [+0.33, +0.76] | yes |
| `policy.late_laps_left` | assumed | 15 | 50% (judged) | +0.54 [+0.27, +0.82] | +0.22 [−0.01, +0.46] | yes |
| `incident.pit_bypass_s` | assumed | 25 | 50% (judged) | +0.48 [+0.22, +0.74] | −0.54 [−0.81, −0.28] | yes |
| `incident.hazard_per_lap: the other 10 teams` | estimated | various | one sd each | +0.42 [−0.01, +0.84] | −0.48 [−0.96, −0.01] | yes |
| `pace.car_offset_s.mercedes` | estimated | -0.9567 | one sd, 0.311 s | +0.10 [−0.31, +0.50] | −0.43 [−0.81, −0.05] | yes |

## The rest

The largest change among the other 44 is 0.41 points; 5 of them pass the test above: `overtake.pass_bonus` 0.41, `incident.p_given_retirement.VSC` 0.39, `pace.driver_offset_s: the other 20 drivers` 0.38, `incident.sc_queue_gap_s` 0.30, `incident.p_given_retirement.SC` 0.29, `pace.driver_offset_s.leclerc` 0.29, `traffic.min_gap_s` 0.21, `incident.p_given_retirement.RED` 0.20, `incident.vsc_laps` 0.20, `pace.lap_noise_sd_s: the other 20 drivers` 0.20, `pace.car_offset_s.rb` 0.19, `pace.car_offset_s.haas` 0.17, `incident.rate_per_race.VSC` 0.16, `incident.sc_laps` 0.16, `pace.car_offset_s.alpine` 0.15, `incident.rate_per_race.RED` 0.14, `pace.car_offset_s.audi` 0.14, `pace.lap_noise_sd_s.hamilton` 0.11, `pace.car_offset_s.mclaren` 0.10, `pit.lane_loss_s` 0.09, `incident.rate_per_race.SC` 0.08, `pace.driver_offset_s.hamilton` 0.08, `policy.late_min_age` 0.08, `pace.car_offset_s.aston_martin` 0.08, `policy.vsc_window_laps` 0.08, `pit.queue_buffer_s` 0.07, `overtake.steepness_per_s` 0.06, `pace.car_offset_s.williams` 0.06, `incident.vsc_ratio` 0.05, `pace.car_offset_s.cadillac` 0.05, `policy.sc_min_stint_laps` 0.05, `pit.stationary_s: the other 10 teams` 0.05, `pace.lap_noise_sd_s.leclerc` 0.04, `overtake.threshold_s` 0.03, `incident.restart_gap_s` 0.03, `start.grid_slot_gap_s` 0.03, `incident.hazard_per_lap.ferrari` 0.02, `pace.reference_lap_s` 0.02, `incident.dns_prob` 0.02, `policy.min_stint_laps` 0.02, `fuel.time_per_kg_s` 0.02, `pace.car_offset_s.red_bull` 0.02, `pit.stationary_s.ferrari` 0.01, `incident.lap1_hazard` 0.00.

## No change to the gain in any race

`energy.attack_mj_per_lap`, `energy.attack_time_s`, `energy.save_mj_per_lap`, `energy.save_time_s`, `energy.start_soc_mj`, `overtake.detection_gap_s`. They are not used in this race, or they change both plans alike.

## Not moved

- `fuel.burn_kg_per_lap`, `fuel.start_mass_kg`: only its product with the time per kg matters, and that moves with fuel.time_per_kg_s.
- `policy.late_compound`, `policy.red_flag_change`: not a number.
- `reg.recharge_floor_qualifying`: a rule, not an estimate of performance.
- `strategy.menu`, `strategy.menu_weight`: a plan, not an estimate.
- `tyre.HARD.deg_form`, `tyre.MEDIUM.deg_form`, `tyre.SOFT.deg_form`: a choice of curve, not a number.
- `tyre.HARD.offset_s`: the zero the other compounds are measured from.

![The change in what the soft finish gains when one estimate moves](2026-19-rodriguez-sensitivity-soft-finish.png)
