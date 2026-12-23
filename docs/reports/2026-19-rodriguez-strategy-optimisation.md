<!-- Written by: uv run f1sim optimise --event 2026-19-rodriguez --manual templates/strategies/one_stop_early.yaml templates/strategies/two_stop.yaml templates/strategies/soft_finish.yaml -n 1000 --seed 20261223 (Stage 6b, D-057; repeated in Stage 7b with the fuller header, every number the same). 6 and 8 workers give the same numbers. -->

# Strategy optimisation: Mexico City Grand Prix (2026-19-rodriguez, 71 laps)

- **Data:** snapshot 2026@20261112T160030Z-6be25813, the race-start view (only what was known before the start)
- **Model:** v5b (the current model), engine stage5d-weather; each rival draws its plan and runs the contingency rules (D-057)
- **Regulations in force:** Section A Issue 03, Section B Issue 09, Section C Issue 21, Section F Issue 11
- **Scenario:** normal: the model as estimated
- **Parameters:** 149, of which 88% are estimated or assumed (18 measured, 101 estimated, 30 assumed)
- **Tyre sets:** not known: every stint is assumed to have a new set
- **Run time:** inputs 18 s, search and evaluation 348 s (6 worker(s))
- **Stored as:** `20261223T130534Z-2026-19-rodriguez-4f3a1735`
- **Objective:** 1 x points (both cars together); every objective is reported separately below
- **Search:** master seed 20261223, 168,192 races in all
- **Final evaluation:** 1,000 simulations per strategy on new random numbers (seed 3041576551), the same for every strategy; intervals at 95%

## Result

- **Under the lap-time tyre costs, the best is L2** (MEDIUM@36,SOFT / MEDIUM@33,SOFT): +6.70 [+6.31, +7.10] team points against the model plan, distinguishable from zero; +5.71 [+5.22, +6.20] against soft-finish, the best manual strategy, distinguishable from zero (soft-finish is followed exactly, without the contingency rules the others have).
  - **Treat this gain with suspicion.** The rivals plan as real teams did, which is not what these tyre costs reward. The gain assumes every rival is wrong about its own tyres.
  - Best two-stop (L5) against best one-stop (L4): -0.56 [-0.77, -0.36] team points, distinguishable from zero.
  - The contingency rules alone are worth +3.96 [+3.42, +4.49] team points to the model plan.
- **Under the plan-choice tyre costs, the best is P2** (MEDIUM@26,HARD@50,HARD / MEDIUM@22,HARD@43,HARD): +0.33 [+0.07, +0.58] team points against the model plan, distinguishable from zero; +5.27 [+4.78, +5.75] against one-stop-early, the best manual strategy, distinguishable from zero.
  - Best two-stop (P2) against best one-stop (P4): +0.33 [+0.09, +0.58] team points, distinguishable from zero. **This edge is not reliable:** the engine charges about 1 s of traffic for an extra stop, and teams behave as if it costs 34 s beyond the pit loss.
  - The contingency rules alone are worth +4.38 [+3.91, +4.85] team points to the model plan.
- **The two sets of tyre costs disagree.** Which plan is best depends on how fast softs wear, which the data do not settle (R-27). The smallest worst-case loss, measured from the best under each set, is 4.67 points (L5), then 5.03 points (P2), then 5.19 points (P1).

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
| L1 | optimised, lap-time tyre costs | leclerc | MEDIUM@32,SOFT | SC stop from 8 laps; VSC stop within 5; late SC: SOFT in the last 15; red-flag change |
| L1 | optimised, lap-time tyre costs | hamilton | MEDIUM@33,SOFT | SC stop from 8 laps; VSC stop within 12; late SC: SOFT in the last 15; red-flag change |
| L2 | optimised, lap-time tyre costs | leclerc | MEDIUM@36,SOFT | SC stop from 8 laps; VSC stop within 12; late SC: SOFT in the last 15; red-flag change |
| L2 | optimised, lap-time tyre costs | hamilton | MEDIUM@33,SOFT | SC stop from 8 laps; VSC stop within 12; late SC: SOFT in the last 15; red-flag change |
| L3 | optimised, lap-time tyre costs | leclerc | MEDIUM@32,SOFT | SC stop from 8 laps; VSC stop within 5; late SC: SOFT in the last 15; red-flag change |
| L3 | optimised, lap-time tyre costs | hamilton | MEDIUM@39,SOFT | SC stop from 8 laps; VSC stop within 5; late SC: SOFT in the last 15; red-flag change |
| L4 | optimised, lap-time tyre costs | leclerc | MEDIUM@32,SOFT | SC stop from 8 laps; VSC stop within 5; late SC: SOFT in the last 15; red-flag change |
| L4 | optimised, lap-time tyre costs | hamilton | MEDIUM@26,SOFT | SC stop from 8 laps; VSC stop within 5; late SC: SOFT in the last 15; red-flag change |
| L5 | optimised, lap-time tyre costs | leclerc | MEDIUM@22,SOFT@46,SOFT | SC stop from 8 laps; VSC stop within 5; late SC: SOFT in the last 15; red-flag change |
| L5 | optimised, lap-time tyre costs | hamilton | SOFT@29,MEDIUM@43,SOFT | SC stop from 8 laps; VSC stop within 5; late SC: SOFT in the last 15; red-flag change |
| P1 | optimised, plan-choice tyre costs | leclerc | MEDIUM@26,HARD@50,HARD | SC stop from 8 laps; VSC stop within 12; late SC: SOFT in the last 15; red-flag change |
| P1 | optimised, plan-choice tyre costs | hamilton | MEDIUM@22,HARD@53,HARD | SC stop from 8 laps; VSC stop within 12; late SC: SOFT in the last 15; red-flag change |
| P2 | optimised, plan-choice tyre costs | leclerc | MEDIUM@26,HARD@50,HARD | SC stop from 8 laps; VSC stop within 12; late SC: SOFT in the last 15; red-flag change |
| P2 | optimised, plan-choice tyre costs | hamilton | MEDIUM@22,HARD@43,HARD | SC stop from 8 laps; VSC stop within 12; late SC: SOFT in the last 15; red-flag change |
| P3 | optimised, plan-choice tyre costs | leclerc | MEDIUM@25,HARD@46,HARD | SC stop from 8 laps; VSC stop within 12; late SC: SOFT in the last 15; red-flag change |
| P3 | optimised, plan-choice tyre costs | hamilton | MEDIUM@22,HARD@53,HARD | SC stop from 8 laps; VSC stop within 12; late SC: SOFT in the last 15; red-flag change |
| P4 | optimised, plan-choice tyre costs | leclerc | MEDIUM@29,HARD | SC stop from 8 laps; VSC stop within 12; late SC: SOFT in the last 15; red-flag change |
| P4 | optimised, plan-choice tyre costs | hamilton | MEDIUM@36,HARD | SC stop from 8 laps; VSC stop within 12; late SC: SOFT in the last 15; red-flag change |

## Under the lap-time tyre costs

| Strategy | team points | against the reference | points, 10th percentile | P(either car wins) | P(either car on the podium) | P(both classified) | leclerc points | hamilton points | below the best | Pareto front |
|---|---|---|---|---|---|---|---|---|---|---|
| L2 | 30.84 [30.14, 31.54] | **+6.70 [+6.31, +7.10]** | 15.00 [15.00, 18.00] | 56.3% [53.2, 59.4] | 88.2% [86.2, 90.2] | 74.6% [71.9, 77.3] | 14.62 [14.12, 15.11] | 16.22 [15.69, 16.75] | 0.00 | yes |
| L1 | 30.81 [30.11, 31.52] | **+6.68 [+6.28, +7.07]** | 15.00 [15.00, 18.00] | 56.4% [53.3, 59.5] | 88.1% [86.1, 90.1] | 74.6% [71.9, 77.3] | 14.59 [14.10, 15.09] | 16.22 [15.69, 16.75] | 0.03 | yes |
| L3 | 30.77 [30.07, 31.47] | **+6.63 [+6.24, +7.03]** | 15.00 [15.00, 17.00] | 56.1% [53.0, 59.2] | 88.1% [86.1, 90.1] | 74.6% [71.9, 77.3] | 14.62 [14.12, 15.12] | 16.15 [15.62, 16.68] | 0.07 |  |
| L4 | 30.74 [30.03, 31.44] | **+6.60 [+6.21, +6.99]** | 15.00 [15.00, 18.00] | 56.1% [53.0, 59.2] | 87.7% [85.7, 89.7] | 74.6% [71.9, 77.3] | 14.65 [14.15, 15.15] | 16.09 [15.56, 16.61] | 0.10 |  |
| L5 | 30.17 [29.46, 30.88] | **+6.04 [+5.62, +6.45]** | 15.00 [12.00, 15.00] | 54.8% [51.7, 57.9] | 85.5% [83.3, 87.7] | 74.6% [71.9, 77.3] | 14.43 [13.92, 14.94] | 15.74 [15.22, 16.27] | 0.67 |  |
| P2 | 25.81 [25.10, 26.53] | **+1.68 [+1.35, +2.00]** | 10.00 [10.00, 12.00] | 35.7% [32.7, 38.7] | 73.5% [70.8, 76.2] | 74.6% [71.9, 77.3] | 12.14 [11.66, 12.62] | 13.67 [13.16, 14.18] | 5.03 |  |
| P1 | 25.65 [24.93, 26.37] | **+1.51 [+1.17, +1.86]** | 10.00 [10.00, 11.90] | 34.8% [31.8, 37.8] | 72.0% [69.2, 74.8] | 74.6% [71.9, 77.3] | 12.16 [11.68, 12.64] | 13.49 [12.97, 14.00] | 5.19 |  |
| P3 | 25.62 [24.90, 26.34] | **+1.49 [+1.15, +1.82]** | 10.00 [10.00, 12.00] | 34.7% [31.7, 37.7] | 71.9% [69.1, 74.7] | 74.6% [71.9, 77.3] | 12.09 [11.62, 12.57] | 13.53 [13.02, 14.04] | 5.22 |  |
| soft-finish | 25.13 [24.35, 25.90] | **+0.99 [+0.46, +1.52]** | 8.00 [6.43, 10.00] | 34.2% [31.3, 37.1] | 68.2% [65.3, 71.1] | 74.6% [71.9, 77.3] | 11.80 [11.31, 12.29] | 13.33 [12.81, 13.85] | 5.71 |  |
| P4 | 24.44 [23.73, 25.15] | **+0.30 [+0.18, +0.42]** | 10.00 [8.00, 10.00] | 30.1% [27.3, 32.9] | 68.6% [65.7, 71.5] | 74.6% [71.9, 77.3] | 10.92 [10.47, 11.37] | 13.52 [13.01, 14.03] | 6.40 |  |
| model plan | 24.14 [23.43, 24.85] | – | 10.00 [8.00, 10.00] | 28.2% [25.4, 31.0] | 66.8% [63.9, 69.7] | 74.6% [71.9, 77.3] | 11.16 [10.71, 11.62] | 12.97 [12.47, 13.47] | 6.70 |  |
| two-stop | 21.65 [20.89, 22.41] | **-2.48 [-3.01, -1.96]** | 6.00 [4.00, 6.00] | 24.8% [22.1, 27.5] | 56.8% [53.7, 59.9] | 74.6% [71.9, 77.3] | 9.91 [9.45, 10.38] | 11.74 [11.23, 12.25] | 9.19 |  |
| model plan, no rules | 20.18 [19.41, 20.95] | **-3.96 [-4.49, -3.42]** | 3.00 [2.00, 4.00] | 20.1% [17.6, 22.6] | 50.6% [47.5, 53.7] | 74.6% [71.9, 77.3] | 9.29 [8.83, 9.74] | 10.90 [10.39, 11.40] | 10.66 |  |
| one-stop-early | 17.62 [16.86, 18.38] | **-6.51 [-7.07, -5.96]** | 1.00 [1.00, 2.00] | 15.1% [12.9, 17.3] | 42.3% [39.2, 45.4] | 74.6% [71.9, 77.3] | 8.04 [7.60, 8.48] | 9.58 [9.10, 10.07] | 13.22 |  |

Differences are taken simulation by simulation; **bold** excludes zero. The Pareto front holds the strategies no other one matches or beats on all of: expected constructors' points, points, 10th percentile, P(either car wins), P(either car on the podium) (point estimates).

Where the time goes (means over simulations):

| Strategy | Car | stops | pit (s) | tyres (s) | traffic (s) | neutralisations (s) | points vs reference: races with a neutralisation | races without |
|---|---|---|---|---|---|---|---|---|
| model plan | leclerc | 0.98 | 16.9 | 57.9 | 4.6 | 157.1 | +0.00 | +0.00 |
| model plan | hamilton | 0.98 | 16.8 | 58.0 | 3.1 | 157.9 | +0.00 | +0.00 |
| one-stop-early | leclerc | 0.94 | 17.7 | 68.7 | 6.2 | 156.1 | -3.24 | -1.41 |
| one-stop-early | hamilton | 0.94 | 17.7 | 68.7 | 4.5 | 157.2 | -3.51 | -1.51 |
| two-stop | leclerc | 1.83 | 38.4 | 33.6 | 12.1 | 156.4 | -1.33 | -0.05 |
| two-stop | hamilton | 1.83 | 38.2 | 33.6 | 10.0 | 157.7 | -1.34 | +0.39 |
| soft-finish | leclerc | 0.90 | 18.8 | 41.8 | 9.0 | 160.5 | +0.53 | +2.20 |
| soft-finish | hamilton | 0.90 | 18.7 | 41.9 | 7.4 | 161.7 | +0.26 | +1.80 |
| model plan, no rules | leclerc | 0.92 | 19.1 | 56.4 | 7.6 | 159.0 | -2.00 | +0.00 |
| model plan, no rules | hamilton | 0.92 | 19.3 | 56.5 | 6.1 | 159.8 | -2.21 | +0.00 |
| L1 | leclerc | 0.97 | 16.2 | 34.5 | 4.5 | 160.3 | +3.47 | +2.77 |
| L1 | hamilton | 0.96 | 15.5 | 34.8 | 3.0 | 161.4 | +3.30 | +2.49 |
| L2 | leclerc | 0.96 | 15.4 | 35.5 | 4.5 | 160.3 | +3.52 | +2.52 |
| L2 | hamilton | 0.96 | 15.5 | 34.8 | 2.9 | 161.5 | +3.30 | +2.49 |
| L3 | leclerc | 0.97 | 16.2 | 34.5 | 4.6 | 160.3 | +3.50 | +2.84 |
| L3 | hamilton | 0.94 | 15.4 | 37.2 | 2.8 | 160.4 | +3.24 | +2.23 |
| L4 | leclerc | 0.97 | 16.2 | 34.5 | 4.6 | 160.3 | +3.52 | +2.97 |
| L4 | hamilton | 1.00 | 17.2 | 33.8 | 3.3 | 161.3 | +3.15 | +2.62 |
| L5 | leclerc | 1.83 | 32.6 | 20.9 | 6.3 | 157.4 | +3.37 | +1.75 |
| L5 | hamilton | 1.81 | 32.5 | 21.1 | 3.9 | 159.4 | +2.83 | +1.87 |
| P1 | leclerc | 1.79 | 30.4 | 39.2 | 5.9 | 156.1 | +1.06 | +0.08 |
| P1 | hamilton | 1.75 | 29.6 | 42.5 | 4.4 | 156.2 | +0.58 | -0.54 |
| P2 | leclerc | 1.79 | 30.4 | 39.2 | 6.0 | 156.2 | +1.05 | -0.08 |
| P2 | hamilton | 1.83 | 31.4 | 40.4 | 4.7 | 156.1 | +0.74 | -0.02 |
| P3 | leclerc | 1.83 | 31.3 | 38.9 | 6.1 | 155.8 | +0.99 | +0.00 |
| P3 | hamilton | 1.75 | 29.6 | 42.5 | 4.3 | 156.4 | +0.62 | -0.43 |
| P4 | leclerc | 0.99 | 16.3 | 58.9 | 4.7 | 156.8 | -0.25 | -0.15 |
| P4 | hamilton | 0.95 | 15.2 | 56.8 | 2.9 | 158.3 | +0.52 | +0.97 |

## Under the plan-choice tyre costs

| Strategy | team points | against the reference | points, 10th percentile | P(either car wins) | P(either car on the podium) | P(both classified) | leclerc points | hamilton points | below the best | Pareto front |
|---|---|---|---|---|---|---|---|---|---|---|
| P2 | 27.50 [26.77, 28.23] | **+0.33 [+0.07, +0.58]** | 12.00 [10.00, 12.00] | 42.9% [39.8, 46.0] | 78.0% [75.4, 80.6] | 74.6% [71.9, 77.3] | 12.95 [12.46, 13.45] | 14.55 [14.03, 15.07] | 0.00 | yes |
| P3 | 27.48 [26.75, 28.20] | **+0.30 [+0.04, +0.56]** | 12.00 [12.00, 12.00] | 42.4% [39.3, 45.5] | 77.5% [74.9, 80.1] | 74.6% [71.9, 77.3] | 12.84 [12.35, 13.33] | 14.63 [14.11, 15.16] | 0.03 |  |
| P1 | 27.46 [26.73, 28.19] | **+0.29 [+0.01, +0.56]** | 12.00 [10.00, 12.00] | 42.7% [39.6, 45.8] | 77.3% [74.7, 79.9] | 74.6% [71.9, 77.3] | 12.86 [12.37, 13.35] | 14.61 [14.08, 15.13] | 0.04 |  |
| model plan | 27.18 [26.45, 27.90] | – | 12.00 [10.00, 12.00] | 40.2% [37.2, 43.2] | 76.4% [73.8, 79.0] | 74.6% [71.9, 77.3] | 12.70 [12.22, 13.17] | 14.48 [13.97, 15.00] | 0.33 |  |
| P4 | 27.17 [26.45, 27.89] | -0.01 [-0.11, +0.09] | 12.00 [10.00, 12.00] | 40.5% [37.5, 43.5] | 76.9% [74.3, 79.5] | 74.6% [71.9, 77.3] | 12.57 [12.10, 13.05] | 14.60 [14.07, 15.12] | 0.33 |  |
| L5 | 22.84 [22.10, 23.57] | **-4.34 [-4.71, -3.97]** | 7.00 [6.00, 8.00] | 26.3% [23.6, 29.0] | 62.4% [59.4, 65.4] | 74.6% [71.9, 77.3] | 10.67 [10.20, 11.15] | 12.16 [11.66, 12.66] | 4.67 |  |
| model plan, no rules | 22.80 [22.02, 23.58] | **-4.38 [-4.85, -3.91]** | 6.00 [4.00, 7.00] | 27.7% [24.9, 30.5] | 60.1% [57.1, 63.1] | 74.6% [71.9, 77.3] | 10.61 [10.13, 11.08] | 12.19 [11.68, 12.71] | 4.70 |  |
| one-stop-early | 22.24 [21.45, 23.02] | **-4.94 [-5.42, -4.46]** | 4.90 [4.00, 6.00] | 25.7% [23.0, 28.4] | 58.7% [55.6, 61.8] | 74.6% [71.9, 77.3] | 10.35 [9.88, 10.82] | 11.89 [11.37, 12.40] | 5.27 |  |
| two-stop | 21.28 [20.53, 22.03] | **-5.90 [-6.43, -5.37]** | 6.00 [4.00, 6.00] | 23.0% [20.4, 25.6] | 53.7% [50.6, 56.8] | 74.6% [71.9, 77.3] | 9.84 [9.38, 10.30] | 11.44 [10.94, 11.94] | 6.22 |  |
| L3 | 18.49 [17.72, 19.26] | **-8.69 [-9.26, -8.12]** | 2.00 [1.00, 3.00] | 18.9% [16.5, 21.3] | 47.1% [44.0, 50.2] | 74.6% [71.9, 77.3] | 8.08 [7.63, 8.53] | 10.41 [9.90, 10.91] | 9.01 |  |
| L2 | 18.08 [17.31, 18.85] | **-9.10 [-9.68, -8.51]** | 2.00 [1.00, 3.00] | 17.8% [15.4, 20.2] | 44.2% [41.1, 47.3] | 74.6% [71.9, 77.3] | 8.58 [8.11, 9.04] | 9.50 [9.01, 9.99] | 9.42 |  |
| L1 | 17.76 [17.00, 18.53] | **-9.41 [-9.99, -8.83]** | 2.00 [1.00, 2.00] | 16.7% [14.4, 19.0] | 44.0% [40.9, 47.1] | 74.6% [71.9, 77.3] | 8.20 [7.75, 8.65] | 9.56 [9.08, 10.05] | 9.74 |  |
| soft-finish | 17.32 [16.56, 18.07] | **-9.86 [-10.44, -9.28]** | 2.00 [1.00, 2.00] | 14.0% [11.8, 16.2] | 40.6% [37.6, 43.6] | 74.6% [71.9, 77.3] | 7.89 [7.46, 8.32] | 9.43 [8.95, 9.91] | 10.19 |  |
| L4 | 16.75 [16.01, 17.50] | **-10.42 [-11.01, -9.83]** | 1.00 [1.00, 2.00] | 14.3% [12.1, 16.5] | 40.3% [37.3, 43.3] | 74.6% [71.9, 77.3] | 8.47 [8.01, 8.93] | 8.28 [7.82, 8.75] | 10.75 |  |

Differences are taken simulation by simulation; **bold** excludes zero. The Pareto front holds the strategies no other one matches or beats on all of: expected constructors' points, points, 10th percentile, P(either car wins), P(either car on the podium) (point estimates).

Where the time goes (means over simulations):

| Strategy | Car | stops | pit (s) | tyres (s) | traffic (s) | neutralisations (s) | points vs reference: races with a neutralisation | races without |
|---|---|---|---|---|---|---|---|---|
| model plan | leclerc | 0.98 | 16.9 | 45.2 | 4.8 | 158.2 | +0.00 | +0.00 |
| model plan | hamilton | 0.98 | 16.8 | 45.3 | 3.1 | 159.2 | +0.00 | +0.00 |
| one-stop-early | leclerc | 0.94 | 17.7 | 50.4 | 6.9 | 158.0 | -2.47 | -0.39 |
| one-stop-early | hamilton | 0.94 | 17.7 | 50.4 | 5.0 | 159.4 | -2.73 | -0.46 |
| two-stop | leclerc | 1.83 | 38.4 | 29.9 | 12.3 | 156.8 | -2.99 | -0.75 |
| two-stop | hamilton | 1.83 | 38.1 | 29.9 | 10.3 | 158.2 | -3.18 | -0.90 |
| soft-finish | leclerc | 0.90 | 18.8 | 62.8 | 9.2 | 156.7 | -4.96 | -2.43 |
| soft-finish | hamilton | 0.90 | 18.7 | 62.9 | 7.6 | 157.7 | -5.24 | -2.11 |
| model plan, no rules | leclerc | 0.92 | 19.1 | 46.3 | 8.4 | 159.4 | -2.22 | +0.00 |
| model plan, no rules | hamilton | 0.92 | 19.3 | 46.4 | 7.0 | 160.3 | -2.44 | +0.00 |
| L1 | leclerc | 0.97 | 16.2 | 75.0 | 5.1 | 154.9 | -4.56 | -3.54 |
| L1 | hamilton | 0.96 | 15.5 | 75.9 | 3.5 | 156.1 | -5.05 | -2.95 |
| L2 | leclerc | 0.96 | 15.4 | 74.2 | 4.9 | 155.2 | -4.23 | -2.38 |
| L2 | hamilton | 0.96 | 15.5 | 75.9 | 3.6 | 156.1 | -5.10 | -3.20 |
| L3 | leclerc | 0.97 | 16.2 | 75.0 | 5.2 | 154.9 | -4.67 | -3.67 |
| L3 | hamilton | 0.94 | 15.4 | 72.9 | 3.5 | 155.9 | -4.20 | -2.15 |
| L4 | leclerc | 0.97 | 16.2 | 75.0 | 5.1 | 155.1 | -4.32 | -2.80 |
| L4 | hamilton | 1.00 | 17.2 | 80.4 | 4.3 | 155.1 | -6.23 | -5.69 |
| L5 | leclerc | 1.83 | 32.6 | 41.7 | 7.7 | 155.1 | -2.08 | -1.10 |
| L5 | hamilton | 1.81 | 32.5 | 44.4 | 5.2 | 155.1 | -2.25 | -3.36 |
| P1 | leclerc | 1.79 | 30.4 | 30.4 | 6.0 | 156.5 | +0.22 | -0.66 |
| P1 | hamilton | 1.75 | 29.6 | 31.4 | 4.4 | 157.5 | +0.19 | -0.84 |
| P2 | leclerc | 1.79 | 30.4 | 30.4 | 6.0 | 156.8 | +0.31 | -0.62 |
| P2 | hamilton | 1.83 | 31.4 | 29.9 | 4.9 | 157.1 | +0.12 | -0.77 |
| P3 | leclerc | 1.83 | 31.3 | 29.9 | 6.4 | 156.1 | +0.21 | -0.84 |
| P3 | hamilton | 1.75 | 29.6 | 31.4 | 4.4 | 157.7 | +0.21 | -0.74 |
| P4 | leclerc | 0.99 | 16.3 | 45.4 | 5.0 | 158.3 | -0.11 | -0.36 |
| P4 | hamilton | 0.95 | 15.2 | 47.0 | 3.0 | 158.8 | +0.13 | -0.08 |

## Stop windows

Laps the search could not tell apart from each car's best plan (teammate on the reference plan). The exact lap matters less than being inside the window.

| Tyre costs | Car | Plan | Windows |
|---|---|---|---|
| lap-time tyre costs | leclerc | MEDIUM@32,SOFT | stop 1: laps 29–36 |
| lap-time tyre costs | hamilton | MEDIUM@26,SOFT | stop 1: laps 22–39 |
| plan-choice tyre costs | leclerc | MEDIUM@26,HARD@50,HARD | stop 1: laps 15–32, stop 2: laps 36–57 |
| plan-choice tyre costs | hamilton | MEDIUM@22,HARD@43,HARD | stop 1: laps 15–29, stop 2: laps 40–57 |

## What an extra stop costs in the engine (R-27)

- **Lap-time tyre costs:** splitting the reference's last stint in two costs each car 1.2 s in traffic per extra stop, and changes its points by +1.11.
- **Plan-choice tyre costs:** splitting the reference's last stint in two costs each car 0.9 s in traffic per extra stop, and changes its points by +0.10.
- **Teams behave as if a stop costs 34 s** beyond its pit loss (the plan-choice fit). Whatever the engine's traffic does not reproduce makes extra stops look too cheap here.

## The search

| Tyre costs | Phase | Simulations each | Plans in | Kept | Cut by the budget | Best so far (search seed) |
|---|---|---|---|---|---|---|
| lap-time tyre costs | leclerc: screen | 16 | 552 | 113 |  | SOFT@43,MEDIUM (19.06) |
| lap-time tyre costs | leclerc: screen | 32 | 113 | 36 |  | MEDIUM@36,SOFT (16.75) |
| lap-time tyre costs | leclerc: screen | 64 | 36 | 17 |  | MEDIUM@36,SOFT (16.25) |
| lap-time tyre costs | leclerc: screen | 128 | 17 | 13 |  | MEDIUM@36,SOFT (16.20) |
| lap-time tyre costs | leclerc: screen | 256 | 13 | 5 |  | MEDIUM@29,SOFT (15.60) |
| lap-time tyre costs | leclerc: stop laps | 64 | 19 | 19 |  | MEDIUM@36,SOFT (16.25) |
| lap-time tyre costs | leclerc: stop laps | 128 | 19 | 16 |  | MEDIUM@32,SOFT (16.27) |
| lap-time tyre costs | leclerc: stop laps | 256 | 16 | 6 |  | MEDIUM@32,SOFT (15.69) |
| lap-time tyre costs | leclerc: contingency rules | 64 | 22 | 16 |  | MEDIUM@36,SOFT (16.25) |
| lap-time tyre costs | leclerc: contingency rules | 128 | 16 | 16 |  | MEDIUM@32,SOFT (16.27) |
| lap-time tyre costs | leclerc: contingency rules | 256 | 16 | 14 |  | MEDIUM@32,SOFT (15.69) |
| lap-time tyre costs | leclerc: best 1-stop | 32 | 24 | 18 |  | MEDIUM@36,SOFT (16.75) |
| lap-time tyre costs | leclerc: best 1-stop | 64 | 18 | 9 |  | MEDIUM@36,SOFT (16.25) |
| lap-time tyre costs | leclerc: best 1-stop | 128 | 9 | 7 |  | MEDIUM@32,SOFT (16.27) |
| lap-time tyre costs | leclerc: best 1-stop | 256 | 7 | 4 |  | MEDIUM@32,SOFT (15.69) |
| lap-time tyre costs | leclerc: best 2-stop | 32 | 28 | 28 |  | MEDIUM@22,SOFT@46,SOFT (16.41) |
| lap-time tyre costs | leclerc: best 2-stop | 64 | 28 | 25 |  | MEDIUM@22,SOFT@46,SOFT (16.06) |
| lap-time tyre costs | leclerc: best 2-stop | 128 | 25 | 20 |  | MEDIUM@22,SOFT@46,SOFT (16.05) |
| lap-time tyre costs | leclerc: best 2-stop | 256 | 20 | 14 |  | MEDIUM@22,SOFT@46,SOFT (15.38) |
| lap-time tyre costs | hamilton: screen | 16 | 552 | 375 | 23 | HARD@22,SOFT (16.19) |
| lap-time tyre costs | hamilton: screen | 32 | 375 | 97 |  | MEDIUM@22,SOFT (17.16) |
| lap-time tyre costs | hamilton: screen | 64 | 97 | 52 |  | MEDIUM@22,SOFT (18.48) |
| lap-time tyre costs | hamilton: screen | 128 | 52 | 26 |  | MEDIUM@22,SOFT (17.81) |
| lap-time tyre costs | hamilton: screen | 256 | 26 | 9 |  | MEDIUM@22,SOFT (17.30) |
| lap-time tyre costs | hamilton: stop laps | 64 | 17 | 17 |  | MEDIUM@22,SOFT (18.48) |
| lap-time tyre costs | hamilton: stop laps | 128 | 17 | 15 |  | MEDIUM@33,SOFT (17.82) |
| lap-time tyre costs | hamilton: stop laps | 256 | 15 | 11 |  | MEDIUM@26,SOFT (17.34) |
| lap-time tyre costs | hamilton: contingency rules | 64 | 27 | 24 |  | MEDIUM@22,SOFT (18.48) |
| lap-time tyre costs | hamilton: contingency rules | 128 | 24 | 21 |  | MEDIUM@33,SOFT (17.82) |
| lap-time tyre costs | hamilton: contingency rules | 256 | 21 | 20 |  | MEDIUM@26,SOFT (17.34) |
| lap-time tyre costs | hamilton: best 1-stop | 32 | 24 | 17 |  | MEDIUM@22,SOFT (17.16) |
| lap-time tyre costs | hamilton: best 1-stop | 64 | 17 | 14 |  | MEDIUM@22,SOFT (18.48) |
| lap-time tyre costs | hamilton: best 1-stop | 128 | 14 | 12 |  | MEDIUM@33,SOFT (17.82) |
| lap-time tyre costs | hamilton: best 1-stop | 256 | 12 | 8 |  | MEDIUM@26,SOFT (17.34) |
| lap-time tyre costs | hamilton: best 2-stop | 32 | 33 | 33 |  | SOFT@15,MEDIUM@43,SOFT (16.56) |
| lap-time tyre costs | hamilton: best 2-stop | 64 | 33 | 31 |  | MEDIUM@15,SOFT@43,SOFT (18.17) |
| lap-time tyre costs | hamilton: best 2-stop | 128 | 31 | 27 |  | HARD@15,SOFT@43,SOFT (17.32) |
| lap-time tyre costs | hamilton: best 2-stop | 256 | 27 | 24 |  | SOFT@29,MEDIUM@43,SOFT (16.89) |
| lap-time tyre costs | both cars | 64 | 12 | 12 |  | MEDIUM@36,SOFT / MEDIUM@22,SOFT (32.14) |
| lap-time tyre costs | both cars | 128 | 12 | 12 |  | MEDIUM@32,SOFT / MEDIUM@33,SOFT (31.76) |
| lap-time tyre costs | both cars | 256 | 12 | 12 |  | MEDIUM@32,SOFT / MEDIUM@33,SOFT (30.84) |
| plan-choice tyre costs | leclerc: screen | 16 | 552 | 248 |  | MEDIUM@29,HARD (13.75) |
| plan-choice tyre costs | leclerc: screen | 32 | 248 | 151 |  | HARD@29,HARD@50,MEDIUM (12.28) |
| plan-choice tyre costs | leclerc: screen | 64 | 151 | 93 | 13 | SOFT@22,HARD@50,HARD (12.80) |
| plan-choice tyre costs | leclerc: screen | 128 | 93 | 35 |  | MEDIUM@22,HARD@50,HARD (13.02) |
| plan-choice tyre costs | leclerc: screen | 256 | 35 | 17 |  | MEDIUM@22,HARD@50,HARD (12.79) |
| plan-choice tyre costs | leclerc: stop laps | 64 | 49 | 47 |  | MEDIUM@25,HARD@47,HARD (13.00) |
| plan-choice tyre costs | leclerc: stop laps | 128 | 47 | 45 |  | MEDIUM@26,HARD@50,HARD (13.12) |
| plan-choice tyre costs | leclerc: stop laps | 256 | 45 | 42 |  | MEDIUM@26,HARD@50,HARD (12.85) |
| plan-choice tyre costs | leclerc: contingency rules | 64 | 58 | 43 |  | MEDIUM@25,HARD@46,HARD (13.22) |
| plan-choice tyre costs | leclerc: contingency rules | 128 | 43 | 37 |  | MEDIUM@26,HARD@50,HARD (13.20) |
| plan-choice tyre costs | leclerc: contingency rules | 256 | 37 | 26 |  | MEDIUM@26,HARD@50,HARD (12.96) |
| plan-choice tyre costs | leclerc: best 1-stop | 32 | 24 | 11 |  | MEDIUM@29,HARD (12.19) |
| plan-choice tyre costs | leclerc: best 1-stop | 64 | 11 | 7 |  | MEDIUM@36,HARD (12.28) |
| plan-choice tyre costs | leclerc: best 1-stop | 128 | 7 | 3 |  | MEDIUM@29,HARD (12.68) |
| plan-choice tyre costs | leclerc: best 1-stop | 256 | 3 | 1 |  | MEDIUM@29,HARD (12.55) |
| plan-choice tyre costs | leclerc: best 2-stop | 32 | 66 | 64 |  | SOFT@19,HARD@53,HARD (12.59) |
| plan-choice tyre costs | leclerc: best 2-stop | 64 | 64 | 60 |  | MEDIUM@25,HARD@47,HARD (13.00) |
| plan-choice tyre costs | leclerc: best 2-stop | 128 | 60 | 46 | 5 | MEDIUM@26,HARD@50,HARD (13.12) |
| plan-choice tyre costs | leclerc: best 2-stop | 256 | 46 | 39 |  | MEDIUM@26,HARD@50,HARD (12.85) |
| plan-choice tyre costs | hamilton: screen | 16 | 552 | 342 |  | MEDIUM@22,HARD@43,HARD (13.06) |
| plan-choice tyre costs | hamilton: screen | 32 | 342 | 169 |  | MEDIUM@22,HARD@43,HARD (14.41) |
| plan-choice tyre costs | hamilton: screen | 64 | 169 | 78 |  | MEDIUM@22,HARD@43,HARD (16.62) |
| plan-choice tyre costs | hamilton: screen | 128 | 78 | 46 | 4 | MEDIUM@15,HARD@43,HARD (15.43) |
| plan-choice tyre costs | hamilton: screen | 256 | 46 | 25 |  | MEDIUM@22,HARD@43,HARD (14.93) |
| plan-choice tyre costs | hamilton: stop laps | 64 | 57 | 56 |  | MEDIUM@19,HARD@43,HARD (16.66) |
| plan-choice tyre costs | hamilton: stop laps | 128 | 56 | 46 | 10 | MEDIUM@15,HARD@43,HARD (15.43) |
| plan-choice tyre costs | hamilton: stop laps | 256 | 46 | 44 |  | MEDIUM@22,HARD@43,HARD (14.93) |
| plan-choice tyre costs | hamilton: contingency rules | 64 | 60 | 53 |  | MEDIUM@19,HARD@43,HARD (16.66) |
| plan-choice tyre costs | hamilton: contingency rules | 128 | 53 | 46 | 2 | MEDIUM@22,HARD@43,HARD (15.51) |
| plan-choice tyre costs | hamilton: contingency rules | 256 | 46 | 39 |  | MEDIUM@22,HARD@43,HARD (14.98) |
| plan-choice tyre costs | hamilton: best 1-stop | 32 | 24 | 12 |  | MEDIUM@29,HARD (14.06) |
| plan-choice tyre costs | hamilton: best 1-stop | 64 | 12 | 5 |  | MEDIUM@36,HARD (16.05) |
| plan-choice tyre costs | hamilton: best 1-stop | 128 | 5 | 3 |  | MEDIUM@36,HARD (15.24) |
| plan-choice tyre costs | hamilton: best 1-stop | 256 | 3 | 2 |  | MEDIUM@36,HARD (14.74) |
| plan-choice tyre costs | hamilton: best 2-stop | 32 | 75 | 70 |  | MEDIUM@19,HARD@43,HARD (14.78) |
| plan-choice tyre costs | hamilton: best 2-stop | 64 | 70 | 70 |  | MEDIUM@19,HARD@43,HARD (16.66) |
| plan-choice tyre costs | hamilton: best 2-stop | 128 | 70 | 46 | 24 | MEDIUM@15,HARD@43,HARD (15.43) |
| plan-choice tyre costs | hamilton: best 2-stop | 256 | 46 | 38 |  | MEDIUM@22,HARD@43,HARD (14.93) |
| plan-choice tyre costs | both cars | 64 | 16 | 16 |  | MEDIUM@25,HARD@46,HARD / MEDIUM@22,HARD@43,HARD (29.30) |
| plan-choice tyre costs | both cars | 128 | 16 | 16 |  | MEDIUM@26,HARD@50,HARD / MEDIUM@22,HARD@53,HARD (28.51) |
| plan-choice tyre costs | both cars | 256 | 16 | 16 |  | MEDIUM@26,HARD@50,HARD / MEDIUM@22,HARD@53,HARD (27.72) |

A plan is dropped when it is worse than the best so far at 99% confidence, and no better on points, wins or podiums. The search's own values are optimistic, because the best is picked for them; the final evaluation uses new random numbers for that reason.

## Graphs

Drawn by `uv run f1sim plot ID` (Stage 7b, D-060).

![Strategies against the model plan, under both sets of tyre costs](2026-19-rodriguez-strategies.png)
