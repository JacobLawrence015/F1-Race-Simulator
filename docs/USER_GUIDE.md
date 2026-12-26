# User guide

How to forecast a 2026 race, try your own strategies and see how far to trust the answers. Every command runs in PowerShell from the project folder. Once the data is there ([section 1](#1-set-up)), the easiest way in is the page in your browser, in [section 5](#5-ask-what-if).

`RUN_ID` stands for the id a command printed when it saved a run, such as `20261223T155234Z-2026-19-rodriguez-v7b-9ce9bc9c`. A unique start of it is enough: `20261223T1552`.

**Contents**
1. [Set up](#1-set-up)
2. [Choose a race](#2-choose-a-race)
3. [Forecast it](#3-forecast-it)
4. [Look inside one simulated race](#4-look-inside-one-simulated-race)
5. [Ask what if](#5-ask-what-if)
6. [Compare strategies](#6-compare-strategies)
7. [Let the optimiser search](#7-let-the-optimiser-search)
8. [Graphs and exports](#8-graphs-and-exports)
9. [Past runs](#9-past-runs)
10. [Your own data](#10-your-own-data)
11. [Where a car gains and loses](#11-where-a-car-gains-and-loses)
12. [How far to trust it](#12-how-far-to-trust-it)
13. [Update the data](#13-update-the-data)
14. [Run times](#14-run-times)
15. [When something goes wrong](#15-when-something-goes-wrong)

## 1. Set up

You need Python 3.13 or later and [uv](https://docs.astral.sh/uv/). This installs the exact package versions in `uv.lock`, then runs 1,000 races on a made-up data set, to show that everything works:

```powershell
uv sync --locked
uv run f1sim simulate --demo -n 1000
```

The demo is synthetic and says so. Its numbers mean nothing about real racing.

**Real races need the 2026 timing data,** which is not in the repository. The first command goes online only to refresh the calendars, and shows what would be downloaded. The second downloads it from OpenF1, Jolpica and fia.com. The third turns it into a snapshot, a dated copy that every run names.

```powershell
uv run f1sim data freeze --dry-run
uv run f1sim data freeze
uv run f1sim data snapshot
```

- **Allow a few hours the first time.** The sources limit how often they may be asked. If it stops, run it again: it fetches only what is missing.
- **Two more downloads are optional.** `uv run f1sim data history` fetches past Safety Cars, which set each circuit's risk; without it every circuit gets the same risk. `uv run f1sim data telemetry` fetches car telemetry, used only in [section 11](#11-where-a-car-gains-and-loses).
- **Everything together takes about 300 MB,** in `data\`, which git ignores.

See what you have, and check that no file has changed since it was downloaded:

```powershell
uv run f1sim data status
uv run f1sim data verify
```

## 2. Choose a race

```powershell
uv run f1sim event list
uv run f1sim event show 2026-19-rodriguez
uv run f1sim grid show --event 2026-19-rodriguez
```

- `event list` gives each race's id, which the other commands use.
- `event show` lists the race's sessions and how much data each has.
- `grid show` puts qualifying beside the official grid and the one computed from qualifying and the penalties.

**Six races are marked `HOLDOUT`:** Spa, Madrid, Austin, Las Vegas, Qatar and Abu Dhabi. They were held back to test the finished model. You can forecast them like any other race, but the model never learns from them. So a forecast of Abu Dhabi does not know what happened in Las Vegas and Qatar, which a real one would have. `validate backtest` leaves these six out, and [section 11](#11-where-a-car-gains-and-loses) has no telemetry for them.

## 3. Forecast it

```powershell
uv run f1sim simulate --event 2026-19-rodriguez -n 1000 --seed 1
```

The model learns only from what was known before the start of that race, then simulates it 1,000 times. The summary shows both Ferraris, the team and the full grid, and ends with the run's id. For the full report:

```powershell
uv run f1sim report RUN_ID
```

**Reading the numbers:**
- **Brackets are 95% intervals for the number of simulations.** `25.9% [23.3, 28.7]` means that other random numbers would mostly give between 23.3% and 28.7%. They do not cover what the model gets wrong.
- **Average position** counts only the races in which the car was classified. Expected points count every race.
- **Parameters** are labelled measured, estimated or assumed. In a real race most are estimated or assumed, and the report says how many.
- **"Where the time goes"** splits each car's race time into pace, tyres, fuel, traffic, pit stops and neutralisations. The parts add up to the race time.

The same seed, data and code give the same result every time, whatever the number of processes. Without `--seed` a random one is chosen and printed.

## 4. Look inside one simulated race

```powershell
uv run f1sim inspect RUN_ID --pick median
uv run f1sim inspect RUN_ID --sim 425 --cars LEC,HAM --against VER --laps
```

`--pick` takes Ferrari's `best`, `median` or `worst` race by points; `--sim` takes any race by number. The report gives the finishing order, the events, each stint and stop, and where the time against another car came from. The race is simulated again from the stored settings and checked against the original.

## 5. Ask what if

### In your browser

This opens a page that answers one question for any driver in any completed race: what if they had started somewhere else?

```powershell
uv run f1sim app
```

![The page: what if Lawson had started 8th in Mexico City?](reports/what-if-page.png)

- **Ask** with the three lists, or click a place in the picture of the grid. "Try" suggests drivers whom a penalty really sent back three places or more: those of the race you chose, then the biggest of the season.
- **Grey is the forecast from the real start, blue from the place you chose.** Neither is the real result.
- **The real start** is the official grid, published before the race. A start from the pit lane counts as the end of the grid: the model leaves out the wait at the pit exit.
- **The answer sharpens while you watch,** from 200 to 1,000 simulated races. "Give or take" is a 95% interval for luck alone. As in [section 3](#3-forecast-it), it does not cover what the model gets wrong.
- **The first start prepares every race,** which takes about a minute and a half. This happens again after new data or a new version of the simulator. Other starts take a few seconds.
- **It runs on your computer only.** Ctrl+C in the PowerShell window stops it. `--no-browser` only prints the address.

The numbers are those of `simulate`. This gives the answer in the picture:

```powershell
uv run f1sim simulate --event 2026-19-rodriguez -n 1000 --seed 1 --grid LAW=8
```

### On the command line

Here you can change more than the starting place.

**See the parameters and where each came from:**

```powershell
uv run f1sim params show --event 2026-19-rodriguez --filter pit.
```

**Change one, or several.** `params diff` shows what a change does before you run it:

```powershell
uv run f1sim params diff --event 2026-19-rodriguez --set pit.lane_loss_s=25
uv run f1sim simulate --event 2026-19-rodriguez -n 1000 --seed 1 --set pit.lane_loss_s=25 --name slow-pit-lane
```

**Change the risk.** `clean` has no retirements, Safety Cars, red flags or rain. `high-risk` is roughly the riskiest race in ten. You can also give your own YAML file; the three in [`f1sim/config/scenarios/`](../f1sim/config/scenarios/) show the format.

```powershell
uv run f1sim simulate --event 2026-19-rodriguez -n 1000 --seed 1 --scenario high-risk
```

**Change the grid.** Name the cars to move, and the others close up around them. `--grid computed` uses the grid worked out from qualifying and the penalties.

```powershell
uv run f1sim simulate --event 2026-19-rodriguez -n 1000 --seed 1 --grid HAM=10 --name ham-tenth
```

**Compare the runs.** The first is the reference. Use the same seed and number of simulations, so that the difference is measured race by race:

```powershell
uv run f1sim experiments compare RUN_ID RUN_ID_2
```

**Find what matters most.** `sensitivity` moves each parameter up and down and ranks them by their effect on Ferrari's points:

```powershell
uv run f1sim sensitivity --event 2026-19-rodriguez -n 200 --seed 1 --only pit.
```

Leave out `--only` to test every parameter, which takes about a minute with 200 races per setting.

## 6. Compare strategies

A strategy is a short YAML file. `MEDIUM@28,HARD` means mediums to the end of lap 28, then hards to the finish.

```powershell
uv run f1sim strategy create --name one-stop --car leclerc=MEDIUM@28,HARD --car hamilton=MEDIUM@32,HARD --event 2026-19-rodriguez --out one_stop.yaml
uv run f1sim strategy validate one_stop.yaml --event 2026-19-rodriguez
uv run f1sim compare one_stop.yaml templates/strategies/soft_finish.yaml --event 2026-19-rodriguez -n 1000 --seed 1
```

- **`strategy validate`** checks the plan against the race length, the compounds and the tyre rules.
- **`compare`** runs every strategy on the same random numbers, beside the model's own plan, which is the reference. A difference in **bold** is distinguishable from zero.
- **A file's plan is followed exactly** unless you add contingency rules, such as stopping under a Safety Car. [`one_stop_early.yaml`](../templates/strategies/one_stop_early.yaml) shows them. The model's own plan has those rules, and they are worth several points, so give both plans the rules or neither before you judge one better.

**You get two answers, on purpose.** Lap times say soft tyres wear slowly; the plans real teams chose say they wear fast. The data do not settle it, so each comparison is made under both:

| `--tyres` | Tyre costs from | At Mexico City it favours |
|---|---|---|
| `lap-time` | how lap times changed in 2026 races | finishing on softs |
| `plan-choice` | the plans teams chose | mediums, then hards |

If a strategy wins under both, that is a real argument for it. If only one favours it, the answer depends on which tyre costs are right.

## 7. Let the optimiser search

```powershell
uv run f1sim optimise --event 2026-19-rodriguez --manual one_stop.yaml --seed 1 --save-best best_strategies
```

It screens hundreds of plans for both cars, refines the best, then scores the finalists on new random numbers, beside your files and the model's plan. `--save-best` writes the winners as strategy files.

- `--objective` takes `points` (the default), `win`, `podium` or weights such as `points=1,win=10`.
- `--tyres lap-time` or `--tyres plan-choice` searches under one set of tyre costs, in about half the time.

**To look inside one of its races,** name the finalist, as the report labels it, and the tyre costs:

```powershell
uv run f1sim inspect RUN_ID --pick median --strategy P5 --tyres plan-choice
```

**Read the warnings beside the result.** The rivals keep planning as real teams did, so a large gain under the lap-time costs assumes that every rival is wrong about its tyres. The engine also makes an extra stop look cheaper than teams treat it.

## 8. Graphs and exports

```powershell
uv run f1sim plot RUN_ID
uv run f1sim plot RUN_ID --pick median --chart positions,gaps,stints
uv run f1sim export RUN_ID --format xlsx,csv
```

`plot` draws PNG or SVG. `export` writes CSV, Excel, JSON, Parquet, the report as Markdown, and images. Add `--sim` or `--pick` to export one race. Files go to `data\exports\` unless you give `--out`. All of this also works on an optimiser run (for one race, add `--strategy` as in section 7), and on a backtest except for single races. Examples are in [`docs/reports/`](reports/).

## 9. Past runs

```powershell
uv run f1sim experiments list
uv run f1sim experiments show RUN_ID
uv run f1sim experiments reproduce RUN_ID --sim 0
```

Each saved run keeps its settings, seed, data snapshot, regulations and code version. `reproduce` runs one race again and says whether it matches. A run of 1,000 races takes about 27 MB; to delete one, delete its folder in `data\experiments\`. `--no-store` runs without saving.

## 10. Your own data

Copy a template from [`templates/`](../templates/README.md) and fill in your rows. In the mapping file, set `available_from` to the time the information became public. A forecast ignores anything that came after the start of its race. Then import the file and build a new snapshot:

```powershell
uv run f1sim data import my_grid.csv --mapping my_grid.mapping.yaml
uv run f1sim data snapshot
uv run f1sim simulate --event 2026-19-rodriguez -n 1000 --seed 1 --grid user
```

A file with any error is rejected whole, with a list of the errors.

**Only two kinds of import change a result today:**

| Import | What it does |
|---|---|
| `grid` | the starting order, when you ask for it with `--grid user` |
| `tyre_sets` | strategies: a plan that needs more new sets than the driver has is refused, and the optimiser leaves such plans out |
| `laps`, `stints`, `pit_stops`, `weather_forecast`, `compound_nominations`, `bookmaker_odds` | stored with their source, but no model uses them yet |

To feed in a number of your own, such as a pit-lane time, use `--set`.

## 11. Where a car gains and loses

These need the optional telemetry download.

```powershell
uv run f1sim segments explain 2026-19-rodriguez --team ferrari
uv run f1sim segments map 2026-19-rodriguez --team ferrari --against mercedes --session race
uv run f1sim profiles team ferrari
uv run f1sim profiles drivers
```

`segments explain` compares a team with the others part by part around one lap. `segments map` draws it against one rival. `profiles` does the same over the season, for straights, braking, corners and traction, with intervals.

## 12. How far to trust it

**Trust comparisons more than forecasts, and forecasts more than single numbers.**

- **On six races it had never seen,** the model beat both simple rules, grid order and qualifying pace, in every race. It missed the finishing position by 1.3 places on average. Those races were easier than most: over all 23 the miss is 2.1.
- **Six races are a sanity check, not proof.** That test is used up: a changed model needs new races.
- **Favourites may be better than it says.** Over the season they won more often than forecast, 15 times in 23.
- **The cost of a low start may be overstated.** This season 27 cars finished after a penalty that cost them three places or more. Against their forecasts they did about 0.9 places better than the other finishers (95% interval: 1.8 better to 0.2 worse). Most had new engine parts, which may have helped them and which the model does not know about.
- **Strategy answers can flip** with the tyre costs, as in section 6.
- **Weather is not in the current model.** It treats every race as dry.
- **Energy deployment, car set-up and team orders are not modelled.**

Score the current model and the one before it on the other 17 races yourself:

```powershell
uv run f1sim validate backtest --models v5b,v7b --seed 20261112
```

Name the models: without `--models` it runs the first two ever built, v0 and v1. All results, including the ideas that failed, are in [`MODEL_PERFORMANCE.md`](MODEL_PERFORMANCE.md), and the known weaknesses in [`RISKS.md`](RISKS.md).

## 13. Update the data

`data freeze` goes online, to the same three sources, and fetches only what is new. The other two commands stay offline. By default the download leaves out sessions that ended less than 24 hours ago, because the sources still correct them.

```powershell
uv run f1sim data freeze
uv run f1sim data check-regulations
uv run f1sim data snapshot
```

`check-regulations` compares the FIA regulation issues you have with the ones the simulator was built on, and says if a new one needs reading. Older runs keep the snapshot they were made with.

## 14. Run times

Measured at Mexico City on a laptop with 12 logical processors, start to finish, with nothing else running. On a busy machine they can take two or three times as long.

| Command | Time |
|---|---|
| `app`, the first start, all 23 races | 1 min 26 s |
| `app`, later starts | 2.5 s |
| an answer on the page | under 1 s for the first, 2.5 s for all 1,000 races |
| `simulate`, 1,000 races | 18 s |
| `compare`, two strategies and the model's plan, 1,000 races each, both tyre costs | 26 s |
| `sensitivity`, every parameter, 200 races per setting | 1 min |
| `optimise`, default settings | 3 min 43 s |
| `validate backtest`, two models at 17 races | 2 min 28 s |
| `profiles team` | 2 min 24 s, with other work running |
| `report`, `inspect`, `experiments` | under 5 s |

Most of a forecast's 18 seconds goes on estimating the model from the earlier races. An optimiser run's single race takes longer to show, because its inputs are built again.

`--workers` sets the number of processes. The results do not depend on it.

## 15. When something goes wrong

- **"in the frozen holdout":** the race is one of the six in section 2, and this command leaves them out.
- **No snapshot, or missing data:** run `uv run f1sim data snapshot`, and `uv run f1sim data freeze` first if nothing has been downloaded.
- **"cannot use port 8026":** the page is already open in another window. Use that one, or start a second one with `uv run f1sim app --port 8027`.
- **"The simulator is not running any more"** on the page: start it again with `uv run f1sim app`.
- **A parameter is not known:** list the names with `uv run f1sim params show --event 2026-19-rodriguez`.
- **An older run cannot be read or reproduced exactly:** its report says which code and data it used.
- **Help on any command:** add `--help`, for example `uv run f1sim simulate --help`.
