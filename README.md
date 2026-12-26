# Ferrari 2026 F1 Race Simulator

A Monte Carlo race simulator and strategy-analysis tool for the 2026 Formula 1 season, focused on Ferrari. It simulates every car lap by lap from real 2026 timing data, then compares race strategies over thousands of simulated races.

![The what-if page: what if Lawson had started 8th in Mexico City?](docs/reports/what-if-page.png)

## What it does

- **What-if page:** in your browser, pick any race and any driver, move them to another place on the grid, and see how the forecast changes.
- **Race engine:** lap-by-lap simulation of the whole grid, covering pace, tyre wear, pit stops, overtaking, retirements, Safety Cars, Virtual Safety Cars and red flags.
- **Data pipeline:** downloads timing data from OpenF1, Jolpica and FIA documents and freezes it into reproducible snapshots.
- **Backtesting:** predicts each completed 2026 race using only information available before it started, and scores the model against simple baselines such as grid order and qualifying pace.
- **Strategy comparison:** runs strategies on the same random numbers so the differences between them are measured precisely, for example one-stop against two-stop at Mexico City.
- **Performance profiles:** where a car gains or loses time (straights, braking, corners, traction), with confidence intervals.
- **Reports, graphs and exports:** every stored run as a report, as PNG or SVG graphs, and as CSV, Excel, JSON or Parquet tables. Examples are in [`docs/reports/`](docs/reports/).

## Status

- All planned stages (0 to 8) are built: the engine, the models, the strategy optimiser, reporting with graphs and exports, the evaluation on held-out races, and the [user guide](docs/USER_GUIDE.md). The what-if page followed as stage 9.
- 438 automated tests pass.
- The current model is v7b. Every model version and its backtest results are in [`docs/MODEL_PERFORMANCE.md`](docs/MODEL_PERFORMANCE.md), including the versions that were not kept. On six races held out from all modelling, scored once, it beat grid order and qualifying pace every time. Six races are a sanity check: the model is not yet accurate enough to rely on.

## How it is built

I wrote the first version of this simulator myself; it is kept in [`legacy/`](legacy/). For this rebuild I wrote the brief and made the design and modelling decisions at each stage checkpoint, and the code was written with Claude Code. Each stage is checked by tests before it is committed. The reasoning behind every decision is recorded in [`docs/DECISIONS.md`](docs/DECISIONS.md).

## Quick start

Needs Python 3.13 or later and [uv](https://docs.astral.sh/uv/). These commands install the packages, run the synthetic demo and run the tests:

```
uv sync --locked
uv run f1sim simulate --demo -n 1000
uv run pytest -q
```

Real races need the 2026 timing data, which is not included in this repository. Downloading it takes a few hours the first time, because the sources limit how often they may be asked:

```
uv run f1sim data freeze
uv run f1sim data snapshot
uv run f1sim event list
uv run f1sim simulate --event 2026-19-rodriguez -n 1000
uv run f1sim app
```

The last command opens the what-if page. The [user guide](docs/USER_GUIDE.md) covers the rest: reading a forecast, changing the grid or a parameter, comparing and optimising strategies, graphs, your own data, and how far to trust the results.

## Project layout

| Folder | Contents |
| --- | --- |
| `f1sim/` | The simulator: race engine, models, estimation, strategy, validation, data layer, command line and what-if page |
| `tests/` | Automated tests |
| `docs/` | User guide, specification, architecture, maths, decisions, development log and model performance |
| `templates/` | Example input files and strategies |
| `probes/` | Scripts used to check the environment and data sources at the start |
| `legacy/` | The original simulator |
