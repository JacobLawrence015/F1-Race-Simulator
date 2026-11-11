# Data-source probe report (Stage 0)

> **Stage 0b update (2026-11-10):** `probes/probe_sources.py` was run against the live services from the Windows machine: 30 requests, all HTTP 200, no rate-limit headers, and the MultiViewer circuit API was reachable. Findings that correct or extend this report are in `LOG.md`, session 2.

Probed on 2026-11-10. Weekend used: the **2026 São Paulo Grand Prix** (round 20, 6–8 November; OpenF1 `meeting_key` 1299, race `session_key` 11412). The race had finished about 50 hours earlier.

## How the probe was done, and its limits

- Requests went through a web-fetch tool that retrieves a URL and reports on the response. I did not see raw JSON. Field names and row-by-row listings are reliable. Tallies the tool counted for me (missing-value counts, "17 overtakes by car 16") could be off by one or two.
- My own workspace has no internet access from the shell, so no script of mine has yet talked to these services. `probes/probe_sources.py` repeats this probe from your machine and saves the raw responses. It has been run only against a local stand-in server.
- **FastF1 was NOT RUN.** It could not be installed in my workspace. Everything said about it comes from its documentation, changelog and PyPI page.

## Summary

| Source | How probed | 2026 data present | Sign-in | Role proposed |
|---|---|---|---|---|
| OpenF1 | 15 live requests | Yes, for every endpoint tried, for a race two days old and for round 1 | None for past sessions | Primary for timing, tyres, pit stops, race control, weather, telemetry |
| Jolpica F1 | 7 live requests | Yes | None; a custom User-Agent is required | Primary for calendar, results, qualifying, sprint results, standings; second source for lap times and pit stops |
| FIA documents | 7 PDFs read | Yes | None | Regulations, official grid and penalties, circuit map |
| FastF1 | Documentation only, NOT RUN | Not confirmed first-hand | **F1TV Access subscription for most features since v3.9.0** | Optional |
| Pirelli | Press pages found by search | Compound range only | None | Compound nominations, kept as a small checked table |
| MultiViewer circuit API | Fetch refused by the site's robots policy | Unknown | Unknown | Corner positions, if reachable from your machine |

**Headline finding.** FastF1 changed last month. Its v3.9.0 release (24 October 2026) says Formula 1 added a sign-in requirement to its data API in October 2026, and that FastF1 now needs an F1TV Access subscription or higher for most of its features. OpenF1 still returned full data for a race held after that change, with no sign-in.

## OpenF1

Base URL `https://api.openf1.org/v1/`. Unofficial. Documented endpoints: `car_data`, `drivers`, `intervals`, `laps`, `location`, `meetings`, `overtakes`, `pit`, `position`, `race_control`, `sessions`, `session_result`, `starting_grid`, `stints`, `team_radio`, `weather`, plus two beta championship endpoints.

- **Access.** Past sessions from 2023 onwards are free with no sign-in. Live data needs a paid plan.
- **Rate limits.** The documentation page, as read, gives none. A third-party API directory lists 3 requests per second and 30 per minute for the free tier. Status: `from secondary source`. The adapter will default to one request every 2.5 s, obey HTTP 429, and make the limit a setting.
- **Deprecations.** `pit.pit_duration` and `drivers.country_code` are to be removed at the end of the 2026 season. The adapter must not depend on them.

What came back for the São Paulo race (session 11412) unless stated:

| Endpoint | Records | Fields | What was observed |
|---|---|---|---|
| `meetings?year=2026` | 27 | `meeting_key`, `meeting_name`, `meeting_official_name`, `location`, `country_*`, `circuit_key`, `circuit_short_name`, `circuit_type`, `circuit_info_url`, `circuit_image`, `gmt_offset`, `date_start`, `date_end`, `year`, `is_cancelled` | 23 Grands Prix, 2 pre-season tests, and Bahrain (April) and Saudi Arabia flagged `is_cancelled: true`. Meeting 1308 is named "Bahrain Grand Prix" with country Bahrain but location Kuala Lumpur |
| `sessions?year=2026` | 131 | `session_key`, `session_type`, `session_name`, `date_start`, `date_end`, `meeting_key`, `circuit_*`, `country_*`, `location`, `gmt_offset`, `year`, `is_cancelled` | Sprint weekends show Practice 1, Sprint Qualifying, Sprint, Qualifying, Race. Dates are scheduled times |
| `drivers` | 22 | `driver_number`, `full_name`, `name_acronym`, `team_name`, `team_colour`, `broadcast_name`, `first_name`, `last_name`, `headshot_url`, `country_code` | 11 teams, two drivers each. Haas ran car 51 (Rafael Câmara), a mid-season change |
| `laps` (car 16) | 71 | `lap_number`, `date_start`, `lap_duration`, `duration_sector_1..3`, `i1_speed`, `i2_speed`, `st_speed`, `is_pit_out_lap`, `segments_sector_1..3` | Every lap has a lap time and three sector times. `i1_speed` missing on 14 laps, `st_speed` on 8. The `segments_*` arrays hold status codes (2048, 2049, 2051, 2064), not times |
| `laps` (car 16, Practice 2, session 11406) | 33 | as above | A run of 11 consecutive laps between 75.2 s and 77.7 s, so long-run data exists. Pit-out laps have no sector 1 time and inflated `lap_duration` (815.9 s, 398.4 s): they must be filtered |
| `stints` | 80 | `driver_number`, `stint_number`, `compound`, `lap_start`, `lap_end`, `tyre_age_at_start` | Compounds are role names, not C-numbers; this wet-dry-wet race showed only `INTERMEDIATE` and `SOFT`. `tyre_age_at_start` was 0 in 79 of 80 stints, which is doubtful for used sets and needs a cross-check |
| `pit` | 58 | `date`, `driver_number`, `lap_number`, `lane_duration`, `stop_duration`, `pit_duration` | `lane_duration` always present (23.3 s to 39.8 s, median about 24.5 s). `stop_duration` missing in 5 records, median about 3.1 s |
| `race_control` | 212 | `date`, `lap_number`, `category`, `flag`, `scope`, `sector`, `driver_number`, `qualifying_phase`, `message` | Carries 2026-specific messages: `LOW GRIP CONDITIONS`, `NORMAL GRIP CONDITIONS`, `OVERTAKE DISABLED`, `OVERTAKE ENABLED`. Also penalties with car numbers, and "RISK OF RAIN FOR THE F1 RACE IS 80%" fifteen minutes before the start |
| `weather` | 160 | `date`, `air_temperature`, `track_temperature`, `humidity`, `pressure`, `rainfall`, `wind_speed`, `wind_direction` | One sample a minute. `rainfall` is 0 or 1, not an amount, and was 0 for most of a race that started on intermediates. One `track_temperature` of 0.0 is a glitch |
| `session_result` | 22 | `position`, `driver_number`, `number_of_laps`, `points`, `dnf`, `dns`, `dsq`, `duration`, `gap_to_leader` | `gap_to_leader` is a number for cars on the lead lap and text ("+1 LAP") for lapped cars. `duration` is missing for lapped cars. `position` is missing for non-finishers |
| `starting_grid?meeting_key=1299` | 22 | `position`, `driver_number`, `lap_duration`, `session_key` | Filed under the qualifying session key. Includes grid penalties |
| `overtakes` | 297 | `date`, `overtaking_driver_number`, `overtaken_driver_number`, `position` | No lap number and no place on track. Many share a timestamp at the start and during pit stops. These are position changes, not on-track passes |
| `car_data` (car 16, speed ≥ 300 km/h) | not counted (response 269 KB) | `date`, `speed`, `rpm`, `n_gear`, `throttle`, `brake`, `drs` | **`drs` was null in every record seen.** No field for battery, energy, state of charge, Overtake, Boost or wing position. Samples 0.15 s to 0.4 s apart |
| `session_result` (round 1, session 11234) | 22 | as above | Start-of-season data is present |

Documented but not probed: `intervals`, `position`, `location`, `team_radio`.

## Jolpica F1

Base URL `https://api.jolpi.ca/ergast/f1/`. Run by volunteers; Apache-2.0. Ergast-compatible paths ending in `/` or `.json`.

- **Rate limits** (project documentation): 4 requests per second in a burst, 500 per hour, HTTP 429 beyond that. The project says these limits will fall when API tokens arrive.
- **Paging:** `limit` defaults to 30, maximum 100.
- **Requirement:** a custom User-Agent naming the application and version.

| Path | Result |
|---|---|
| `2026.json` | 23 races with dates and session times. Sprint sessions listed for rounds 2, 4, 5, 9, 12, 17. Round 16 is "Bahrain Grand Prix in Malaysia" at `sepang`; round 14 is the Spanish Grand Prix at `madring`; round 7 is the "Barcelona Grand Prix" |
| `2026/20/results.json` | 22 rows: `position`, `positionText`, `grid`, `laps`, `status`, `points`, `Time`, `FastestLap`, driver and constructor blocks |
| `2026/20/qualifying.json` | 22 rows with Q1, Q2 and Q3 times |
| `2026/20/pitstops.json` | 58 stops: `driverId`, `stop`, `lap`, `time`, `duration`. `duration` is time in the pit lane |
| `2026/20/laps.json` | 1,435 lap entries, 100 per page (15 requests per race): lap time and position per driver per lap. No sector times |
| `2026/17/sprint.json` | 22 rows for the Singapore Sprint |
| `2026/constructorstandings.json` | 11 constructors after round 20 |

Quirks to handle: the entry for Rafael Câmara has no driver code, number, birth date or nationality. For lapped cars `Time.millis` is the car's own elapsed time over fewer laps, so it is not comparable with the winner's. Team names differ from OpenF1 ("RB F1 Team" against "Racing Bulls", "Red Bull" against "Red Bull Racing").

## FastF1 (documentation only)

- Latest version 3.9.2, released 2 November 2026. Pure Python. Requires Python 3.10 or later; its PyPI classifiers stop at 3.14.
- Since v3.9.0 it needs an F1TV Access, Pro or Premium account for most features. Sign-in is by environment variables, a terminal prompt, a command (`python -m fastf1 auth f1tv`) or a browser add-on. Tokens last about four days.
- Its documentation says timing data covers 2018 onwards and is usually available 30 to 120 minutes after a session.
- A secondary source puts F1TV Access in the UK at about £2.29 a month or £19.99 a year.
- **Unknown until someone runs it:** which features still work without sign-in, whether cached data keeps working offline after a token expires, and whether its 2026 telemetry has any aero or energy channel. `probes/probe_fastf1.py` answers these.

What FastF1 would add to OpenF1 plus Jolpica: timing and track-status history for 2018–2022 (OpenF1 starts in 2023), telemetry already merged with distance, fresh-tyre and tyre-life columns, and a ready-made corner table. None of these is needed for a first working version.

## FIA documents

- Regulation PDFs: see `REGULATIONS.md`.
- Event documents sit at `https://www.fia.com/system/files/decision-document/<year>_<event>_-_<title>.pdf`. Two were read:
  - **Final Starting Grid, São Paulo 2026 (Document 59):** 22 rows of position, car number, driver, team and time, plus a penalty list with stewards' document numbers. Text extracts cleanly.
  - **Circuit Map, Canada 2026 (Document 9):** sector lengths (1.092 km, 1.396 km, 1.873 km), lap length (4.361 km), speed-trap and intermediate positions, and Overtake detection and activation points as text. Straight Mode zones are labelled on the drawing only.
- File names are not fully regular ("v2" suffixes, accents), so the adapter needs each event's document list rather than a guessed name.

## Pirelli

The 2026 dry range is C1 to C5. Nominations per event are in press releases; there is no API. Proposal: a small table of nominations (23 rows) that you can check, with provenance `from secondary source`.

## What is not publicly available

Confirmed absent from everything probed: battery state of charge, deployment and harvesting, active-aero state, fuel load, the identity of individual tyre sets, and the FIA's per-event Recharge limits. The brief expected the first two; the energy model has to be calibrated on indirect signs such as speed lost at the end of straights.

## Publication delay

- **Measured:** an upper bound only. Everything requested for the São Paulo race was present about 50 hours after it ended.
- **Stated by the sources:** FastF1's documentation gives 30 to 120 minutes for Formula 1's own feed. OpenF1 says `stop_duration` is "typically" filled within a few hours of a session in 2026.
- **To measure it properly:** run `probes/probe_sources.py` soon after a session at the Las Vegas Grand Prix (race at 04:00 UTC on 22 November) and note when data first appears.

## Cross-source checks made

| Check | Result |
|---|---|
| Starting grid: OpenF1 against Jolpica `grid` against FIA Document 59 | Identical in all 22 positions |
| Race classification: OpenF1 against Jolpica | Identical order, laps and status for all 22; winner's time 5723.504 s in both |
| Pit stops: OpenF1 `lane_duration` against Jolpica `duration` | 58 stops in both; equal for all eight compared (for example Hamilton lap 14: 24.394 s) |
| Lap times, car 16: OpenF1 against Jolpica | Lap 2 equal (91.172 s). **Lap 1 differs: 101.035 s against 100.662 s.** The two sources time the first lap differently |
| Team and driver names | Differ between sources; a crosswalk is required |

## Proposed source priority

> **Superseded (2026-11-11, D-026):** the table now lives in `f1sim/config/source_priority.yaml`, and session times come from OpenF1 first. Jolpica's Miami race start was three hours late.

The first available source wins; every disagreement is logged with both values and the one chosen. This table becomes `f1sim/config/source_priority.yaml`.

| Data | 1st | 2nd | 3rd |
|---|---|---|---|
| Regulation values | FIA PDF | formula1.com | news |
| Calendar and sessions | Jolpica (rounds, dates) | OpenF1 (session keys, cancelled flags) | – |
| Entry list | OpenF1 `drivers` for the session | Jolpica | – |
| Starting grid | FIA Final Starting Grid | OpenF1 `starting_grid` | Jolpica `grid`, then the computed grid |
| Grid penalties | FIA documents | OpenF1 `race_control` text | user file |
| Race and sprint classification | Jolpica | OpenF1 `session_result` | – |
| Qualifying times | Jolpica | OpenF1 `laps` | – |
| Lap and sector times | OpenF1 `laps` | Jolpica `laps` (no sectors) | FastF1 if enabled |
| Stints and compounds | OpenF1 `stints` | FastF1 if enabled | – |
| Pit-lane and stationary time | OpenF1 `pit` | Jolpica `pitstops` | – |
| Safety Car, VSC, flags, grip state | OpenF1 `race_control` | FastF1 if enabled | – |
| Weather | OpenF1 `weather` | user file | – |
| Telemetry | OpenF1 `car_data`, `location` | FastF1 if enabled | – |
| Compound nominations | Pirelli (checked table) | user file | – |
| Circuit lengths and sectors | FIA circuit map | derived from telemetry | MultiViewer |

## Identifiers

No identifier is shared by all sources, and car numbers are not stable (the champion's number 1 moves; replacement drivers appear). Proposal: Jolpica's `driverId`, `constructorId` and `circuitId` are the canonical keys, with a crosswalk table to OpenF1 `driver_number` per session, `team_name`, `circuit_key`, `meeting_key` and `session_key`. An entry the crosswalk cannot resolve is an error, never a silent skip.

## Coverage gaps that affect the plan

- **Sepang** last held a Grand Prix in 2017, before OpenF1 (2023) or FastF1 (2018) coverage. Like Madrid, it has no usable timing history.
- OpenF1 starts in 2023, so circuit-level history (Safety Car frequency, pit-lane time) is three seasons deep without FastF1.
- Download size: timing data for a whole season is roughly 1,100 OpenF1 requests and 450 Jolpica requests, under an hour each at polite rates. Telemetry is about one request per driver per session (roughly 2,900 for 2026) and its size was not measured.

## Requests made

OpenF1: `meetings?year=2026`, `meetings?meeting_key=1299`, `sessions?year=2026`, `drivers?session_key=11412`, `laps?session_key=11412&driver_number=16`, `laps?session_key=11406&driver_number=16`, `stints?session_key=11412`, `pit?session_key=11412`, `race_control?session_key=11412`, `weather?session_key=11412`, `session_result?session_key=11412`, `session_result?session_key=11234`, `starting_grid?meeting_key=1299`, `overtakes?session_key=11412`, `car_data?session_key=11412&driver_number=16&speed>=300`.

Jolpica: `2026.json`, `2026/20/results.json`, `2026/20/qualifying.json`, `2026/20/pitstops.json?limit=100`, `2026/20/laps.json?limit=100`, `2026/17/sprint.json`, `2026/constructorstandings.json`.

## Sources

- OpenF1 documentation: https://openf1.org/docs/
- Jolpica F1: https://github.com/jolpica/jolpica-f1 · rate limits: https://github.com/jolpica/jolpica-f1/blob/main/docs/rate_limits.md
- FastF1 documentation: https://docs.fastf1.dev/ · sign-in: https://docs.fastf1.dev/api_reference/accounts_auth.html · changelog: https://docs.fastf1.dev/changelog/index.html · v3.9.0 release note: https://newreleases.io/project/github/theOehrly/Fast-F1/release/v3.9.0 · PyPI: https://pypi.org/project/fastf1/
- OpenF1 free-tier rate limit (secondary): https://freeapihub.com/apis/openf1-api
- F1TV Access UK price (secondary): https://www.moneysupermarket.com/broadband/guides/where-can-i-watch-formula-one/
- FIA Final Starting Grid, São Paulo 2026: https://www.fia.com/system/files/decision-document/2026_sao_paulo_grand_prix_-_final_starting_grid.pdf
- FIA Circuit Map, Canada 2026: https://www.fia.com/system/files/decision-document/2026_canadian_grand_prix_-_competition_notes_-_circuit_map_v2.pdf
- Pirelli 2026 range: https://press.pirelli.com/the-range-of-compounds-for-the-2026-season-has-been-set/
