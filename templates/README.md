# Import templates

One pair per dataset you can import: a CSV holding just the header row, and a mapping file. Both are generated from `f1sim/data/datasets.py` (`uv run python -m f1sim.data.datasets`), and a test checks they match it.

| Dataset | What it holds |
|---|---|
| `laps` | Lap and sector times you hold |
| `stints` | Stints: compound, laps, set state |
| `pit_stops` | Pit-lane and stationary times |
| `weather_forecast` | A forecast published before the race: rain probability over time |
| `tyre_sets` | Tyre sets each driver has for the race. **Used** to check strategies and by the optimiser |
| `compound_nominations` | Which of C1 to C5 is hard, medium and soft at an event |
| `bookmaker_odds` | Bookmaker odds |
| `grid` | A starting grid you set. **Used** by `--grid user` |

The other datasets are stored with their source, but no model uses them yet.

**To import a file:**
1. Copy the CSV and its mapping and fill in your rows. Your file can use its own column names and units: the mapping translates them.
2. In the mapping, set `available_from`: when the information became public, as a UTC time. It is required. A backtest never sees the rows before that moment. An unedited template refuses to load, so this cannot be forgotten.
3. Run:

   ```powershell
   uv run f1sim data import my_file.csv --mapping my_file.mapping.yaml
   uv run f1sim data snapshot
   ```

To race from an imported grid, add `--grid user` to `f1sim simulate` ([user guide, section 10](../docs/USER_GUIDE.md#10-your-own-data)).

**Rules:**
- A file with any problem is rejected whole, and nothing is imported. The command lists each problem (row, column, value, rule) and writes the full list to `data\imports\rejected\`. Row 1 is the first row after the header.
- A blank cell, `NA`, `N/A` or `null` means missing. `0` is always a real zero.
- Units are converted to SI. For example, `units: ms` for milliseconds, `laptime` for text like `1:31.953`, `%` for percentages, `km/h`, `degF`, `mbar`. The mapping file lists the internal unit of each field.
- Timestamps without an offset are read in the mapping's `timezone`.
- Imported rows are labelled `user_supplied`: they are your data, never called Ferrari data (brief rule 4). The same file is not imported twice.
