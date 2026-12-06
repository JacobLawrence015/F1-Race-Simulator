<!-- Written by: uv run f1sim compare templates/strategies/one_stop_early.yaml templates/strategies/two_stop.yaml templates/strategies/soft_finish.yaml --event 2026-19-rodriguez -n 1000 --seed 20261118 (Stage 6a, D-056). The same with --workers 2 gives the same numbers. -->

# Strategy comparison: Mexico City Grand Prix (2026-19-rodriguez, 71 laps)

- **Data:** snapshot 2026@20261112T160030Z-6be25813, the race-start view (only what was known before the start)
- **Model:** v5b (the current model), engine stage5d-weather; the other cars run the model's plan
- **Tyre costs:** the engine's lap-time tyre values (R-27: the plans teams chose imply higher wear on softer compounds and a value per stop of track position)
- **Run time:** inputs 36.9 s, simulations 10.7 s (4 worker(s))
- **Simulations:** 1000 per strategy, master seed 20261118, the same random numbers for every strategy (common random numbers); intervals at 95%

**Strategies** (the first is the reference):
- **model plan:** the model's common plan
- **one-stop-early:** one-stop-early (templates/strategies/one_stop_early.yaml, sha256 b239bb36c764)
- **two-stop:** two-stop (templates/strategies/two_stop.yaml, sha256 5a2faa026730)
- **soft-finish:** soft-finish (templates/strategies/soft_finish.yaml, sha256 0e3e9ba90547)

## ferrari:leclerc

| Objective | model plan | one-stop-early | two-stop | soft-finish |
|---|---|---|---|---|
| P(win) | 13.2% [11.1, 15.3] | 8.2% [6.5, 9.9] | 15.1% [12.9, 17.3] | 20.8% [18.3, 23.3] |
| P(podium) | 46.1% [43.0, 49.2] | 32.2% [29.3, 35.1] | 44.5% [41.4, 47.6] | 55.4% [52.3, 58.5] |
| P(points) | 83.9% [81.6, 86.2] | 81.6% [79.2, 84.0] | 83.8% [81.5, 86.1] | 84.2% [81.9, 86.5] |
| expected points | 12.04 [11.56, 12.53] | 9.89 [9.42, 10.35] | 12.02 [11.51, 12.52] | 13.62 [13.10, 14.14] |
| expected position (classified) | 3.97 [3.78, 4.16] | 4.99 [4.78, 5.20] | 4.04 [3.84, 4.23] | 3.39 [3.20, 3.57] |
| P(classified) | 86.0% [83.8, 88.2] | 86.0% [83.8, 88.2] | 86.0% [83.8, 88.2] | 86.0% [83.8, 88.2] |
| retirement risk | 15.5% [13.3, 17.7] | 15.5% [13.3, 17.7] | 15.5% [13.3, 17.7] | 15.5% [13.3, 17.7] |
| points, 10th percentile | 0.00 [0.00, 0.00] | 0.00 [0.00, 0.00] | 0.00 [0.00, 0.00] | 0.00 [0.00, 0.00] |
| points sd | 7.82 | 7.47 | 8.09 | 8.37 |

## ferrari:hamilton

| Objective | model plan | one-stop-early | two-stop | soft-finish |
|---|---|---|---|---|
| P(win) | 24.5% [21.8, 27.2] | 14.9% [12.7, 17.1] | 25.0% [22.3, 27.7] | 33.1% [30.2, 36.0] |
| P(podium) | 56.3% [53.2, 59.4] | 41.1% [38.0, 44.2] | 55.1% [52.0, 58.2] | 66.1% [63.2, 69.0] |
| P(points) | 83.8% [81.5, 86.1] | 82.6% [80.2, 85.0] | 83.3% [81.0, 85.6] | 83.6% [81.3, 85.9] |
| expected points | 14.00 [13.48, 14.53] | 11.67 [11.17, 12.18] | 13.85 [13.31, 14.39] | 15.46 [14.91, 16.01] |
| expected position (classified) | 3.14 [2.97, 3.30] | 4.09 [3.90, 4.28] | 3.26 [3.08, 3.44] | 2.67 [2.51, 2.83] |
| P(classified) | 85.0% [82.8, 87.2] | 85.0% [82.8, 87.2] | 85.0% [82.8, 87.2] | 85.0% [82.8, 87.2] |
| retirement risk | 16.2% [13.9, 18.5] | 16.2% [13.9, 18.5] | 16.2% [13.9, 18.5] | 16.2% [13.9, 18.5] |
| points, 10th percentile | 0.00 [0.00, 0.00] | 0.00 [0.00, 0.00] | 0.00 [0.00, 0.00] | 0.00 [0.00, 0.00] |
| points sd | 8.49 | 8.08 | 8.72 | 8.89 |

## Team (both cars)

| Objective | model plan | one-stop-early | two-stop | soft-finish |
|---|---|---|---|---|
| expected constructors' points | 26.04 [25.31, 26.77] | 21.56 [20.83, 22.29] | 25.87 [25.10, 26.63] | 29.08 [28.32, 29.84] |
| P(both classified) | 73.2% [70.5, 75.9] | 73.2% [70.5, 75.9] | 73.2% [70.5, 75.9] | 73.2% [70.5, 75.9] |
| points, 10th percentile | 10.90 [10.00, 12.00] | 6.00 [6.00, 8.00] | 10.00 [8.00, 10.47] | 12.00 [12.00, 14.00] |
| points sd | 11.78 | 11.82 | 12.36 | 12.23 |

## Against the reference (model plan), simulation by simulation

Strategy minus reference. **Bold**: the interval excludes 0, so the difference is distinguishable from zero. pp: percentage points.

| Strategy | team points | ferrari:leclerc points | ferrari:leclerc P(win) | ferrari:leclerc P(podium) | ferrari:hamilton points | ferrari:hamilton P(win) | ferrari:hamilton P(podium) | variance reduction (team points) |
|---|---|---|---|---|---|---|---|---|
| one-stop-early | **-4.48 [-4.85, -4.12]** | **-2.15 [-2.37, -1.94]** | **-5.0 pp [-6.6, -3.4]** | **-13.9 pp [-16.1, -11.7]** | **-2.33 [-2.57, -2.09]** | **-9.6 pp [-11.6, -7.6]** | **-15.2 pp [-17.5, -12.9]** | 8.0x |
| two-stop | -0.17 [-0.63, +0.28] | -0.03 [-0.29, +0.24] | **+1.9 pp [+0.1, +3.7]** | -1.6 pp [-4.0, +0.8] | -0.15 [-0.43, +0.13] | +0.5 pp [-1.7, +2.7] | -1.2 pp [-3.6, +1.2] | 5.5x |
| soft-finish | **+3.04 [+2.55, +3.52]** | **+1.58 [+1.30, +1.86]** | **+7.6 pp [+5.6, +9.6]** | **+9.3 pp [+6.7, +11.9]** | **+1.46 [+1.17, +1.75]** | **+8.6 pp [+6.2, +11.0]** | **+9.8 pp [+7.2, +12.4]** | 4.7x |

## Why: where each car's time goes (means over simulations)

| Strategy | Car | stops | pit lane and stationary (s) | tyres: compound and wear (s) | traffic (s) | neutralisations (s) | points vs reference: races with a neutralisation | races without |
|---|---|---|---|---|---|---|---|---|
| model plan | ferrari:leclerc | 0.91 | 18.9 | 56.1 | 4.1 | 166.5 | +0.00 | +0.00 |
| model plan | ferrari:hamilton | 0.92 | 19.0 | 55.9 | 2.6 | 169.4 | +0.00 | +0.00 |
| one-stop-early | ferrari:leclerc | 0.94 | 17.2 | 68.5 | 6.1 | 161.7 | -2.18 | -1.74 |
| one-stop-early | ferrari:hamilton | 0.94 | 17.2 | 68.2 | 4.4 | 165.0 | -2.36 | -1.92 |
| two-stop | ferrari:leclerc | 1.82 | 37.5 | 33.4 | 12.4 | 163.2 | -0.03 | +0.02 |
| two-stop | ferrari:hamilton | 1.82 | 37.5 | 33.3 | 10.1 | 166.5 | -0.15 | -0.19 |
| soft-finish | ferrari:leclerc | 0.89 | 18.3 | 41.5 | 8.7 | 167.1 | +1.57 | +1.77 |
| soft-finish | ferrari:hamilton | 0.89 | 18.4 | 41.5 | 6.7 | 170.1 | +1.42 | +2.06 |

A Safety Car, VSC or red flag came in 94% of the reference's simulations. Tyre time is measured from the race's reference lap, so it can be negative on a fast compound.
