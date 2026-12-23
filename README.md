# Ferrari 2026 F1 Race Simulator

A Monte Carlo race simulator and strategy-analysis tool for the 2026 Formula 1 season, focused on Ferrari. It simulates every car lap by lap from real 2026 timing data, then compares race strategies over thousands of simulated races.

## What it does

- **Race engine:** lap-by-lap simulation of the whole grid, covering pace, tyre wear, pit stops, overtaking, retirements, Safety Cars, Virtual Safety Cars and red flags.
- **Data pipeline:** downloads timing data from OpenF1, Jolpica and FIA documents and freezes it into reproducible snapshots.
- **Backtesting:** predicts each completed 2026 race using only information available before it started, and scores the model against simple baselines such as grid order and qualifying pace.
- **Strategy comparison:** runs strategies on the same random numbers so the differences between them are measured precisely, for example one-stop against two-stop at Mexico City.
- **Performance profiles:** where a car gains or loses time (straights, braking, corners, traction), with confidence intervals.
- **Reports, graphs and exports:** every stored run as a report, as PNG or SVG graphs, and as CSV, Excel, JSON or Parquet tables. Examples are in [`docs/reports/`](docs/reports/).

## Status

- Stages 0 to 7 are complete: the engine, the models, the strategy optimiser, and reporting with graphs and exports. Stage 8 is under way: the calibration review, the sensitivity analysis and the evaluation on held-out races are done; performance and the user guide are next.
- 396 automated tests pass.
- The current model is v7b. Every model version and its backtest results are in [`docs/MODEL_PERFORMANCE.md`](docs/MODEL_PERFORMANCE.md), including the versions that were not kept. On six races held out from all modelling, scored once, it beat grid order and qualifying pace every time. Six races are a sanity check: the model is not yet accurate enough to rely on.

## How it is built

I wrote the first version of this simulator myself; it is kept in [`legacy/`](legacy/). For this rebuild I wrote the brief and made the design and modelling decisions at each stage checkpoint, and the code was written with Claude Code. Each stage is checked by tests before it is committed. The reasoning behind every decision is recorded in [`docs/DECISIONS.md`](docs/DECISIONS.md).

## Quick start

Needs Python 3.13 or later and [uv](https://docs.astral.sh/uv/).

```
uv sync
uv run f1sim simulate --demo -n 1000
uv run pytest -q
```

Simulating real races needs the 2026 timing data downloaded first. The raw data is not included in this repository.

## Project layout

| Folder | Contents |
| --- | --- |
| `f1sim/` | The simulator: race engine, models, estimation, strategy, validation, data layer and command line |
| `tests/` | Automated tests |
| `docs/` | Specification, architecture, maths, decisions, development log and model performance |
| `templates/` | Example input files and strategies |
| `probes/` | Scripts used to check the environment and data sources at the start |
| `legacy/` | The original simulator |
