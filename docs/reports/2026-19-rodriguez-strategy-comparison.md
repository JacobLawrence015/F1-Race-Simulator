<!-- Written by: uv run f1sim compare templates/strategies/one_stop_early.yaml templates/strategies/two_stop.yaml templates/strategies/soft_finish.yaml --event 2026-19-rodriguez -n 1000 --seed 20261118 (Stage 6a, D-056; again with v7b in Stage 8a, D-064, now under both sets of tyre costs). The number of workers does not change the numbers. -->

# Strategy comparison: Mexico City Grand Prix (2026-19-rodriguez, 71 laps)

- **Data:** snapshot 2026@20261112T160030Z-6be25813, the race-start view (only what was known before the start)
- **Model:** v7b, engine stage5d-weather; each rival draws its plan and runs the contingency rules (D-057)
- **Regulations in force:** Section A Issue 03, Section B Issue 09, Section C Issue 21, Section F Issue 11
- **Scenario:** normal: the model as estimated
- **Parameters:** 149, of which 88% are estimated or assumed (18 measured, 101 estimated, 30 assumed)
- **Tyre costs:** lap-time tyre costs (R-27)
- **Run time:** inputs 31.4 s, simulations 10.3 s (5 worker(s))
- **Simulations:** 1000 per strategy, master seed 20261118, the same random numbers for every strategy (common random numbers); intervals at 95%

**Strategies** (the first is the reference):
- **model plan:** leclerc MEDIUM@29,HARD / hamilton MEDIUM@29,HARD
- **one-stop-early:** leclerc MEDIUM@22,HARD / hamilton MEDIUM@22,HARD
- **two-stop:** leclerc MEDIUM@20,HARD@46,MEDIUM / hamilton MEDIUM@20,HARD@46,MEDIUM
- **soft-finish:** leclerc MEDIUM@42,SOFT / hamilton MEDIUM@42,SOFT

## ferrari:leclerc

| Objective | model plan | one-stop-early | two-stop | soft-finish |
|---|---|---|---|---|
| P(win) | 9.8% [8.0, 11.6] | 4.2% [3.0, 5.4] | 6.3% [4.8, 7.8] | 10.9% [9.0, 12.8] |
| P(podium) | 40.1% [37.1, 43.1] | 23.3% [20.7, 25.9] | 32.1% [29.2, 35.0] | 44.6% [41.5, 47.7] |
| P(points) | 83.3% [81.0, 85.6] | 75.6% [72.9, 78.3] | 81.9% [79.5, 84.3] | 82.7% [80.4, 85.0] |
| expected points | 11.28 [10.82, 11.73] | 8.15 [7.72, 8.58] | 9.77 [9.32, 10.22] | 11.62 [11.14, 12.11] |
| expected position (classified) | 4.25 [4.06, 4.44] | 5.98 [5.74, 6.22] | 5.00 [4.79, 5.21] | 4.16 [3.96, 4.36] |
| P(classified) | 86.0% [83.8, 88.2] | 86.0% [83.8, 88.2] | 86.0% [83.8, 88.2] | 86.0% [83.8, 88.2] |
| retirement risk | 15.5% [13.3, 17.7] | 15.5% [13.3, 17.7] | 15.5% [13.3, 17.7] | 15.5% [13.3, 17.7] |
| points, 10th percentile | 0.00 [0.00, 0.00] | 0.00 [0.00, 0.00] | 0.00 [0.00, 0.00] | 0.00 [0.00, 0.00] |
| points sd | 7.40 | 6.94 | 7.24 | 7.78 |

## ferrari:hamilton

| Objective | model plan | one-stop-early | two-stop | soft-finish |
|---|---|---|---|---|
| P(win) | 21.2% [18.7, 23.7] | 11.5% [9.5, 13.5] | 17.3% [15.0, 19.6] | 24.8% [22.1, 27.5] |
| P(podium) | 52.3% [49.2, 55.4] | 35.4% [32.4, 38.4] | 44.7% [41.6, 47.8] | 53.8% [50.7, 56.9] |
| P(points) | 83.4% [81.1, 85.7] | 77.5% [74.9, 80.1] | 82.1% [79.7, 84.5] | 83.3% [81.0, 85.6] |
| expected points | 13.45 [12.93, 13.96] | 10.17 [9.67, 10.68] | 11.96 [11.44, 12.49] | 13.67 [13.13, 14.22] |
| expected position (classified) | 3.33 [3.16, 3.50] | 4.96 [4.73, 5.19] | 4.04 [3.84, 4.24] | 3.34 [3.16, 3.53] |
| P(classified) | 85.0% [82.8, 87.2] | 85.0% [82.8, 87.2] | 85.0% [82.8, 87.2] | 85.0% [82.8, 87.2] |
| retirement risk | 16.2% [13.9, 18.5] | 16.2% [13.9, 18.5] | 16.2% [13.9, 18.5] | 16.2% [13.9, 18.5] |
| points, 10th percentile | 0.00 [0.00, 0.00] | 0.00 [0.00, 0.00] | 0.00 [0.00, 0.00] | 0.00 [0.00, 0.00] |
| points sd | 8.29 | 8.16 | 8.44 | 8.74 |

## Team (both cars)

| Objective | model plan | one-stop-early | two-stop | soft-finish |
|---|---|---|---|---|
| expected constructors' points | 24.72 [24.01, 25.44] | 18.32 [17.55, 19.10] | 21.73 [20.96, 22.50] | 25.30 [24.51, 26.09] |
| P(either car wins) | 31.0% [28.1, 33.9] | 15.7% [13.4, 18.0] | 23.6% [21.0, 26.2] | 35.7% [32.7, 38.7] |
| P(either car on the podium) | 67.9% [65.0, 70.8] | 44.5% [41.4, 47.6] | 56.2% [53.1, 59.3] | 68.1% [65.2, 71.0] |
| P(both classified) | 73.2% [70.5, 75.9] | 73.2% [70.5, 75.9] | 73.2% [70.5, 75.9] | 73.2% [70.5, 75.9] |
| points, 10th percentile | 10.00 [8.95, 10.00] | 2.00 [1.00, 2.00] | 6.00 [4.00, 6.00] | 8.00 [6.90, 10.00] |
| points sd | 11.53 | 12.49 | 12.44 | 12.71 |

## Against the reference (model plan), simulation by simulation

Strategy minus reference. **Bold**: the interval excludes 0, so the difference is distinguishable from zero. pp: percentage points.

| Strategy | team points | ferrari:leclerc points | ferrari:leclerc P(win) | ferrari:leclerc P(podium) | ferrari:hamilton points | ferrari:hamilton P(win) | ferrari:hamilton P(podium) | variance reduction (team points) |
|---|---|---|---|---|---|---|---|---|
| one-stop-early | **-6.40 [-6.95, -5.84]** | **-3.12 [-3.44, -2.81]** | **-5.6 pp [-7.1, -4.1]** | **-16.8 pp [-19.2, -14.4]** | **-3.27 [-3.61, -2.93]** | **-9.7 pp [-11.6, -7.8]** | **-16.9 pp [-19.4, -14.4]** | 3.6x |
| two-stop | **-2.99 [-3.51, -2.46]** | **-1.51 [-1.80, -1.21]** | **-3.5 pp [-5.0, -2.0]** | **-8.0 pp [-10.4, -5.6]** | **-1.48 [-1.80, -1.16]** | **-3.9 pp [-6.0, -1.8]** | **-7.6 pp [-10.2, -5.0]** | 4.0x |
| soft-finish | **+0.58 [+0.04, +1.11]** | **+0.35 [+0.05, +0.65]** | +1.1 pp [-0.7, +2.9] | **+4.5 pp [+1.8, +7.2]** | +0.23 [-0.10, +0.56] | **+3.6 pp [+1.2, +6.0]** | +1.5 pp [-1.3, +4.3] | 3.9x |

## Why: where each car's time goes (means over simulations)

| Strategy | Car | stops | pit lane and stationary (s) | tyres: compound and wear (s) | traffic (s) | neutralisations (s) | points vs reference: races with a neutralisation | races without |
|---|---|---|---|---|---|---|---|---|
| model plan | ferrari:leclerc | 0.96 | 16.4 | 58.0 | 4.7 | 158.9 | +0.00 | +0.00 |
| model plan | ferrari:hamilton | 0.95 | 16.1 | 58.1 | 3.1 | 162.3 | +0.00 | +0.00 |
| one-stop-early | ferrari:leclerc | 0.94 | 17.5 | 68.5 | 6.3 | 158.0 | -3.26 | -1.11 |
| one-stop-early | ferrari:hamilton | 0.94 | 17.4 | 68.1 | 4.6 | 161.3 | -3.46 | -0.50 |
| two-stop | ferrari:leclerc | 1.82 | 38.1 | 33.3 | 12.7 | 158.7 | -1.60 | -0.05 |
| two-stop | ferrari:hamilton | 1.82 | 37.9 | 33.3 | 10.4 | 162.3 | -1.62 | +0.58 |
| soft-finish | ferrari:leclerc | 0.89 | 18.5 | 41.5 | 9.4 | 162.8 | +0.24 | +2.06 |
| soft-finish | ferrari:hamilton | 0.89 | 18.6 | 41.5 | 7.7 | 166.0 | +0.11 | +2.02 |

A Safety Car, VSC or red flag came in 94% of the reference's simulations. Tyre time is measured from the race's reference lap, so it can be negative on a fast compound.

# Strategy comparison: Mexico City Grand Prix (2026-19-rodriguez, 71 laps)

- **Data:** snapshot 2026@20261112T160030Z-6be25813, the race-start view (only what was known before the start)
- **Model:** v7d, engine stage5d-weather; each rival draws its plan and runs the contingency rules (D-057)
- **Regulations in force:** Section A Issue 03, Section B Issue 09, Section C Issue 21, Section F Issue 11
- **Scenario:** normal: the model as estimated
- **Parameters:** 149, of which 88% are estimated or assumed (18 measured, 101 estimated, 30 assumed)
- **Tyre costs:** plan-choice tyre costs (R-27)
- **Run time:** inputs 31.4 s, simulations 12.5 s (5 worker(s))
- **Simulations:** 1000 per strategy, master seed 20261118, the same random numbers for every strategy (common random numbers); intervals at 95%

**Strategies** (the first is the reference):
- **model plan:** leclerc MEDIUM@29,HARD / hamilton MEDIUM@29,HARD
- **one-stop-early:** leclerc MEDIUM@22,HARD / hamilton MEDIUM@22,HARD
- **two-stop:** leclerc MEDIUM@20,HARD@46,MEDIUM / hamilton MEDIUM@20,HARD@46,MEDIUM
- **soft-finish:** leclerc MEDIUM@42,SOFT / hamilton MEDIUM@42,SOFT

## ferrari:leclerc

| Objective | model plan | one-stop-early | two-stop | soft-finish |
|---|---|---|---|---|
| P(win) | 13.6% [11.5, 15.7] | 7.7% [6.0, 9.4] | 6.7% [5.1, 8.3] | 4.0% [2.8, 5.2] |
| P(podium) | 52.0% [48.9, 55.1] | 36.7% [33.7, 39.7] | 30.3% [27.5, 33.1] | 22.4% [19.8, 25.0] |
| P(points) | 83.9% [81.6, 86.2] | 80.2% [77.7, 82.7] | 81.3% [78.9, 83.7] | 75.8% [73.1, 78.5] |
| expected points | 12.75 [12.27, 13.23] | 10.31 [9.84, 10.78] | 9.53 [9.07, 9.98] | 7.76 [7.33, 8.19] |
| expected position (classified) | 3.62 [3.44, 3.80] | 4.81 [4.59, 5.03] | 5.15 [4.94, 5.37] | 6.17 [5.93, 6.40] |
| P(classified) | 86.0% [83.8, 88.2] | 86.0% [83.8, 88.2] | 86.0% [83.8, 88.2] | 86.0% [83.8, 88.2] |
| retirement risk | 15.5% [13.3, 17.7] | 15.5% [13.3, 17.7] | 15.5% [13.3, 17.7] | 15.5% [13.3, 17.7] |
| points, 10th percentile | 0.00 [0.00, 0.00] | 0.00 [0.00, 0.00] | 0.00 [0.00, 0.00] | 0.00 [0.00, 0.00] |
| points sd | 7.70 | 7.55 | 7.30 | 6.94 |

## ferrari:hamilton

| Objective | model plan | one-stop-early | two-stop | soft-finish |
|---|---|---|---|---|
| P(win) | 27.9% [25.1, 30.7] | 19.5% [17.0, 22.0] | 16.2% [13.9, 18.5] | 10.2% [8.3, 12.1] |
| P(podium) | 62.0% [59.0, 65.0] | 47.2% [44.1, 50.3] | 43.8% [40.7, 46.9] | 29.7% [26.9, 32.5] |
| P(points) | 83.6% [81.3, 85.9] | 82.2% [79.8, 84.6] | 81.3% [78.9, 83.7] | 78.9% [76.4, 81.4] |
| expected points | 14.84 [14.31, 15.37] | 12.35 [11.81, 12.89] | 11.68 [11.15, 12.20] | 9.50 [9.01, 9.99] |
| expected position (classified) | 2.82 [2.66, 2.97] | 3.92 [3.71, 4.12] | 4.18 [3.97, 4.38] | 5.23 [5.01, 5.46] |
| P(classified) | 85.0% [82.8, 87.2] | 85.0% [82.8, 87.2] | 85.0% [82.8, 87.2] | 85.0% [82.8, 87.2] |
| retirement risk | 16.2% [13.9, 18.5] | 16.2% [13.9, 18.5] | 16.2% [13.9, 18.5] | 16.2% [13.9, 18.5] |
| points, 10th percentile | 0.00 [0.00, 0.00] | 0.00 [0.00, 0.00] | 0.00 [0.00, 0.00] | 0.00 [0.00, 0.00] |
| points sd | 8.58 | 8.65 | 8.39 | 7.90 |

## Team (both cars)

| Objective | model plan | one-stop-early | two-stop | soft-finish |
|---|---|---|---|---|
| expected constructors' points | 27.59 [26.87, 28.31] | 22.66 [21.86, 23.46] | 21.20 [20.43, 21.98] | 17.26 [16.49, 18.02] |
| P(either car wins) | 41.5% [38.4, 44.6] | 27.2% [24.4, 30.0] | 22.9% [20.3, 25.5] | 14.2% [12.0, 16.4] |
| P(either car on the podium) | 79.3% [76.8, 81.8] | 60.3% [57.3, 63.3] | 54.6% [51.5, 57.7] | 40.0% [37.0, 43.0] |
| P(both classified) | 73.2% [70.5, 75.9] | 73.2% [70.5, 75.9] | 73.2% [70.5, 75.9] | 73.2% [70.5, 75.9] |
| points, 10th percentile | 12.00 [12.00, 14.00] | 6.00 [4.00, 6.47] | 5.00 [4.00, 6.00] | 1.00 [1.00, 2.00] |
| points sd | 11.60 | 12.87 | 12.49 | 12.31 |

## Against the reference (model plan), simulation by simulation

Strategy minus reference. **Bold**: the interval excludes 0, so the difference is distinguishable from zero. pp: percentage points.

| Strategy | team points | ferrari:leclerc points | ferrari:leclerc P(win) | ferrari:leclerc P(podium) | ferrari:hamilton points | ferrari:hamilton P(win) | ferrari:hamilton P(podium) | variance reduction (team points) |
|---|---|---|---|---|---|---|---|---|
| one-stop-early | **-4.93 [-5.42, -4.45]** | **-2.44 [-2.72, -2.16]** | **-5.9 pp [-7.5, -4.3]** | **-15.3 pp [-17.7, -12.9]** | **-2.49 [-2.78, -2.20]** | **-8.4 pp [-10.4, -6.4]** | **-14.8 pp [-17.1, -12.5]** | 5.0x |
| two-stop | **-6.39 [-6.91, -5.87]** | **-3.22 [-3.53, -2.92]** | **-6.9 pp [-8.7, -5.1]** | **-21.7 pp [-24.4, -19.0]** | **-3.17 [-3.50, -2.84]** | **-11.7 pp [-13.9, -9.5]** | **-18.2 pp [-20.9, -15.5]** | 4.1x |
| soft-finish | **-10.34 [-10.93, -9.74]** | **-5.00 [-5.34, -4.65]** | **-9.6 pp [-11.5, -7.7]** | **-29.6 pp [-32.5, -26.7]** | **-5.34 [-5.71, -4.97]** | **-17.7 pp [-20.1, -15.3]** | **-32.3 pp [-35.2, -29.4]** | 3.1x |

## Why: where each car's time goes (means over simulations)

| Strategy | Car | stops | pit lane and stationary (s) | tyres: compound and wear (s) | traffic (s) | neutralisations (s) | points vs reference: races with a neutralisation | races without |
|---|---|---|---|---|---|---|---|---|
| model plan | ferrari:leclerc | 0.96 | 16.4 | 45.0 | 4.9 | 160.0 | +0.00 | +0.00 |
| model plan | ferrari:hamilton | 0.95 | 16.1 | 45.0 | 3.3 | 163.3 | +0.00 | +0.00 |
| one-stop-early | ferrari:leclerc | 0.94 | 17.6 | 50.2 | 7.0 | 159.8 | -2.57 | -0.48 |
| one-stop-early | ferrari:hamilton | 0.94 | 17.4 | 49.9 | 5.4 | 163.3 | -2.64 | -0.27 |
| two-stop | ferrari:leclerc | 1.82 | 38.2 | 29.7 | 13.2 | 158.8 | -3.38 | -0.85 |
| two-stop | ferrari:hamilton | 1.82 | 37.9 | 29.6 | 10.8 | 162.4 | -3.33 | -0.66 |
| soft-finish | ferrari:leclerc | 0.89 | 18.5 | 62.4 | 9.3 | 158.8 | -5.18 | -2.21 |
| soft-finish | ferrari:hamilton | 0.89 | 18.6 | 62.3 | 7.9 | 161.9 | -5.52 | -2.61 |

A Safety Car, VSC or red flag came in 94% of the reference's simulations. Tyre time is measured from the race's reference lap, so it can be negative on a fast compound.
