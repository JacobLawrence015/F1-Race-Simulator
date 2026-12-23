<!-- Written by: uv run f1sim sensitivity --event 2026-19-rodriguez -n 1000 --seed 20261223 (Stage 8a, D-063). The number of workers does not change it. -->

# Which estimates matter: Mexico City Grand Prix

- **Event:** Mexico City Grand Prix (`2026-19-rodriguez`), official grid
- **Data snapshot:** `2026@20261112T160030Z-6be25813`
- **Race:** model v7b (the current model); engine stage5d-weather
- **Regulations in force:** Section A Issue 03, Section B Issue 09, Section C Issue 21, Section F Issue 11
- **Scenario:** normal: the model as estimated, with no change (normal.yaml, sha256 3269616f65b5)
- **Parameters:** 149, of which 88% are estimated or assumed (18 measured, 101 estimated, 30 assumed)
- **Simulations:** 1,000 per setting, master seed 20261223; every setting has the same random numbers

**The outcome:** expected team points (LEC and HAM), 27.04 [26.32, 27.77] as estimated.

Each parameter is moved down and up by one step and the same races are run again. A step is one standard deviation (sd) where the data give one. The others are judgements from `config/sensitivity.yaml`, so compare their sizes with care. A row for "the other" teams or drivers moves all of them the same way at once, which is more than their separate errors would do. Intervals cover the number of simulations.

**27 of 59 matter:** a change of more than twice its standard error. With 43 that change anything, two tries each, about 4 would pass by chance alone, so trust the large ones.

## The 15 largest

| Parameter | Status | Value | Step | Change if lower | Change if higher | Places if lower | if higher | Matters |
|---|---|---|---|---|---|---|---|---|
| `pace.car_offset_s.ferrari` | estimated | -0.9604 | one sd, 0.311 s | +4.43 [+4.12, +4.73] | −5.96 [−6.29, −5.64] | −0.69 | +1.06 | yes |
| `tyre.deg_multiplier.ferrari` | assumed | 1 | 20% (judged) | +3.07 [+2.83, +3.31] | −4.16 [−4.43, −3.88] | −0.48 | +0.71 | yes |
| `tyre.deg_multiplier: the other 10 teams` | assumed | 1 | 20% (judged) | −4.16 [−4.43, −3.88] | +3.07 [+2.83, +3.31] | +0.71 | −0.48 | yes |
| `pace.driver_offset_s: the other 20 drivers` | estimated | various | one sd each | −3.62 [−3.87, −3.36] | +2.80 [+2.56, +3.03] | +0.62 | −0.45 | yes |
| `pace.car_offset_s.mercedes` | estimated | -0.9567 | one sd, 0.311 s | −2.32 [−2.55, −2.08] | +1.88 [+1.67, +2.09] | +0.30 | −0.27 | yes |
| `pace.driver_offset_s.hamilton` | estimated | -0.0582 | one sd, 0.184 s | +1.37 [+1.20, +1.54] | −1.74 [−1.92, −1.55] | −0.19 | +0.28 | yes |
| `pace.car_offset_s.red_bull` | estimated | -0.6041 | one sd, 0.311 s | −1.71 [−1.90, −1.52] | +1.02 [+0.87, +1.17] | +0.26 | −0.17 | yes |
| `pace.driver_offset_s.leclerc` | estimated | 0.0721 | one sd, 0.184 s | +1.41 [+1.25, +1.58] | −1.65 [−1.82, −1.47] | −0.24 | +0.33 | yes |
| `incident.hazard_per_lap.ferrari` | estimated | 0.002153 | one sd, 0.000952 probability | +1.46 [+1.16, +1.75] | −1.46 [−1.75, −1.16] | −0.92 | +0.90 | yes |
| `pace.car_offset_s.mclaren` | estimated | -0.2132 | one sd, 0.311 s | −0.99 [−1.13, −0.85] | +0.57 [+0.45, +0.70] | +0.17 | −0.10 | yes |
| `overtake.p_max` | assumed | 0.55 | 50% (judged) | +0.84 [+0.66, +1.02] | −0.47 [−0.62, −0.32] | −0.15 | +0.09 | yes |
| `pace.car_offset_s.audi` | estimated | 0.0149 | one sd, 0.384 s | −0.63 [−0.76, −0.51] | +0.23 [+0.14, +0.32] | +0.12 | −0.04 | yes |
| `pace.car_offset_s.rb` | estimated | -0.223 | one sd, 0.311 s | −0.60 [−0.72, −0.48] | +0.18 [+0.10, +0.26] | +0.13 | −0.04 | yes |
| `incident.hazard_per_lap: the other 10 teams` | estimated | various | one sd each | −0.54 [−0.66, −0.41] | +0.46 [+0.33, +0.60] | +0.12 | −0.10 | yes |
| `pace.car_offset_s.alpine` | estimated | -0.0176 | one sd, 0.311 s | −0.38 [−0.47, −0.29] | +0.24 [+0.16, +0.33] | +0.09 | −0.05 | yes |

Places: the change in the two cars' average place, a car not classified counting as last. Above 0 is worse.

## The rest

The largest change among the other 28 is 0.20 points; 12 of them pass the test above: `overtake.pass_bonus` 0.20, `pace.lap_noise_sd_s: the other 20 drivers` 0.18, `incident.sc_queue_gap_s` 0.18, `overtake.steepness_per_s` 0.17, `pit.stationary_s.ferrari` 0.14, `pit.stationary_s: the other 10 teams` 0.14, `overtake.threshold_s` 0.14, `pace.lap_noise_sd_s.hamilton` 0.12, `traffic.min_gap_s` 0.09, `incident.rate_per_race.VSC` 0.07, `incident.dns_prob` 0.06, `pace.lap_noise_sd_s.leclerc` 0.05, `pace.car_offset_s.haas` 0.04, `incident.p_given_retirement.VSC` 0.04, `incident.sc_laps` 0.04, `incident.sc_ratio` 0.04, `pace.car_offset_s.williams` 0.04, `incident.p_given_retirement.SC` 0.04, `incident.rate_per_race.SC` 0.03, `incident.vsc_laps` 0.03, `incident.lap1_hazard` 0.02, `incident.rate_per_race.RED` 0.02, `start.grid_slot_gap_s` 0.02, `incident.p_given_retirement.RED` 0.01, `incident.sc_catchup_ratio` 0.01, `incident.restart_gap_s` 0.01, `pace.car_offset_s.cadillac` 0.01, `pace.car_offset_s.aston_martin` 0.00.

## No change to the points in any race

`energy.attack_mj_per_lap`, `energy.attack_time_s`, `energy.save_mj_per_lap`, `energy.save_time_s`, `energy.start_soc_mj`, `fuel.time_per_kg_s`, `incident.pit_bypass_s`, `incident.vsc_ratio`, `overtake.detection_gap_s`, `pace.reference_lap_s`, `pit.lane_loss_s`, `tyre.HARD.deg_coefs`, `tyre.MEDIUM.deg_coefs`, `tyre.MEDIUM.offset_s`, `tyre.SOFT.deg_coefs`, `tyre.SOFT.offset_s`. They are not used in this race, or they change nothing that decides these cars' points. Where every car runs the same plan, tyre wear and pit loss cost them all the same; `--strategy` shows what they do to a plan's gain.

## Not moved

- `fuel.burn_kg_per_lap`, `fuel.start_mass_kg`: only its product with the time per kg matters, and that moves with fuel.time_per_kg_s.
- `reg.recharge_floor_qualifying`: a rule, not an estimate of performance.
- `tyre.HARD.deg_form`, `tyre.MEDIUM.deg_form`, `tyre.SOFT.deg_form`: a choice of curve, not a number.
- `tyre.HARD.offset_s`: the zero the other compounds are measured from.

![The change in Ferrari points when one estimate moves](2026-19-rodriguez-sensitivity.png)
