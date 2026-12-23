<!-- Written by: uv run f1sim simulate --event 2026-19-rodriguez -n 1000 --seed 20261223, then uv run f1sim report ID (Stage 7a, D-058). -->

# Race report: Mexico City Grand Prix

- **Event:** Mexico City Grand Prix (`2026-19-rodriguez`), official grid
- **Data snapshot:** `2026@20261112T160030Z-6be25813`
- **Model:** v5b
- **Regulations in force:** Section A Issue 03, Section B Issue 09, Section C Issue 21, Section F Issue 11
- **Simulations:** 1,000, master seed 20261223, parameter uncertainty sampled
- **Scenario:** normal: the model as estimated, with no change (normal.yaml, sha256 3269616f65b5)
- **Parameters:** 149, of which 88% are estimated or assumed (18 measured, 101 estimated, 30 assumed)
- **Plans:** v5b-medium-hard (22 cars)
- **Integrity:** 1,000 of 1,000 races passed every check
- **Experiment:** `20261223T124442Z-2026-19-rodriguez-v5b-3c52101e`, engine stage5d-weather, code git:c739711 with uncommitted changes

Brackets are 95% intervals for the number of simulations: how far a figure could move with other random numbers. They do not cover what the model leaves out or gets wrong; `docs/MODEL_PERFORMANCE.md` shows how it does on real races.

## Outcomes

| Outcome | LEC (leclerc) | HAM (hamilton) | ferrari together |
|---|---|---|---|
| Average finishing position | 3.81 [3.63, 3.99] | 3.15 [2.98, 3.33] |  |
| Median finishing position | 3 [3, 3] | 2 [2, 3] |  |
| Best finish | P1 (14.6% [12.5, 16.9] of simulations) | P1 (26.4% [23.8, 29.2] of simulations) |  |
| Worst classified finish | P20 (0.2% [0.1, 0.7] of simulations) | P19 (0.1% [0.0, 0.6] of simulations) |  |
| Win | 14.6% [12.5, 16.9] | 26.4% [23.8, 29.2] | 41.0% [38.0, 44.1] either car |
| Podium | 45.2% [42.1, 48.3] | 59.6% [56.5, 62.6] | 75.7% [72.9, 78.3] either car |
| Points | 82.9% [80.4, 85.1] | 85.4% [83.1, 87.5] | 71.5% [68.6, 74.2] both cars |
| Retired or did not start | 16.6% [14.4, 19.0] | 14.2% [12.2, 16.5] | 27.7% [25.0, 30.6] either car |
| Classified | 84.6% [82.2, 86.7] | 87.2% [85.0, 89.1] | 74.5% [71.7, 77.1] both cars |
| Expected points | 12.14 [11.64, 12.63] | 14.50 [13.97, 15.02] | 26.63 [25.90, 27.36] |
| Points, 10th percentile | 0 [0, 0] | 0 [0, 0] | 12 [10, 12] |
| Points, median and 90th percentile |  |  | 26 [25, 27] and 43 [43, 43] |
| Best and worst points |  |  | 43 (15.9% [13.8, 18.3] of simulations); 0 (3.2% [2.3, 4.5] of simulations) |
| Race time, on the lead lap | 1:39:57.10 [1:39:47.22, 1:40:06.99], n = 806 | 1:39:50.15 [1:39:40.38, 1:39:59.92], n = 841 |  |

Positions are averaged over the races in which the car was classified.

## Finishing positions

| Position | LEC | HAM |
|---|---|---|
| P1 | 14.6% [12.5, 16.9] | 26.4% [23.8, 29.2] |
| P2 | 17.3% [15.1, 19.8] | 17.2% [15.0, 19.7] |
| P3 | 13.3% [11.3, 15.5] | 16.0% [13.9, 18.4] |
| P4 | 13.0% [11.1, 15.2] | 9.5% [7.8, 11.5] |
| P5 | 8.6% [7.0, 10.5] | 6.9% [5.5, 8.6] |
| P6 | 7.4% [5.9, 9.2] | 4.6% [3.5, 6.1] |
| P7 | 3.6% [2.6, 4.9] | 2.1% [1.4, 3.2] |
| P8 | 2.8% [1.9, 4.0] | 1.4% [0.8, 2.3] |
| P9 | 1.4% [0.8, 2.3] | 0.7% [0.3, 1.4] |
| P10 | 0.9% [0.5, 1.7] | 0.6% [0.3, 1.3] |
| P11 | 0.3% [0.1, 0.9] | 0.1% [0.0, 0.6] |
| P12 | 0.3% [0.1, 0.9] | 0.3% [0.1, 0.9] |
| P13 | 0.2% [0.1, 0.7] | 0.0% [0.0, 0.4] |
| P14 | 0.1% [0.0, 0.6] | 0.2% [0.1, 0.7] |
| P15 | 0.2% [0.1, 0.7] | 0.0% [0.0, 0.4] |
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
| Passes on track |  | 71.2 [70.2, 72.2] |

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
| car and driver pace | -65.9 [-68.2, -63.6] | -74.3 [-76.6, -72.1] |
| tyre compound | -1.3 [-1.3, -1.3] | -1.3 [-1.3, -1.3] |
| tyre wear | 64.7 [64.7, 64.8] | 64.8 [64.7, 64.8] |
| fuel load | 116.2 [116.2, 116.2] | 116.2 [116.2, 116.2] |
| lap-to-lap variation | 0.2 [-0.0, 0.5] | 0.0 [-0.2, 0.2] |
| traffic | 4.1 [3.9, 4.2] | 2.7 [2.5, 2.9] |
| Safety Car, VSC and red flag | 189.5 [180.0, 199.0] | 193.4 [183.9, 202.9] |
| pit lane | 17.9 [17.8, 18.1] | 18.0 [17.8, 18.2] |
| stationary in the pits | 2.6 [2.6, 2.6] | 2.6 [2.6, 2.6] |

## Full grid, by expected points

| Driver | Team | Grid | Average position | Win | Podium | Points | Not classified | Expected points |
|---|---|---|---|---|---|---|---|---|
| **HAM** | ferrari | 1 | 3.15 [2.98, 3.33] | 26.4% [23.8, 29.2] | 59.6% [56.5, 62.6] | 85.4% [83.1, 87.5] | 12.8% [10.9, 15.0] | 14.50 [13.97, 15.02] |
| ANT | mercedes | 4 | 3.56 [3.36, 3.75] | 17.8% [15.6, 20.3] | 51.7% [48.6, 54.8] | 83.0% [80.5, 85.2] | 14.8% [12.7, 17.1] | 13.04 [12.53, 13.55] |
| **LEC** | ferrari | 3 | 3.81 [3.63, 3.99] | 14.6% [12.5, 16.9] | 45.2% [42.1, 48.3] | 82.9% [80.4, 85.1] | 15.4% [13.3, 17.8] | 12.14 [11.64, 12.63] |
| RUS | mercedes | 2 | 3.84 [3.66, 4.03] | 15.6% [13.5, 18.0] | 44.9% [41.8, 48.0] | 81.1% [78.6, 83.4] | 17.1% [14.9, 19.6] | 11.89 [11.38, 12.40] |
| VER | red_bull | 5 | 4.22 [4.01, 4.43] | 12.7% [10.8, 14.9] | 41.1% [38.1, 44.2] | 80.5% [77.9, 82.8] | 16.7% [14.5, 19.1] | 11.26 [10.77, 11.76] |
| NOR | mclaren | 6 | 4.91 [4.70, 5.12] | 8.6% [7.0, 10.5] | 27.9% [25.2, 30.8] | 78.0% [75.3, 80.5] | 18.7% [16.4, 21.2] | 9.45 [8.98, 9.91] |
| HAD | red_bull | 7 | 6.97 [6.75, 7.18] | 1.4% [0.8, 2.3] | 10.0% [8.3, 12.0] | 72.4% [69.5, 75.1] | 17.9% [15.6, 20.4] | 5.80 [5.45, 6.15] |
| GAS | alpine | 9 | 7.61 [7.40, 7.81] | 1.4% [0.8, 2.3] | 6.1% [4.8, 7.8] | 72.5% [69.7, 75.2] | 14.6% [12.5, 16.9] | 4.97 [4.65, 5.29] |
| LIN | rb | 8 | 8.03 [7.85, 8.21] | 0.4% [0.2, 1.0] | 4.6% [3.5, 6.1] | 72.8% [70.0, 75.5] | 10.2% [8.5, 12.2] | 4.43 [4.14, 4.72] |
| HUL | audi | 10 | 7.93 [7.72, 8.13] | 0.7% [0.3, 1.4] | 4.5% [3.4, 6.0] | 68.0% [65.0, 70.8] | 17.8% [15.6, 20.3] | 4.31 [4.01, 4.60] |
| LAW | rb | 22 | 8.30 [8.13, 8.47] | 0.3% [0.1, 0.9] | 2.5% [1.7, 3.7] | 70.4% [67.5, 73.1] | 12.0% [10.1, 14.2] | 3.84 [3.58, 4.10] |
| COL | alpine | 11 | 10.20 [10.01, 10.38] | 0.1% [0.0, 0.6] | 0.6% [0.3, 1.3] | 45.5% [42.4, 48.6] | 17.2% [15.0, 19.7] | 1.73 [1.55, 1.91] |
| BOR | audi | 13 | 10.30 [10.11, 10.49] | 0.0% [0.0, 0.4] | 0.7% [0.3, 1.4] | 41.7% [38.7, 44.8] | 18.9% [16.6, 21.4] | 1.62 [1.44, 1.80] |
| PIA | mclaren | 12 | 10.65 [10.47, 10.84] | 0.0% [0.0, 0.4] | 0.6% [0.3, 1.3] | 37.8% [34.8, 40.8] | 17.4% [15.2, 19.9] | 1.40 [1.23, 1.56] |
| BEA | haas | 14 | 12.32 [12.16, 12.48] | 0.0% [0.0, 0.4] | 0.0% [0.0, 0.4] | 14.5% [12.5, 16.8] | 22.2% [19.7, 24.9] | 0.38 [0.30, 0.46] |
| SAI | williams | 15 | 13.98 [13.81, 14.14] | 0.0% [0.0, 0.4] | 0.0% [0.0, 0.4] | 4.4% [3.3, 5.9] | 30.3% [27.5, 33.2] | 0.10 [0.06, 0.14] |
| ALB | williams | 16 | 13.92 [13.76, 14.09] | 0.0% [0.0, 0.4] | 0.0% [0.0, 0.4] | 4.5% [3.4, 6.0] | 29.3% [26.6, 32.2] | 0.09 [0.06, 0.12] |
| PER | cadillac | 20 | 15.31 [15.14, 15.49] | 0.0% [0.0, 0.4] | 0.0% [0.0, 0.4] | 1.6% [1.0, 2.6] | 35.7% [32.8, 38.7] | 0.02 [0.01, 0.04] |
| ALO | aston_martin | 17 | 14.81 [14.63, 14.98] | 0.0% [0.0, 0.4] | 0.0% [0.0, 0.4] | 1.0% [0.5, 1.8] | 44.9% [41.8, 48.0] | 0.02 [0.00, 0.03] |
| HIR | haas | 18 | 15.45 [15.31, 15.59] | 0.0% [0.0, 0.4] | 0.0% [0.0, 0.4] | 1.0% [0.5, 1.8] | 19.6% [17.3, 22.2] | 0.01 [0.00, 0.03] |
| STR | aston_martin | 19 | 15.10 [14.92, 15.29] | 0.0% [0.0, 0.4] | 0.0% [0.0, 0.4] | 1.0% [0.5, 1.8] | 48.8% [45.7, 51.9] | 0.01 [0.00, 0.02] |
| BOT | cadillac | 21 | 17.15 [17.00, 17.30] | 0.0% [0.0, 0.4] | 0.0% [0.0, 0.4] | 0.0% [0.0, 0.4] | 36.5% [33.6, 39.5] | 0.00 [0.00, 0.00] |

## What was changed from the model's values

Nothing.

## Graphs

Drawn by `uv run f1sim plot ID` (Stage 7b, D-060).

![Finishing positions of Ferrari's cars, with intervals](2026-19-rodriguez-finish.png)

![Finishing positions of every car](2026-19-rodriguez-finish-all.png)
