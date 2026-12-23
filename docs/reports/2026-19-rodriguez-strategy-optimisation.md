<!-- Written by: uv run f1sim optimise --event 2026-19-rodriguez --manual templates/strategies/one_stop_early.yaml templates/strategies/two_stop.yaml templates/strategies/soft_finish.yaml -n 1000 --seed 20261223 (Stage 6b, D-057; again with v7b in Stage 8a, D-064). The number of workers does not change the numbers. -->

# Strategy optimisation: Mexico City Grand Prix (2026-19-rodriguez, 71 laps)

- **Data:** snapshot 2026@20261112T160030Z-6be25813, the race-start view (only what was known before the start)
- **Model:** v7b (lap-time tyre costs) and v7d (plan-choice tyre costs), engine stage5d-weather; each rival draws its plan and runs the contingency rules (D-057)
- **Regulations in force:** Section A Issue 03, Section B Issue 09, Section C Issue 21, Section F Issue 11
- **Scenario:** normal: the model as estimated
- **Parameters:** 149, of which 88% are estimated or assumed (18 measured, 101 estimated, 30 assumed)
- **Tyre sets:** not known: every stint is assumed to have a new set
- **Run time:** inputs 28 s, search and evaluation 521 s (5 worker(s))
- **Stored as:** `20261223T144325Z-2026-19-rodriguez-209a47c0`
- **Objective:** 1 x points (both cars together); every objective is reported separately below
- **Search:** master seed 20261223, 155,456 races in all
- **Final evaluation:** 1,000 simulations per strategy on new random numbers (seed 3041576551), the same for every strategy; intervals at 95%

## Result

- **Under the lap-time tyre costs, the best is L1** (MEDIUM@36,SOFT / MEDIUM@32,SOFT): +7.05 [+6.65, +7.46] team points against the model plan, distinguishable from zero; +6.01 [+5.50, +6.52] against soft-finish, the best manual strategy, distinguishable from zero (soft-finish is followed exactly, without the contingency rules the others have).
  - **Treat this gain with suspicion.** The rivals plan as real teams did, which is not what these tyre costs reward. The gain assumes every rival is wrong about its own tyres.
  - Best two-stop (L5) against best one-stop (L4): -0.42 [-0.64, -0.21] team points, distinguishable from zero.
  - The contingency rules alone are worth +4.19 [+3.64, +4.75] team points to the model plan.
- **Under the plan-choice tyre costs, the best is P1** (SOFT@19,HARD@46,HARD / MEDIUM@22,HARD@46,HARD): +0.47 [+0.21, +0.73] team points against the model plan, distinguishable from zero; +5.64 [+5.14, +6.15] against one-stop-early, the best manual strategy, distinguishable from zero.
  - Best two-stop (P1) against best one-stop (P4): +0.53 [+0.27, +0.80] team points, distinguishable from zero. **This edge is not reliable:** the engine charges about 1 s of traffic for an extra stop, and teams behave as if it costs 34 s beyond the pit loss.
  - The contingency rules alone are worth +4.49 [+4.02, +4.97] team points to the model plan.
- **The two sets of tyre costs disagree.** Which plan is best depends on how fast softs wear, which the data do not settle (R-27). The smallest worst-case loss, measured from the best under each set, is 5.27 points (P1), then 5.32 points (P3), then 5.38 points (L5).

## Strategies

| Strategy | From | Car | Plan | Contingency rules |
|---|---|---|---|---|
| model plan | the model | leclerc | MEDIUM@29,HARD | SC stop from 8 laps; VSC stop within 5; late SC: SOFT in the last 15; red-flag change |
| model plan | the model | hamilton | MEDIUM@29,HARD | SC stop from 8 laps; VSC stop within 5; late SC: SOFT in the last 15; red-flag change |
| one-stop-early | you | leclerc | MEDIUM@22,HARD | SC stop from 8 laps; VSC stop within 5 |
| one-stop-early | you | hamilton | MEDIUM@22,HARD | SC stop from 8 laps; VSC stop within 5 |
| two-stop | you | leclerc | MEDIUM@20,HARD@46,MEDIUM | followed exactly |
| two-stop | you | hamilton | MEDIUM@20,HARD@46,MEDIUM | followed exactly |
| soft-finish | you | leclerc | MEDIUM@42,SOFT | followed exactly |
| soft-finish | you | hamilton | MEDIUM@42,SOFT | followed exactly |
| model plan, no rules | the model | leclerc | MEDIUM@29,HARD | followed exactly |
| model plan, no rules | the model | hamilton | MEDIUM@29,HARD | followed exactly |
| L1 | optimised, lap-time tyre costs | leclerc | MEDIUM@36,SOFT | SC stop from 8 laps; VSC stop within 12; late SC: SOFT in the last 15; red-flag change |
| L1 | optimised, lap-time tyre costs | hamilton | MEDIUM@32,SOFT | SC stop from 8 laps; VSC stop within 5; late SC: SOFT in the last 15; red-flag change |
| L2 | optimised, lap-time tyre costs | leclerc | MEDIUM@36,SOFT | SC stop from 8 laps; VSC stop within 12; late SC: SOFT in the last 15; red-flag change |
| L2 | optimised, lap-time tyre costs | hamilton | MEDIUM@25,SOFT | SC stop from 8 laps; VSC stop within 5; late SC: SOFT in the last 15; red-flag change |
| L3 | optimised, lap-time tyre costs | leclerc | MEDIUM@36,SOFT | SC stop from 8 laps; VSC stop within 12; late SC: SOFT in the last 15; red-flag change |
| L3 | optimised, lap-time tyre costs | hamilton | MEDIUM@36,SOFT | SC stop from 8 laps; VSC stop within 5; late SC: SOFT in the last 15; red-flag change |
| L4 | optimised, lap-time tyre costs | leclerc | MEDIUM@32,SOFT | SC stop from 8 laps; VSC stop within 12; late SC: SOFT in the last 15; red-flag change |
| L4 | optimised, lap-time tyre costs | hamilton | MEDIUM@25,SOFT | SC stop from 8 laps; VSC stop within 5; late SC: SOFT in the last 15; red-flag change |
| L5 | optimised, lap-time tyre costs | leclerc | MEDIUM@22,SOFT@50,SOFT | SC stop from 8 laps; VSC stop within 12; late SC: SOFT in the last 15; red-flag change |
| L5 | optimised, lap-time tyre costs | hamilton | MEDIUM@22,SOFT@47,SOFT | SC stop from 8 laps; VSC stop within 5; late SC: SOFT in the last 15; red-flag change |
| P1 | optimised, plan-choice tyre costs | leclerc | SOFT@19,HARD@46,HARD | SC stop from 8 laps; VSC stop within 12; late SC: SOFT in the last 15; red-flag change |
| P1 | optimised, plan-choice tyre costs | hamilton | MEDIUM@22,HARD@46,HARD | SC stop from 8 laps; VSC stop within 12; late SC: SOFT in the last 15; red-flag change |
| P2 | optimised, plan-choice tyre costs | leclerc | SOFT@19,HARD@46,HARD | SC stop from 8 laps; VSC stop within 12; late SC: SOFT in the last 15; red-flag change |
| P2 | optimised, plan-choice tyre costs | hamilton | MEDIUM@22,HARD@50,HARD | SC stop from 8 laps; VSC stop within 12; late SC: SOFT in the last 15; red-flag change |
| P3 | optimised, plan-choice tyre costs | leclerc | SOFT@19,HARD@46,HARD | SC stop from 8 laps; VSC stop within 12; late SC: SOFT in the last 15; red-flag change |
| P3 | optimised, plan-choice tyre costs | hamilton | SOFT@19,HARD@47,HARD | SC stop from 8 laps; VSC stop within 5; late SC: SOFT in the last 15; red-flag change |
| P4 | optimised, plan-choice tyre costs | leclerc | MEDIUM@29,HARD | SC stop from 8 laps; VSC stop within 12; late SC: SOFT in the last 15; red-flag change |
| P4 | optimised, plan-choice tyre costs | hamilton | MEDIUM@29,HARD | SC stop from 8 laps; VSC stop within 12; late SC: SOFT in the last 15; red-flag change |

## Under the lap-time tyre costs

| Strategy | team points | against the reference | points, 10th percentile | P(either car wins) | P(either car on the podium) | P(both classified) | leclerc points | hamilton points | below the best | Pareto front |
|---|---|---|---|---|---|---|---|---|---|---|
| L1 | 31.27 [30.57, 31.98] | **+7.05 [+6.65, +7.46]** | 16.00 [15.00, 18.00] | 58.0% [54.9, 61.1] | 88.5% [86.5, 90.5] | 74.6% [71.9, 77.3] | 14.65 [14.16, 15.13] | 16.63 [16.09, 17.16] | 0.00 | yes |
| L3 | 31.22 [30.51, 31.92] | **+6.99 [+6.58, +7.41]** | 15.00 [15.00, 18.00] | 57.7% [54.6, 60.8] | 88.2% [86.2, 90.2] | 74.6% [71.9, 77.3] | 14.66 [14.18, 15.15] | 16.55 [16.02, 17.08] | 0.06 |  |
| L4 | 31.21 [30.50, 31.91] | **+6.98 [+6.58, +7.39]** | 15.00 [15.00, 18.00] | 57.7% [54.6, 60.8] | 88.4% [86.4, 90.4] | 74.6% [71.9, 77.3] | 14.88 [14.38, 15.37] | 16.33 [15.80, 16.86] | 0.07 |  |
| L2 | 31.13 [30.42, 31.83] | **+6.90 [+6.50, +7.31]** | 15.00 [15.00, 18.00] | 56.9% [53.8, 60.0] | 88.5% [86.5, 90.5] | 74.6% [71.9, 77.3] | 14.84 [14.34, 15.33] | 16.29 [15.76, 16.82] | 0.15 |  |
| L5 | 30.78 [30.07, 31.49] | **+6.56 [+6.11, +7.00]** | 15.00 [15.00, 18.00] | 56.8% [53.7, 59.9] | 87.5% [85.4, 89.6] | 74.6% [71.9, 77.3] | 14.40 [13.91, 14.89] | 16.38 [15.84, 16.92] | 0.49 |  |
| P1 | 26.01 [25.30, 26.71] | **+1.78 [+1.45, +2.12]** | 11.80 [10.00, 12.00] | 34.4% [31.5, 37.3] | 74.6% [71.9, 77.3] | 74.6% [71.9, 77.3] | 11.92 [11.45, 12.38] | 14.09 [13.58, 14.60] | 5.27 |  |
| P3 | 25.96 [25.25, 26.66] | **+1.74 [+1.40, +2.07]** | 11.80 [10.00, 12.00] | 34.3% [31.4, 37.2] | 74.1% [71.4, 76.8] | 74.6% [71.9, 77.3] | 11.81 [11.36, 12.27] | 14.14 [13.63, 14.66] | 5.32 |  |
| P2 | 25.89 [25.18, 26.60] | **+1.67 [+1.32, +2.02]** | 10.00 [10.00, 12.00] | 34.3% [31.4, 37.2] | 74.3% [71.6, 77.0] | 74.6% [71.9, 77.3] | 11.88 [11.42, 12.35] | 14.00 [13.49, 14.52] | 5.39 |  |
| soft-finish | 25.26 [24.48, 26.05] | **+1.04 [+0.49, +1.60]** | 8.00 [6.00, 10.00] | 34.0% [31.1, 36.9] | 69.3% [66.4, 72.2] | 74.6% [71.9, 77.3] | 11.66 [11.19, 12.14] | 13.60 [13.07, 14.13] | 6.01 |  |
| model plan | 24.22 [23.52, 24.92] | – | 10.00 [8.00, 10.00] | 26.3% [23.6, 29.0] | 66.8% [63.9, 69.7] | 74.6% [71.9, 77.3] | 11.10 [10.65, 11.54] | 13.12 [12.63, 13.62] | 7.05 |  |
| P4 | 23.99 [23.29, 24.69] | **-0.23 [-0.33, -0.13]** | 10.00 [8.00, 10.00] | 25.4% [22.7, 28.1] | 66.0% [63.1, 68.9] | 74.6% [71.9, 77.3] | 10.96 [10.52, 11.40] | 13.03 [12.54, 13.52] | 7.29 |  |
| two-stop | 21.69 [20.94, 22.44] | **-2.53 [-3.06, -2.00]** | 6.00 [4.00, 7.00] | 23.8% [21.2, 26.4] | 56.1% [53.0, 59.2] | 74.6% [71.9, 77.3] | 9.83 [9.38, 10.28] | 11.86 [11.35, 12.37] | 9.58 |  |
| model plan, no rules | 20.03 [19.26, 20.80] | **-4.19 [-4.75, -3.64]** | 3.00 [1.43, 4.00] | 18.9% [16.5, 21.3] | 50.1% [47.0, 53.2] | 74.6% [71.9, 77.3] | 9.06 [8.62, 9.50] | 10.97 [10.47, 11.48] | 11.24 |  |
| one-stop-early | 17.52 [16.77, 18.28] | **-6.70 [-7.28, -6.11]** | 1.00 [1.00, 2.00] | 14.7% [12.5, 16.9] | 40.7% [37.7, 43.7] | 74.6% [71.9, 77.3] | 7.80 [7.38, 8.23] | 9.72 [9.23, 10.21] | 13.75 |  |

Differences are taken simulation by simulation; **bold** excludes zero. The Pareto front holds the strategies no other one matches or beats on all of: expected constructors' points, points, 10th percentile, P(either car wins), P(either car on the podium) (point estimates).

Where the time goes (means over simulations):

| Strategy | Car | stops | pit (s) | tyres (s) | traffic (s) | neutralisations (s) | points vs reference: races with a neutralisation | races without |
|---|---|---|---|---|---|---|---|---|
| model plan | leclerc | 0.98 | 16.9 | 57.9 | 4.6 | 157.6 | +0.00 | +0.00 |
| model plan | hamilton | 0.98 | 16.8 | 58.0 | 3.1 | 158.7 | +0.00 | +0.00 |
| one-stop-early | leclerc | 0.94 | 17.8 | 68.7 | 6.2 | 156.6 | -3.43 | -1.25 |
| one-stop-early | hamilton | 0.94 | 17.7 | 68.7 | 4.6 | 157.9 | -3.53 | -1.49 |
| two-stop | leclerc | 1.83 | 38.5 | 33.6 | 12.2 | 156.9 | -1.35 | +0.02 |
| two-stop | hamilton | 1.83 | 38.2 | 33.6 | 10.1 | 158.5 | -1.37 | +0.39 |
| soft-finish | leclerc | 0.90 | 18.9 | 41.8 | 9.2 | 161.2 | +0.47 | +2.08 |
| soft-finish | hamilton | 0.90 | 18.7 | 41.9 | 7.5 | 162.4 | +0.34 | +2.56 |
| model plan, no rules | leclerc | 0.92 | 19.2 | 56.4 | 7.6 | 159.5 | -2.17 | +0.00 |
| model plan, no rules | hamilton | 0.92 | 19.3 | 56.5 | 6.1 | 160.6 | -2.29 | +0.00 |
| L1 | leclerc | 0.96 | 15.4 | 35.5 | 4.5 | 160.8 | +3.60 | +2.67 |
| L1 | hamilton | 0.96 | 16.1 | 34.6 | 3.0 | 161.9 | +3.53 | +3.13 |
| L2 | leclerc | 0.96 | 15.4 | 35.5 | 4.6 | 160.9 | +3.81 | +2.67 |
| L2 | hamilton | 1.00 | 17.4 | 33.8 | 3.5 | 161.9 | +3.17 | +3.08 |
| L3 | leclerc | 0.96 | 15.5 | 35.5 | 4.6 | 161.0 | +3.62 | +2.74 |
| L3 | hamilton | 0.95 | 15.8 | 35.9 | 3.0 | 161.5 | +3.47 | +2.84 |
| L4 | leclerc | 0.97 | 15.8 | 34.5 | 4.6 | 161.2 | +3.81 | +3.28 |
| L4 | hamilton | 1.00 | 17.5 | 33.8 | 3.4 | 161.8 | +3.22 | +2.98 |
| L5 | leclerc | 1.80 | 30.7 | 21.6 | 6.4 | 158.9 | +3.39 | +1.93 |
| L5 | hamilton | 1.79 | 32.1 | 21.2 | 4.3 | 159.4 | +3.31 | +2.46 |
| P1 | leclerc | 1.84 | 31.5 | 39.7 | 7.1 | 155.8 | +0.87 | +0.00 |
| P1 | hamilton | 1.82 | 31.1 | 40.4 | 4.7 | 156.9 | +1.04 | -0.18 |
| P2 | leclerc | 1.84 | 31.4 | 39.7 | 7.1 | 155.7 | +0.84 | +0.02 |
| P2 | hamilton | 1.78 | 30.2 | 41.4 | 4.6 | 157.1 | +0.95 | -0.15 |
| P3 | leclerc | 1.84 | 31.6 | 39.7 | 7.1 | 155.4 | +0.76 | +0.00 |
| P3 | hamilton | 1.80 | 32.2 | 38.3 | 4.5 | 157.2 | +1.07 | +0.21 |
| P4 | leclerc | 0.99 | 16.5 | 59.0 | 4.6 | 157.7 | -0.14 | +0.00 |
| P4 | hamilton | 0.99 | 16.3 | 59.0 | 3.1 | 158.8 | -0.10 | +0.00 |

## Under the plan-choice tyre costs

| Strategy | team points | against the reference | points, 10th percentile | P(either car wins) | P(either car on the podium) | P(both classified) | leclerc points | hamilton points | below the best | Pareto front |
|---|---|---|---|---|---|---|---|---|---|---|
| P1 | 27.85 [27.13, 28.57] | **+0.47 [+0.21, +0.73]** | 12.00 [12.00, 14.00] | 42.4% [39.3, 45.5] | 78.9% [76.4, 81.4] | 74.6% [71.9, 77.3] | 12.89 [12.41, 13.37] | 14.96 [14.44, 15.47] | 0.00 | yes |
| P2 | 27.77 [27.05, 28.48] | **+0.39 [+0.12, +0.65]** | 12.00 [12.00, 14.00] | 42.0% [38.9, 45.1] | 79.6% [77.1, 82.1] | 74.6% [71.9, 77.3] | 12.84 [12.37, 13.32] | 14.92 [14.40, 15.44] | 0.08 | yes |
| P3 | 27.73 [27.01, 28.44] | **+0.35 [+0.07, +0.62]** | 12.00 [12.00, 14.00] | 42.2% [39.1, 45.3] | 78.7% [76.2, 81.2] | 74.6% [71.9, 77.3] | 12.88 [12.40, 13.35] | 14.85 [14.33, 15.37] | 0.12 |  |
| model plan | 27.38 [26.66, 28.10] | – | 12.00 [12.00, 12.00] | 39.3% [36.3, 42.3] | 77.4% [74.8, 80.0] | 74.6% [71.9, 77.3] | 12.67 [12.21, 13.14] | 14.70 [14.19, 15.22] | 0.47 |  |
| P4 | 27.32 [26.60, 28.03] | -0.06 [-0.13, +0.00] | 12.00 [12.00, 12.00] | 38.8% [35.8, 41.8] | 77.2% [74.6, 79.8] | 74.6% [71.9, 77.3] | 12.64 [12.17, 13.10] | 14.68 [14.16, 15.19] | 0.53 |  |
| model plan, no rules | 22.88 [22.10, 23.66] | **-4.49 [-4.97, -4.02]** | 6.00 [4.00, 8.00] | 26.7% [24.0, 29.4] | 60.5% [57.5, 63.5] | 74.6% [71.9, 77.3] | 10.51 [10.05, 10.97] | 12.37 [11.85, 12.89] | 4.96 |  |
| L5 | 22.47 [21.75, 23.19] | **-4.91 [-5.33, -4.49]** | 6.00 [6.00, 8.00] | 24.1% [21.4, 26.8] | 60.4% [57.4, 63.4] | 74.6% [71.9, 77.3] | 10.04 [9.58, 10.49] | 12.43 [11.94, 12.93] | 5.38 |  |
| one-stop-early | 22.20 [21.42, 22.99] | **-5.17 [-5.67, -4.68]** | 4.00 [4.00, 6.00] | 25.3% [22.6, 28.0] | 58.0% [54.9, 61.1] | 74.6% [71.9, 77.3] | 10.22 [9.76, 10.69] | 11.98 [11.47, 12.49] | 5.64 |  |
| two-stop | 21.23 [20.49, 21.98] | **-6.14 [-6.69, -5.60]** | 6.00 [4.00, 6.00] | 21.5% [19.0, 24.0] | 53.8% [50.7, 56.9] | 74.6% [71.9, 77.3] | 9.61 [9.17, 10.06] | 11.62 [11.12, 12.12] | 6.61 |  |
| L3 | 18.52 [17.75, 19.29] | **-8.86 [-9.46, -8.26]** | 2.00 [1.00, 2.00] | 17.9% [15.5, 20.3] | 46.2% [43.1, 49.3] | 74.6% [71.9, 77.3] | 8.25 [7.80, 8.69] | 10.27 [9.77, 10.78] | 9.33 |  |
| L1 | 18.10 [17.33, 18.86] | **-9.28 [-9.88, -8.68]** | 1.00 [1.00, 2.00] | 16.5% [14.2, 18.8] | 44.5% [41.4, 47.6] | 74.6% [71.9, 77.3] | 8.42 [7.96, 8.87] | 9.68 [9.19, 10.17] | 9.75 |  |
| soft-finish | 17.24 [16.49, 17.99] | **-10.14 [-10.74, -9.54]** | 1.00 [1.00, 2.00] | 13.3% [11.2, 15.4] | 39.7% [36.7, 42.7] | 74.6% [71.9, 77.3] | 7.77 [7.35, 8.18] | 9.47 [8.99, 9.95] | 10.61 |  |
| L2 | 16.69 [15.95, 17.43] | **-10.69 [-11.29, -10.09]** | 1.00 [1.00, 2.00] | 13.7% [11.6, 15.8] | 39.9% [36.9, 42.9] | 74.6% [71.9, 77.3] | 8.80 [8.33, 9.27] | 7.89 [7.44, 8.33] | 11.16 |  |
| L4 | 16.15 [15.41, 16.89] | **-11.23 [-11.84, -10.62]** | 1.00 [0.00, 1.95] | 12.2% [10.2, 14.2] | 37.6% [34.6, 40.6] | 74.6% [71.9, 77.3] | 8.14 [7.69, 8.59] | 8.01 [7.56, 8.46] | 11.70 |  |

Differences are taken simulation by simulation; **bold** excludes zero. The Pareto front holds the strategies no other one matches or beats on all of: expected constructors' points, points, 10th percentile, P(either car wins), P(either car on the podium) (point estimates).

Where the time goes (means over simulations):

| Strategy | Car | stops | pit (s) | tyres (s) | traffic (s) | neutralisations (s) | points vs reference: races with a neutralisation | races without |
|---|---|---|---|---|---|---|---|---|
| model plan | leclerc | 0.98 | 16.9 | 45.2 | 4.9 | 158.7 | +0.00 | +0.00 |
| model plan | hamilton | 0.98 | 16.8 | 45.3 | 3.2 | 159.8 | +0.00 | +0.00 |
| one-stop-early | leclerc | 0.94 | 17.7 | 50.3 | 6.9 | 158.7 | -2.58 | -0.39 |
| one-stop-early | hamilton | 0.94 | 17.7 | 50.4 | 5.4 | 160.0 | -2.88 | -0.34 |
| two-stop | leclerc | 1.83 | 38.5 | 29.9 | 12.8 | 157.1 | -3.21 | -0.82 |
| two-stop | hamilton | 1.83 | 38.2 | 29.9 | 10.4 | 158.7 | -3.22 | -0.89 |
| soft-finish | leclerc | 0.90 | 18.8 | 62.8 | 9.3 | 157.2 | -5.08 | -2.23 |
| soft-finish | hamilton | 0.90 | 18.7 | 62.9 | 7.5 | 158.4 | -5.43 | -2.18 |
| model plan, no rules | leclerc | 0.92 | 19.2 | 46.3 | 8.7 | 159.8 | -2.30 | +0.00 |
| model plan, no rules | hamilton | 0.92 | 19.3 | 46.4 | 7.0 | 160.9 | -2.48 | +0.00 |
| L1 | leclerc | 0.96 | 15.4 | 74.3 | 5.0 | 155.7 | -4.36 | -2.64 |
| L1 | hamilton | 0.96 | 16.1 | 75.1 | 3.5 | 156.7 | -5.12 | -3.49 |
| L2 | leclerc | 0.96 | 15.4 | 74.3 | 5.2 | 156.0 | -4.04 | -1.30 |
| L2 | hamilton | 1.00 | 17.5 | 81.7 | 4.5 | 155.4 | -6.81 | -7.00 |
| L3 | leclerc | 0.96 | 15.5 | 74.3 | 5.1 | 155.8 | -4.52 | -2.98 |
| L3 | hamilton | 0.95 | 15.8 | 73.4 | 3.4 | 156.8 | -4.57 | -2.31 |
| L4 | leclerc | 0.97 | 15.8 | 76.5 | 5.4 | 155.8 | -4.62 | -3.23 |
| L4 | hamilton | 1.00 | 17.5 | 81.7 | 4.3 | 155.5 | -6.70 | -6.56 |
| L5 | leclerc | 1.80 | 30.7 | 45.8 | 8.3 | 155.1 | -2.68 | -2.00 |
| L5 | hamilton | 1.79 | 32.1 | 42.6 | 6.0 | 156.7 | -2.28 | -2.05 |
| P1 | leclerc | 1.84 | 31.5 | 29.5 | 8.0 | 156.4 | +0.25 | -0.34 |
| P1 | hamilton | 1.82 | 31.2 | 29.9 | 5.0 | 158.0 | +0.30 | -0.51 |
| P2 | leclerc | 1.84 | 31.4 | 29.5 | 8.0 | 156.3 | +0.21 | -0.39 |
| P2 | hamilton | 1.78 | 30.2 | 30.5 | 4.9 | 158.2 | +0.28 | -0.77 |
| P3 | leclerc | 1.84 | 31.6 | 29.5 | 7.7 | 156.1 | +0.26 | -0.72 |
| P3 | hamilton | 1.80 | 32.2 | 29.3 | 5.1 | 157.6 | +0.22 | -0.93 |
| P4 | leclerc | 0.99 | 16.5 | 45.4 | 5.0 | 158.8 | -0.04 | +0.00 |
| P4 | hamilton | 0.99 | 16.3 | 45.5 | 3.3 | 160.0 | -0.03 | +0.00 |

## Stop windows

Laps the search could not tell apart from each car's best plan (teammate on the reference plan). The exact lap matters less than being inside the window.

| Tyre costs | Car | Plan | Windows |
|---|---|---|---|
| lap-time tyre costs | leclerc | MEDIUM@36,SOFT | stop 1: laps 19–39 |
| lap-time tyre costs | hamilton | MEDIUM@25,SOFT | stop 1: laps 22–43 |
| plan-choice tyre costs | leclerc | SOFT@19,HARD@46,HARD | stop 1: laps 15–25, stop 2: laps 40–53 |
| plan-choice tyre costs | hamilton | MEDIUM@22,HARD@46,HARD | stop 1: laps 15–29, stop 2: laps 40–57 |

## What an extra stop costs in the engine (R-27)

- **Lap-time tyre costs:** splitting the reference's last stint in two costs each car 1.3 s in traffic per extra stop, and changes its points by +1.40.
- **Plan-choice tyre costs:** splitting the reference's last stint in two costs each car 1.1 s in traffic per extra stop, and changes its points by +0.09.
- **Teams behave as if a stop costs 34 s** beyond its pit loss (the plan-choice fit). Whatever the engine's traffic does not reproduce makes extra stops look too cheap here.

## The search

| Tyre costs | Phase | Simulations each | Plans in | Kept | Cut by the budget | Best so far (search seed) |
|---|---|---|---|---|---|---|
| lap-time tyre costs | leclerc: screen | 16 | 552 | 124 |  | MEDIUM@29,SOFT (18.94) |
| lap-time tyre costs | leclerc: screen | 32 | 124 | 50 |  | MEDIUM@36,SOFT (16.84) |
| lap-time tyre costs | leclerc: screen | 64 | 50 | 12 |  | MEDIUM@36,SOFT (16.69) |
| lap-time tyre costs | leclerc: screen | 128 | 12 | 6 |  | MEDIUM@36,SOFT (16.74) |
| lap-time tyre costs | leclerc: screen | 256 | 6 | 3 |  | MEDIUM@36,SOFT (16.10) |
| lap-time tyre costs | leclerc: stop laps | 64 | 9 | 9 |  | MEDIUM@36,SOFT (16.69) |
| lap-time tyre costs | leclerc: stop laps | 128 | 9 | 8 |  | MEDIUM@36,SOFT (16.74) |
| lap-time tyre costs | leclerc: stop laps | 256 | 8 | 8 |  | MEDIUM@32,SOFT (16.13) |
| lap-time tyre costs | leclerc: contingency rules | 64 | 24 | 18 |  | MEDIUM@36,SOFT (16.73) |
| lap-time tyre costs | leclerc: contingency rules | 128 | 18 | 17 |  | MEDIUM@36,SOFT (16.78) |
| lap-time tyre costs | leclerc: contingency rules | 256 | 17 | 13 |  | MEDIUM@36,SOFT (16.24) |
| lap-time tyre costs | leclerc: best 1-stop | 32 | 24 | 16 |  | MEDIUM@36,SOFT (16.84) |
| lap-time tyre costs | leclerc: best 1-stop | 64 | 16 | 12 |  | MEDIUM@36,SOFT (16.69) |
| lap-time tyre costs | leclerc: best 1-stop | 128 | 12 | 9 |  | MEDIUM@36,SOFT (16.74) |
| lap-time tyre costs | leclerc: best 1-stop | 256 | 9 | 8 |  | MEDIUM@32,SOFT (16.13) |
| lap-time tyre costs | leclerc: best 2-stop | 32 | 24 | 24 |  | MEDIUM@22,SOFT@50,SOFT (16.06) |
| lap-time tyre costs | leclerc: best 2-stop | 64 | 24 | 21 |  | MEDIUM@22,SOFT@50,SOFT (16.00) |
| lap-time tyre costs | leclerc: best 2-stop | 128 | 21 | 16 |  | MEDIUM@22,SOFT@43,SOFT (16.16) |
| lap-time tyre costs | leclerc: best 2-stop | 256 | 16 | 9 |  | MEDIUM@22,SOFT@50,SOFT (15.55) |
| lap-time tyre costs | hamilton: screen | 16 | 552 | 176 |  | MEDIUM@36,SOFT (17.81) |
| lap-time tyre costs | hamilton: screen | 32 | 176 | 81 |  | MEDIUM@36,SOFT (18.34) |
| lap-time tyre costs | hamilton: screen | 64 | 81 | 61 |  | MEDIUM@36,SOFT (19.20) |
| lap-time tyre costs | hamilton: screen | 128 | 61 | 23 |  | MEDIUM@36,SOFT (18.20) |
| lap-time tyre costs | hamilton: screen | 256 | 23 | 5 |  | MEDIUM@36,SOFT (17.66) |
| lap-time tyre costs | hamilton: stop laps | 64 | 19 | 19 |  | MEDIUM@36,SOFT (19.20) |
| lap-time tyre costs | hamilton: stop laps | 128 | 19 | 19 |  | MEDIUM@36,SOFT (18.20) |
| lap-time tyre costs | hamilton: stop laps | 256 | 19 | 15 |  | MEDIUM@25,SOFT (17.68) |
| lap-time tyre costs | hamilton: contingency rules | 64 | 31 | 28 |  | MEDIUM@36,SOFT (19.20) |
| lap-time tyre costs | hamilton: contingency rules | 128 | 28 | 26 |  | MEDIUM@25,SOFT (18.22) |
| lap-time tyre costs | hamilton: contingency rules | 256 | 26 | 25 |  | MEDIUM@25,SOFT (17.68) |
| lap-time tyre costs | hamilton: best 1-stop | 32 | 24 | 19 |  | MEDIUM@36,SOFT (18.34) |
| lap-time tyre costs | hamilton: best 1-stop | 64 | 19 | 14 |  | MEDIUM@36,SOFT (19.20) |
| lap-time tyre costs | hamilton: best 1-stop | 128 | 14 | 12 |  | MEDIUM@36,SOFT (18.20) |
| lap-time tyre costs | hamilton: best 1-stop | 256 | 12 | 9 |  | MEDIUM@25,SOFT (17.68) |
| lap-time tyre costs | hamilton: best 2-stop | 32 | 34 | 34 |  | MEDIUM@22,SOFT@43,SOFT (17.94) |
| lap-time tyre costs | hamilton: best 2-stop | 64 | 34 | 33 |  | MEDIUM@22,SOFT@47,SOFT (18.88) |
| lap-time tyre costs | hamilton: best 2-stop | 128 | 33 | 28 |  | MEDIUM@22,SOFT@47,SOFT (17.90) |
| lap-time tyre costs | hamilton: best 2-stop | 256 | 28 | 19 |  | MEDIUM@22,SOFT@47,SOFT (17.36) |
| lap-time tyre costs | both cars | 64 | 16 | 16 |  | MEDIUM@32,SOFT / MEDIUM@36,SOFT (32.91) |
| lap-time tyre costs | both cars | 128 | 16 | 16 |  | MEDIUM@32,SOFT / MEDIUM@36,SOFT (32.25) |
| lap-time tyre costs | both cars | 256 | 16 | 11 |  | MEDIUM@36,SOFT / MEDIUM@32,SOFT (31.32) |
| plan-choice tyre costs | leclerc: screen | 16 | 552 | 211 |  | MEDIUM@29,HARD (14.06) |
| plan-choice tyre costs | leclerc: screen | 32 | 211 | 116 |  | MEDIUM@22,HARD@43,HARD (12.81) |
| plan-choice tyre costs | leclerc: screen | 64 | 116 | 58 |  | MEDIUM@22,HARD@43,HARD (13.16) |
| plan-choice tyre costs | leclerc: screen | 128 | 58 | 21 |  | SOFT@22,HARD@43,HARD (13.39) |
| plan-choice tyre costs | leclerc: screen | 256 | 21 | 17 |  | MEDIUM@22,HARD@50,HARD (12.82) |
| plan-choice tyre costs | leclerc: stop laps | 64 | 49 | 44 |  | SOFT@19,HARD@46,HARD (13.27) |
| plan-choice tyre costs | leclerc: stop laps | 128 | 44 | 29 |  | SOFT@19,HARD@46,HARD (13.60) |
| plan-choice tyre costs | leclerc: stop laps | 256 | 29 | 25 |  | SOFT@19,HARD@46,HARD (12.98) |
| plan-choice tyre costs | leclerc: contingency rules | 64 | 41 | 35 |  | SOFT@19,HARD@46,HARD (13.34) |
| plan-choice tyre costs | leclerc: contingency rules | 128 | 35 | 27 |  | SOFT@19,HARD@46,HARD (13.64) |
| plan-choice tyre costs | leclerc: contingency rules | 256 | 27 | 27 |  | SOFT@19,HARD@46,HARD (12.98) |
| plan-choice tyre costs | leclerc: best 1-stop | 32 | 24 | 12 |  | MEDIUM@29,HARD (12.50) |
| plan-choice tyre costs | leclerc: best 1-stop | 64 | 12 | 7 |  | MEDIUM@36,HARD (12.42) |
| plan-choice tyre costs | leclerc: best 1-stop | 128 | 7 | 5 |  | MEDIUM@36,HARD (12.77) |
| plan-choice tyre costs | leclerc: best 1-stop | 256 | 5 | 2 |  | MEDIUM@29,HARD (12.41) |
| plan-choice tyre costs | leclerc: best 2-stop | 32 | 47 | 44 |  | SOFT@19,HARD@47,HARD (13.12) |
| plan-choice tyre costs | leclerc: best 2-stop | 64 | 44 | 42 |  | SOFT@19,HARD@46,HARD (13.27) |
| plan-choice tyre costs | leclerc: best 2-stop | 128 | 42 | 28 |  | SOFT@19,HARD@46,HARD (13.60) |
| plan-choice tyre costs | leclerc: best 2-stop | 256 | 28 | 24 |  | SOFT@19,HARD@46,HARD (12.98) |
| plan-choice tyre costs | hamilton: screen | 16 | 552 | 292 |  | MEDIUM@15,HARD@36,HARD (13.81) |
| plan-choice tyre costs | hamilton: screen | 32 | 292 | 125 |  | MEDIUM@15,HARD@43,HARD (15.09) |
| plan-choice tyre costs | hamilton: screen | 64 | 125 | 72 |  | MEDIUM@15,HARD@43,HARD (16.89) |
| plan-choice tyre costs | hamilton: screen | 128 | 72 | 42 |  | SOFT@15,HARD@43,HARD (15.81) |
| plan-choice tyre costs | hamilton: screen | 256 | 42 | 24 |  | MEDIUM@22,HARD@50,HARD (15.28) |
| plan-choice tyre costs | hamilton: stop laps | 64 | 56 | 56 |  | MEDIUM@15,HARD@43,HARD (16.89) |
| plan-choice tyre costs | hamilton: stop laps | 128 | 56 | 46 | 5 | MEDIUM@22,HARD@46,HARD (15.88) |
| plan-choice tyre costs | hamilton: stop laps | 256 | 46 | 40 |  | MEDIUM@22,HARD@46,HARD (15.30) |
| plan-choice tyre costs | hamilton: contingency rules | 64 | 56 | 50 |  | MEDIUM@15,HARD@43,HARD (16.89) |
| plan-choice tyre costs | hamilton: contingency rules | 128 | 50 | 36 |  | MEDIUM@22,HARD@46,HARD (16.09) |
| plan-choice tyre costs | hamilton: contingency rules | 256 | 36 | 31 |  | MEDIUM@22,HARD@46,HARD (15.41) |
| plan-choice tyre costs | hamilton: best 1-stop | 32 | 24 | 14 |  | MEDIUM@29,HARD (14.78) |
| plan-choice tyre costs | hamilton: best 1-stop | 64 | 14 | 5 |  | MEDIUM@36,HARD (16.39) |
| plan-choice tyre costs | hamilton: best 1-stop | 128 | 5 | 3 |  | MEDIUM@29,HARD (15.51) |
| plan-choice tyre costs | hamilton: best 1-stop | 256 | 3 | 2 |  | MEDIUM@29,HARD (15.11) |
| plan-choice tyre costs | hamilton: best 2-stop | 32 | 72 | 69 |  | MEDIUM@19,HARD@40,HARD (15.19) |
| plan-choice tyre costs | hamilton: best 2-stop | 64 | 69 | 68 |  | MEDIUM@15,HARD@43,HARD (16.89) |
| plan-choice tyre costs | hamilton: best 2-stop | 128 | 68 | 46 | 8 | MEDIUM@22,HARD@46,HARD (15.88) |
| plan-choice tyre costs | hamilton: best 2-stop | 256 | 46 | 38 |  | MEDIUM@22,HARD@46,HARD (15.30) |
| plan-choice tyre costs | both cars | 64 | 16 | 16 |  | SOFT@19,HARD@46,HARD / SOFT@15,HARD@46,HARD (29.67) |
| plan-choice tyre costs | both cars | 128 | 16 | 8 |  | SOFT@19,HARD@46,HARD / MEDIUM@22,HARD@46,HARD (29.16) |
| plan-choice tyre costs | both cars | 256 | 8 | 7 |  | SOFT@19,HARD@46,HARD / MEDIUM@22,HARD@46,HARD (28.07) |

A plan is dropped when it is worse than the best so far at 99% confidence, and no better on points, wins or podiums. The search's own values are optimistic, because the best is picked for them; the final evaluation uses new random numbers for that reason.

## Graphs

Drawn by `uv run f1sim plot ID` (Stage 7b, D-060).

![Strategies against the model plan, under both sets of tyre costs](2026-19-rodriguez-strategies.png)
