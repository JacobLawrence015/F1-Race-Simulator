<!-- Written by: uv run f1sim simulate --event 2026-19-rodriguez -n 1000 --seed 20261223, then uv run f1sim report ID (Stage 7a, D-058; again with v7b in Stage 8a, D-064). -->

# Race report: Mexico City Grand Prix

- **Event:** Mexico City Grand Prix (`2026-19-rodriguez`), official grid
- **Data snapshot:** `2026@20261112T160030Z-6be25813`
- **Model:** v7b
- **Regulations in force:** Section A Issue 03, Section B Issue 09, Section C Issue 21, Section F Issue 11
- **Simulations:** 1,000, master seed 20261223, parameter uncertainty sampled
- **Scenario:** normal: the model as estimated, with no change (normal.yaml, sha256 3269616f65b5)
- **Parameters:** 149, of which 88% are estimated or assumed (18 measured, 101 estimated, 30 assumed)
- **Plans:** v5b-medium-hard (22 cars)
- **Integrity:** 1,000 of 1,000 races passed every check
- **Experiment:** `20261223T143511Z-2026-19-rodriguez-v7b-4c55d460`, engine stage5d-weather, code git:82036b9 with uncommitted changes

Brackets are 95% intervals for the number of simulations: how far a figure could move with other random numbers. They do not cover what the model leaves out or gets wrong; `docs/MODEL_PERFORMANCE.md` shows how it does on real races.

## Outcomes

| Outcome | LEC (leclerc) | HAM (hamilton) | ferrari together |
|---|---|---|---|
| Average finishing position | 3.77 [3.60, 3.95] | 2.98 [2.80, 3.15] |  |
| Median finishing position | 3 [3, 3] | 2 [2, 2] |  |
| Best finish | P1 (12.7% [10.8, 14.9] of simulations) | P1 (28.0% [25.3, 30.9] of simulations) |  |
| Worst classified finish | P20 (0.2% [0.1, 0.7] of simulations) | P19 (0.1% [0.0, 0.6] of simulations) |  |
| Win | 12.7% [10.8, 14.9] | 28.0% [25.3, 30.9] | 40.7% [37.7, 43.8] either car |
| Podium | 45.8% [42.7, 48.9] | 62.9% [59.9, 65.8] | 78.2% [75.5, 80.6] either car |
| Points | 82.9% [80.4, 85.1] | 85.4% [83.1, 87.5] | 71.5% [68.6, 74.2] both cars |
| Retired or did not start | 16.6% [14.4, 19.0] | 14.2% [12.2, 16.5] | 27.7% [25.0, 30.6] either car |
| Classified | 84.6% [82.2, 86.7] | 87.2% [85.0, 89.1] | 74.5% [71.7, 77.1] both cars |
| Expected points | 12.09 [11.61, 12.57] | 14.95 [14.43, 15.47] | 27.04 [26.32, 27.77] |
| Points, 10th percentile | 0 [0, 0] | 0 [0, 0] | 12 [10, 12] |
| Points, median and 90th percentile |  |  | 27 [25, 27] and 43 [43, 43] |
| Best and worst points |  |  | 43 (17.3% [15.1, 19.8] of simulations); 0 (3.2% [2.3, 4.5] of simulations) |
| Race time, on the lead lap | 1:39:58.14 [1:39:48.23, 1:40:08.04], n = 808 | 1:39:51.04 [1:39:41.20, 1:40:00.89], n = 839 |  |

Positions are averaged over the races in which the car was classified.

## Finishing positions

| Position | LEC | HAM |
|---|---|---|
| P1 | 12.7% [10.8, 14.9] | 28.0% [25.3, 30.9] |
| P2 | 18.1% [15.8, 20.6] | 18.9% [16.6, 21.4] |
| P3 | 15.0% [12.9, 17.3] | 16.0% [13.9, 18.4] |
| P4 | 13.4% [11.4, 15.7] | 9.8% [8.1, 11.8] |
| P5 | 9.1% [7.5, 11.0] | 5.3% [4.1, 6.9] |
| P6 | 7.3% [5.8, 9.1] | 3.0% [2.1, 4.3] |
| P7 | 2.9% [2.0, 4.1] | 2.6% [1.8, 3.8] |
| P8 | 2.6% [1.8, 3.8] | 0.7% [0.3, 1.4] |
| P9 | 1.2% [0.7, 2.1] | 0.7% [0.3, 1.4] |
| P10 | 0.6% [0.3, 1.3] | 0.4% [0.2, 1.0] |
| P11 | 0.5% [0.2, 1.2] | 0.2% [0.1, 0.7] |
| P12 | 0.2% [0.1, 0.7] | 0.1% [0.0, 0.6] |
| P13 | 0.1% [0.0, 0.6] | 0.0% [0.0, 0.4] |
| P14 | 0.1% [0.0, 0.6] | 0.2% [0.1, 0.7] |
| P15 | 0.2% [0.1, 0.7] | 0.1% [0.0, 0.6] |
| P16 | 0.0% [0.0, 0.4] | 0.5% [0.2, 1.2] |
| P17 | 0.2% [0.1, 0.7] | 0.5% [0.2, 1.2] |
| P18 | 0.2% [0.1, 0.7] | 0.1% [0.0, 0.6] |
| P19 | 0.0% [0.0, 0.4] | 0.1% [0.0, 0.6] |
| P20 | 0.2% [0.1, 0.7] | 0.0% [0.0, 0.4] |
| Not classified | 15.4% [13.3, 17.8] | 12.8% [10.9, 15.0] |

## The races

| Event | Share of races | Per race |
|---|---|---|
| Safety Car | 57.4% [54.3, 60.4] | 0.83 |
| Virtual Safety Car | 78.0% [75.3, 80.5] | 1.42 |
| Red flag | 28.8% [26.1, 31.7] | 0.34 |
| A car retiring or not starting | 99.8% [99.3, 99.9] | 5.28 [5.16, 5.40] |
| Passes on track |  | 71.5 [70.5, 72.5] |

## Strategies as run

| Driver | Tyres | Share of races finished | Stops: median lap (10th to 90th percentile) |
|---|---|---|---|
| LEC | MEDIUM to HARD | 100.0% [99.5, 100.0] | lap 29 (29–29) |
| HAM | MEDIUM to HARD | 100.0% [99.6, 100.0] | lap 29 (29–29) |

Races the car finished, the five commonest sequences.

## Where the time goes

Seconds per race against the circuit's reference lap, averaged over the races each car finished. Positive is time lost.

| Cause | LEC | HAM |
|---|---|---|
| car and driver pace | -66.1 [-68.4, -63.8] | -74.5 [-76.7, -72.3] |
| tyre compound | -1.3 [-1.3, -1.3] | -1.3 [-1.3, -1.3] |
| tyre wear | 64.7 [64.7, 64.8] | 64.8 [64.7, 64.8] |
| fuel load | 116.2 [116.2, 116.2] | 116.2 [116.2, 116.2] |
| lap-to-lap variation | 0.2 [-0.0, 0.5] | 0.0 [-0.2, 0.2] |
| traffic | 4.1 [3.9, 4.3] | 2.6 [2.5, 2.8] |
| Safety Car, VSC and red flag | 190.4 [180.8, 199.9] | 194.3 [184.8, 203.9] |
| pit lane | 17.9 [17.8, 18.1] | 18.0 [17.8, 18.2] |
| stationary in the pits | 2.6 [2.6, 2.6] | 2.6 [2.6, 2.6] |

## Full grid, by expected points

| Driver | Team | Grid | Average position | Win | Podium | Points | Not classified | Expected points |
|---|---|---|---|---|---|---|---|---|
| **HAM** | ferrari | 1 | 2.98 [2.80, 3.15] | 28.0% [25.3, 30.9] | 62.9% [59.9, 65.8] | 85.4% [83.1, 87.5] | 12.8% [10.9, 15.0] | 14.95 [14.43, 15.47] |
| ANT | mercedes | 4 | 3.47 [3.28, 3.67] | 19.0% [16.7, 21.5] | 53.4% [50.3, 56.5] | 82.7% [80.2, 84.9] | 14.8% [12.7, 17.1] | 13.27 [12.76, 13.78] |
| **LEC** | ferrari | 3 | 3.77 [3.60, 3.95] | 12.7% [10.8, 14.9] | 45.8% [42.7, 48.9] | 82.9% [80.4, 85.1] | 15.4% [13.3, 17.8] | 12.09 [11.61, 12.57] |
| RUS | mercedes | 2 | 3.81 [3.64, 3.99] | 14.1% [12.1, 16.4] | 44.2% [41.1, 47.3] | 81.2% [78.7, 83.5] | 17.1% [14.9, 19.6] | 11.86 [11.36, 12.36] |
| VER | red_bull | 5 | 4.17 [3.96, 4.37] | 12.3% [10.4, 14.5] | 39.2% [36.2, 42.3] | 80.4% [77.8, 82.7] | 16.7% [14.5, 19.1] | 11.29 [10.80, 11.77] |
| NOR | mclaren | 6 | 4.95 [4.74, 5.15] | 8.0% [6.5, 9.8] | 26.0% [23.4, 28.8] | 78.2% [75.5, 80.6] | 18.7% [16.4, 21.2] | 9.35 [8.90, 9.81] |
| HAD | red_bull | 7 | 7.06 [6.85, 7.27] | 1.1% [0.6, 2.0] | 8.4% [6.8, 10.3] | 72.9% [70.1, 75.6] | 17.9% [15.6, 20.4] | 5.61 [5.28, 5.94] |
| GAS | alpine | 9 | 7.68 [7.48, 7.87] | 1.4% [0.8, 2.3] | 4.7% [3.6, 6.2] | 73.5% [70.7, 76.1] | 14.6% [12.5, 16.9] | 4.82 [4.51, 5.13] |
| HUL | audi | 10 | 8.00 [7.77, 8.22] | 2.2% [1.5, 3.3] | 6.8% [5.4, 8.5] | 66.2% [63.2, 69.1] | 17.8% [15.6, 20.3] | 4.47 [4.14, 4.81] |
| LIN | rb | 8 | 8.18 [8.01, 8.35] | 0.3% [0.1, 0.9] | 3.3% [2.4, 4.6] | 73.3% [70.5, 75.9] | 10.2% [8.5, 12.2] | 4.10 [3.84, 4.36] |
| LAW | rb | 22 | 8.41 [8.24, 8.57] | 0.2% [0.1, 0.7] | 1.4% [0.8, 2.3] | 71.4% [68.5, 74.1] | 12.0% [10.1, 14.2] | 3.61 [3.37, 3.85] |
| BOR | audi | 13 | 10.34 [10.13, 10.55] | 0.2% [0.1, 0.7] | 1.5% [0.9, 2.5] | 40.7% [37.7, 43.8] | 18.9% [16.6, 21.4] | 1.75 [1.55, 1.96] |
| COL | alpine | 11 | 10.39 [10.21, 10.57] | 0.2% [0.1, 0.7] | 0.6% [0.3, 1.3] | 43.2% [40.2, 46.3] | 17.2% [15.0, 19.7] | 1.52 [1.35, 1.70] |
| PIA | mclaren | 12 | 10.78 [10.60, 10.96] | 0.0% [0.0, 0.4] | 0.8% [0.4, 1.6] | 34.8% [31.9, 37.8] | 17.4% [15.2, 19.9] | 1.25 [1.09, 1.42] |
| BEA | haas | 14 | 12.31 [12.14, 12.49] | 0.1% [0.0, 0.6] | 0.3% [0.1, 0.9] | 15.8% [13.7, 18.2] | 22.2% [19.7, 24.9] | 0.50 [0.39, 0.61] |
| ALB | williams | 16 | 13.81 [13.62, 14.00] | 0.0% [0.0, 0.4] | 0.4% [0.2, 1.0] | 5.5% [4.2, 7.1] | 29.3% [26.6, 32.2] | 0.20 [0.12, 0.29] |
| SAI | williams | 15 | 13.88 [13.70, 14.07] | 0.1% [0.0, 0.6] | 0.2% [0.1, 0.7] | 5.2% [4.0, 6.8] | 30.3% [27.5, 33.2] | 0.19 [0.11, 0.27] |
| HIR | haas | 18 | 15.33 [15.18, 15.48] | 0.1% [0.0, 0.6] | 0.1% [0.0, 0.6] | 1.5% [0.9, 2.5] | 19.6% [17.3, 22.2] | 0.04 [-0.01, 0.09] |
| PER | cadillac | 20 | 15.24 [15.06, 15.42] | 0.0% [0.0, 0.4] | 0.0% [0.0, 0.4] | 2.0% [1.3, 3.1] | 35.7% [32.8, 38.7] | 0.04 [0.01, 0.07] |
| ALO | aston_martin | 17 | 14.74 [14.55, 14.92] | 0.0% [0.0, 0.4] | 0.0% [0.0, 0.4] | 1.6% [1.0, 2.6] | 44.9% [41.8, 48.0] | 0.04 [0.01, 0.06] |
| STR | aston_martin | 19 | 15.02 [14.82, 15.21] | 0.0% [0.0, 0.4] | 0.0% [0.0, 0.4] | 1.5% [0.9, 2.5] | 48.8% [45.7, 51.9] | 0.03 [0.01, 0.05] |
| BOT | cadillac | 21 | 17.06 [16.91, 17.21] | 0.0% [0.0, 0.4] | 0.0% [0.0, 0.4] | 0.1% [0.0, 0.6] | 36.5% [33.6, 39.5] | 0.00 [-0.00, 0.00] |

## What was changed from the model's values

Nothing.

## Graphs

Drawn by `uv run f1sim plot ID` (Stage 7b, D-060).

![Finishing positions of Ferrari's cars, with intervals](2026-19-rodriguez-finish.png)

![Finishing positions of every car](2026-19-rodriguez-finish-all.png)
