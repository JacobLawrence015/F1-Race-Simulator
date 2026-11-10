# Minimum data for strict mode (proposal)

Version 0 (Stage 0). **Approved as a starting point on 2026-11-10 (P-009).** The thresholds are a starting proposal. They are not derived from data, and each is a setting in `f1sim/config/min_data.yaml`.

## How the two modes behave

- **Strict mode** checks every row below before simulating. If any fails it stops, exits with code 4, and prints one line per gap: what is missing, how much was found against how much is needed, and how to supply or override it. It does not simulate on partial data.
- **Best-effort mode** fills each gap by the first level of this hierarchy that has data, and records the level, the method and the uncertainty for every filled value:
  1. other sessions from the same weekend;
  2. the same team or driver at other 2026 events;
  3. circuit history, for quantities that carry across seasons only;
  4. an explicit prior or assumption.
- Filled values have status `estimated` (levels 1–3) or `assumed` (level 4). The report header shows the share of parameters that are estimated or assumed, and the sensitivity analysis lists which of them change the result.

## Required in both modes

Neither mode can fill these. Without them the run stops.

| ID | Requirement | Source |
|---|---|---|
| M-01 | Event definition: scheduled laps, lap length, scheduled race start | Jolpica, OpenF1, FIA |
| M-02 | A regulation set in force on the race date with a value for every parameter the engine uses. Values may be `unverified`; they are then listed in the report | `f1sim/config/regulations` |
| M-03 | Entry list: every starting car mapped to a driver and a team through the crosswalk | OpenF1 `drivers`, Jolpica |
| M-04 | A starting grid that places every car: official, computed or user-modified | FIA, OpenF1, computed, your file |
| M-05 | A valid circuit file. The three-sector form is the minimum; the report states when segments are missing | Circuit file |

## Required in strict mode; fillable in best-effort mode

| ID | Requirement | Strict threshold | Best-effort fill |
|---|---|---|---|
| M-06 | Compound nominations: which of C1–C5 are hard, medium and soft | Present for the event | Level 4: role-level parameters pooled over 2026 events, wide uncertainty |
| M-07 | Long-run pace per team from this weekend (practice or Sprint) | At least 8 representative laps in runs of 5 or more laps, **and** at least two dry compounds with 5 or more representative laps each | Level 1: qualifying pace with the team's qualifying-to-race offset. Level 2: the team's segment-type profile from earlier 2026 events applied to this circuit. Level 4: field average |
| M-08 | Qualifying pace | A time for every starting car, or a recorded reason for none | Level 1: best practice lap with a session offset. Level 2: season form |
| M-09 | Degradation curve for each nominated dry compound | At least 3 stints of 6 or more representative laps across the field at this event | Level 2: the same compound at other 2026 events of the same circuit group. Level 4: the field-wide prior |
| M-10 | Tyre sets available for the race | Ferrari cars: every set accounted for. Rivals: counts per compound | Level 4: allocation minus typical use, flagged |
| M-11 | Pit-lane time for the circuit | At least 10 green-flag stops at this circuit since 2023 | Level 1: pit-lane passes in this weekend's sessions. Level 4: lane length × speed limit, or the median over circuits |
| M-12 | Stationary-time distribution per team | At least 15 race stops in 2026 | Level 2: field distribution |
| M-13 | Neutralisation rate for the circuit | At least 3 races at this circuit since 2023 | Level 4: the global rate with a wide interval |
| M-14 | Reliability and error hazards | At least 5 completed 2026 races | Level 4: field-level prior |
| M-15 | Weather input | A rain-probability timeline, or your explicit statement that the race is assumed dry | Level 4: assumed dry, shown in the report header |
| M-16 | Per-event energy and aero values: race Recharge limit, Overtake detection and activation points, Straight Mode zones | Present for the event, each with its status shown | Level 4: base Recharge limit and zone positions taken from the segmentation, flagged |
| M-17 | Overtaking parameters for the circuit | Calibrated values or your prior | Level 4: pooled global values |
| M-18 | Traits for each driver on the grid | At least 100 representative 2026 laps | Level 2: team value with a wide interval (new or substitute drivers) |

## What to expect

Strict mode is meant to fail when the data are thin. It will fail on:

- **Sprint weekends**, which have one practice session, whenever a team did not run two compounds for long enough (M-07, M-09).
- **Early-season races** (M-12, M-14).
- **Madrid and Sepang**, which have no usable history (M-11, M-13).
- **Any event whose FIA circuit map and energy limits have not been entered** (M-16).

In those cases best-effort mode is the way to run, and its report says exactly what was filled.

## Open question

M-07 follows the example in the brief (two compounds per team). If it proves too strict to be useful on standard weekends, the alternative is "8 laps per team on one compound, and two compounds covered across the field". That is your call once Stage 3 shows how often each version passes.
