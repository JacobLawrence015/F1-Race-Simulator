# Regulation digest: 2026 Formula 1

Digest version 0 (Stage 0). Written 2026-11-10. Nothing in this file is implemented yet; it is the list of rules the simulator will implement and what is known about each.

## How this was produced, and how far to trust it

- Every value marked `verified from FIA document` was read on 2026-11-10 from the FIA's own PDF, through an automated text-extraction tool. **No human has checked the values against the PDF pages.** Treat "verified" as "read from the primary source by a machine".
- Where a PDF shows tracked changes, the extraction runs the old and new numbers together (for example `87MJ` where 8 was replaced by 7). Three such values are listed in section 7. They are marked `unverified` until someone looks at the PDF.
- Each rule shows the **section and issue** it was read in. **Effective from** is known only where two issues were compared; elsewhere it reads "n/e" (not established) and the rule is *assumed* to have applied all season. That assumption is unsafe for backtests of early races, and removing it is a Stage 2 task (section 6).
- Status values: `verified from FIA document`, `from secondary source`, `unverified`.

## 1. Documents

The 2026 regulations are published in sections. Current issues, from the FIA index on 2026-11-10:

| Section | Title | Current issue | Issue date | Used by the simulator |
|---|---|---|---|---|
| A | General Provisions | 03 | 2026-06-25 | Points, title rules |
| B | Sporting | 09 | 2026-10-01 | Most race rules |
| C | Technical | 21 | 2026-10-19 | Energy, active aero, mass, fuel flow |
| D | Financial (F1 Teams) | 08 | 2026-10-01 | No |
| E | Financial (PU Manufacturers) | 07 | 2026-10-19 | No |
| F | Operational | 11 | 2026-10-01 | Not read yet |

The brief's observation (Section B Issue 09 and Section C Issue 21 on 10 November 2026) is confirmed.

## 2. Issue history, and which issue applied at each race

Issue dates from the FIA regulations archive:

| Section | Issues published for 2026 (issue: date) |
|---|---|
| A | 01: 2025-12-10 · 02: 2026-02-27 · 03: 2026-06-25 |
| B | 01: 2024-10-17 · 02: 2024-12-11 · 03: 2025-07-31 · 04: 2025-12-10 · 05: 2026-02-27 · 06: 2026-04-28 · 07: 2026-06-25 · 08: 2026-08-05 · 09: 2026-10-01 |
| C | 09: 2024-10-17 · 10: 2024-12-11 · 11: 2025-02-26 · 12: 2025-06-10 · 13: 2025-07-31 · 14: 2025-10-16 · 15: 2025-12-10 · 16: 2026-02-27 · 17: 2026-04-28 · 18: 2026-05-07 · 19: 2026-06-25 · 20: 2026-08-05 · 21: 2026-10-19 |
| F | 01: 2024-12-11 · 02: 2025-06-10 · 03: 2025-07-31 · 04: 2025-10-17 · 05: 2025-12-10 · 06: 2026-02-27 · 07: 2026-04-28 · 08: 2026-05-07 · 09: 2026-06-25 · 10: 2026-08-05 · 11: 2026-10-01 |

Mapping to races. **Assumption:** an issue applies from its issue date. An article can carry its own start date, so this mapping has status `unverified` until the issues are compared.

| Rounds | Race dates | A | B | C | F |
|---|---|---|---|---|---|
| 1–3 Australia, China, Japan | 8–29 Mar | 02 | 05 | 16 | 06 |
| 4 Miami | 3 May | 02 | 06 | 17 | 07 |
| 5–7 Canada, Monaco, Barcelona | 24 May – 14 Jun | 02 | 06 | 18 | 08 |
| 8–11 Austria, Britain, Belgium, Hungary | 28 Jun – 26 Jul | 03 | 07 | 19 | 09 |
| 12–15 Netherlands, Italy, Spain (Madrid), Azerbaijan | 23 Aug – 26 Sep | 03 | 08 | 20 | 10 |
| 16–17 Bahrain GP in Malaysia (Sepang), Singapore | 4–11 Oct | 03 | 09 | 20 | 11 |
| 18–20 United States, Mexico City, São Paulo | 25 Oct – 8 Nov | 03 | 09 | 21 | 11 |
| 21–23 Las Vegas, Qatar, Abu Dhabi | 22 Nov – 6 Dec | latest | latest | latest | latest |

The 2026 season has 23 races, not 22. Bahrain and Saudi Arabia were cancelled in March; the Bahrain Grand Prix was then reinstated at Sepang, Malaysia, on 2–4 October (announced 26 July). Twenty races are complete as of 10 November.

## 3. Mid-season changes that affect the simulator

Energy rules exist in three versions this season. The first and second columns come from reading Section C Issues 16 and 17 directly; `v` is car speed in km/h.

| Rule | Rounds 1–3 (C Iss 16) | From Miami, round 4 (C Iss 17) | Current (C Iss 21) |
|---|---|---|---|
| ERS-K maximum power (C5.2.7) | 350 kW | 350 kW | 350 kW |
| Deployment limit, Overtake not active (C5.2.8 i) | 1800 − 5v below 340; 6900 − 20v from 340 to 345; 0 from 345 | same | same |
| Deployment limit, Overtake active (C5.2.8 ii) | 7100 − 20v below 355; 0 from 355 | same | same |
| Deployment limit on "specified circuit sectors" in a Race or Sprint (C5.2.8 iii) | not in the text | 250 kW below 310; then as (i) | same as Issue 17 |
| Low Grip power curves (C5.2.8 iv) | not in the text | defined in FIA-F1-DOC-111 | same |
| Energy Store state-of-charge window (C5.2.9) | 4 MJ | 4 MJ | 4 MJ |
| Recharge per lap, base (C5.2.10) | 8.5 MJ | 8.5 MJ | 8.5 MJ |
| Recharge per lap, reduced value at circuits the FIA designates (C5.2.10 i) | 8 MJ | extracted as `87MJ`; read as 7 replacing 8 | 7 MJ |
| Recharge floor for Sprint Qualifying and Qualifying (C5.2.10 ii) | not less than 5 MJ | not less than 5 MJ | extracted as `5 4MJ`; probably 4 replacing 5 |
| Extra Recharge allowed under B7.2 (C5.2.10 iii) | +0.5 MJ | +0.5 MJ | +0.5 MJ |
| Fastest allowed reduction of driver power demand (C5.12.6) | 50 kW per second where the power-limited distance exceeds 3500 m, otherwise 100 kW per second | same | same |
| Cap on total power reduction (C5.12.6) | 600 kW | extracted as `6700 kW`; read as 700 replacing 600 | 700 kW |
| Floor on ERS-K power during the reduction (C5.12.6) | −250 kW | −250 kW still appears in the extracted text; may be struck through | not found in the extracted text |

What this means in plain terms, combining C5.2.7 and C5.2.8: without Overtake a car has the full 350 kW up to 290 km/h, tapering to 100 kW at 340 km/h and nothing from 345 km/h. With Overtake active it has the full 350 kW up to 337.5 km/h and nothing from 355 km/h. (290 and 337.5 are arithmetic from the formulas, not quoted figures.)

Secondary sources (motorsport.com, April 2026) describe the Miami package as: qualifying Recharge limit down from 8 MJ to 7 MJ, harvesting at full throttle ("superclipping") allowed at up to 350 kW instead of 250 kW, a 250 kW cap in twistier sections, the number of races where the FIA may impose a lower qualifying limit raised from 8 to 12, and a trial of a low-power start aid. The 7 MJ qualifying limit was applied early at Suzuka. These agree with the document comparison above.

## 4. Digest

Every row gives the rule, its value and units, the article, the section and issue it was read in, the date it took effect, and its status.

**Update, 2026-11-11 (D-034):** for every rule now in the regulation files (PTS-01 to 05, RACE-01 to 04, RACE-08, GRID-04, TYR-05, EN-05 to 09), the value was found to be the same in every issue in force during the races, apart from the EN-07 and EN-08 changes shown in section 3. In the files their "Effective from" is therefore 2026-02-27, the first 2026 issue. The "n/e" entries below are kept as written in Stage 0, and apply only to rules not yet in the files.

**"n/e" in the Effective from column means not established:** the rule was read in the issue shown, earlier issues were not compared, and it is assumed to have applied all season (assumption A-01 in `DECISIONS.md`). Rounds are given where two issues were compared.

### 4.1 Points and titles
| ID | Rule | Value | Units | Article | Section, issue | Effective from | Status |
|---|---|---|---|---|---|---|---|
| PTS-01 | Race points when the leader completes 75% or more of the scheduled distance | 25, 18, 15, 12, 10, 8, 6, 4, 2, 1 for places 1–10 | points | A2.2.1 | A, 03 | n/e | verified from FIA document |
| PTS-02 | Race points when the leader completes at least 2 laps but under 25% | 6, 4, 3, 2, 1 for places 1–5 | points | A2.2.1(a) | A, 03 | n/e | verified from FIA document (column alignment to check, section 7) |
| PTS-03 | Race points when the leader completes 25% to under 50% | 13, 10, 8, 6, 5, 4, 3, 2, 1 for places 1–9 | points | A2.2.1(b) | A, 03 | n/e | as PTS-02 |
| PTS-04 | Race points when the leader completes 50% to under 75% | 19, 14, 12, 10, 8, 6, 4, 3, 2, 1 for places 1–10 | points | A2.2.1(c) | A, 03 | n/e | as PTS-02 |
| PTS-05 | Minimum for any points: consecutive laps by the leader that are not behind a Safety Car or under VSC | 2 | laps | A2.2.1 | A, 03 | n/e | verified from FIA document |
| PTS-06 | Sprint points when the leader completes 50% or more of the Sprint distance (input only; Sprints are not simulated) | 8, 7, 6, 5, 4, 3, 2, 1 for places 1–8 | points | A2.2.2 | A, 03 | n/e | verified from FIA document |
| PTS-07 | Point for fastest lap | None found | points | A2.2 | A, 03 | n/e | verified from FIA document (by absence) |
| PTS-08 | Dead heat | Points for the tied places are added and shared equally | – | A2.2.3 | A, 03 | n/e | verified from FIA document |
| PTS-09 | Constructors' score | Sum of both cars | points | A2.1.4 | A, 03 | n/e | verified from FIA document |

### 4.2 Race format and classification

| ID | Rule | Value | Units | Article | Section, issue | Effective from | Status |
|---|---|---|---|---|---|---|---|
| RACE-01 | Race distance: fewest complete laps exceeding | 305 | km | B2.5.2 | B, 09 | n/e | verified from FIA document |
| RACE-02 | Monaco race distance | 260 | km | B2.5.2(b) | B, 09 | n/e | verified from FIA document |
| RACE-03 | Time limit from the start signal | 2 | h | B2.5.3 | B, 09 | n/e | verified from FIA document |
| RACE-04 | Time limit including suspensions | 3 | h | B2.5.3 | B, 09 | n/e | verified from FIA document |
| RACE-05 | Formation lap behind the Safety Car: race shortened by | Safety Car laps minus one | laps | B2.5.2 | B, 09 | n/e | verified from FIA document |
| RACE-06 | Each aborted start: race shortened by | 1 | lap | B5.8 | B, 09 | n/e | verified from FIA document |
| RACE-07 | Classification order | Laps completed, then order of crossing the line | – | B2.5.5 | B, 09 | n/e | verified from FIA document |
| RACE-08 | Not classified below this share of the winner's laps (rounded down) | 90 | % | B2.5.5 | B, 09 | n/e | verified from FIA document |
| RACE-09 | Chequered flag | Shown when the leader completes the distance | – | B5.16.1 | B, 09 | n/e | verified from FIA document |

### 4.3 Qualifying and the starting grid

| ID | Rule | Value | Units | Article | Section, issue | Effective from | Status |
|---|---|---|---|---|---|---|---|
| QUAL-01 | Segment lengths, with 7-minute breaks | Q1 18, Q2 15, Q3 13 | min | B2.4.2 | B, 09 | n/e | verified from FIA document |
| QUAL-02 | Cars eliminated in each of Q1 and Q2 | 6 with 22 cars (5 with 20, 7 with 24) | cars | B2.4.3 | B, 09 | n/e | verified from FIA document |
| QUAL-03 | A driver out in Q1 is unclassified above this share of the fastest Q1 lap, unless the track was declared wet | 107 | % | B2.4.3(b)(i) | B, 09 | n/e | verified from FIA document |
| GRID-01 | Drivers with 15 or fewer cumulative grid places of penalty | Temporary position = qualifying position + penalty | grid places | B2.5.4(b)(i) | B, 09 | n/e | verified from FIA document |
| GRID-02 | Unpenalised drivers | Fill the unoccupied positions in qualifying order | – | B2.5.4(b)(ii) | B, 09 | n/e | verified from FIA document |
| GRID-03 | Penalised drivers | Then move up to close any gaps | – | B2.5.4(b)(iii) | B, 09 | n/e | verified from FIA document |
| GRID-04 | Drivers with more than 15 cumulative places | Start behind all other classified drivers | grid places | B2.5.4(b)(iv) | B, 09 | n/e | verified from FIA document; the order among them is `unverified` (qualifying order assumed) |
| GRID-05 | Unclassified drivers allowed to race | Start behind all classified drivers | – | B2.5.4(b)(v) | B, 09 | n/e | verified from FIA document |
| GRID-06 | Grid publication before the formation lap | Provisional 2, final 1 | h | B2.5.4 | B, 09 | n/e | verified from FIA document |
| GRID-07 | Pit-lane starters | Queue at pit exit in grid order; join once the field has passed | – | B5.3, B5.6.1 | B, 09 | n/e | verified from FIA document |

**Worked check (real data).** Applying GRID-01 to GRID-04 to the 2026 São Paulo Grand Prix reproduces the FIA's Final Starting Grid (Document 59) in all 22 positions. Inputs: the qualifying classification from Jolpica and the penalties listed on the FIA document (car 63: 5 places; cars 16, 41, 5: 10 places; cars 3, 11: 30 places; car 44: 75 places). `probes/check_design_facts.py`, run on 2026-11-10, printed `match: True (22/22 positions)`. This case becomes the first acceptance test for the computed-grid code in Stage 2.

### 4.4 Sprint weekends (inputs only)

| ID | Rule | Value | Units | Article | Section, issue | Effective from | Status |
|---|---|---|---|---|---|---|---|
| SPR-01 | Sprint Qualifying segments | SQ1 12, SQ2 10, SQ3 8 | min | B2.2.2 | B, 09 | n/e | verified from FIA document |
| SPR-02 | Sprint distance: fewest complete laps exceeding | 100 | km | B2.3.2 | B, 09 | n/e | verified from FIA document |
| SPR-03 | Sprint time limit, and including suspensions | 1 and 1.5 | h | B2.3.3 | B, 09 | n/e | verified from FIA document |
| SPR-04 | Sprint Qualifying tyres | New mediums in SQ1 and SQ2, softs in SQ3 | – | B6.3.9 | B, 09 | n/e | verified from FIA document |
| SPR-05 | Sprint weekends in 2026 | China, Miami, Canada, Britain, Netherlands, Singapore | – | Calendar data, not an article | – | 2026 season | verified against Jolpica |

### 4.5 Start

| ID | Rule | Value | Units | Article | Section, issue | Effective from | Status |
|---|---|---|---|---|---|---|---|
| START-01 | Start signal | Five red lights at one-second intervals, then out | – | B5.7.2 | B, 09 | n/e | verified from FIA document |
| START-02 | False start penalties, at the stewards' discretion | 5 s, 10 s, drive-through or stop-and-go | – | B5.11.1 | B, 09 | n/e | verified from FIA document |
| START-03 | At a standing start the MGU-K may be used only from this speed, except torque requested by the FIA Standard ECU to keep a minimum acceleration, or anti-stall | 50 | km/h | C5.2.12 | C, 21 | Base rule: round 1. ECU exception: round 4 | verified from FIA document |
| START-04 | On the grid before the start | MGU-K torque may only be negative (charging) | – | C5.2.19 | C, 21 | n/e | verified from FIA document |

### 4.6 Virtual Safety Car, Safety Car, suspension and resumption

| ID | Rule | Value | Units | Article | Section, issue | Effective from | Status |
|---|---|---|---|---|---|---|---|
| VSC-01 | Pace under VSC | Cars must stay above a minimum time set by the FIA ECU in each marshalling sector | – | B5.12.2(b) | B, 09 | n/e | verified from FIA document; the size of the delta is not in the regulations |
| VSC-02 | Overtaking under VSC | Not allowed, with pit-lane exceptions | – | B5.12.2(c) | B, 09 | n/e | verified from FIA document |
| VSC-03 | Pit entry under VSC | Only to change tyres | – | B5.12.3 | B, 09 | n/e | verified from FIA document |
| VSC-04 | Green after the "VSC ENDING" message | 10 to 15 | s | B5.12.4 | B, 09 | n/e | verified from FIA document |
| VSC-05 | VSC laps | Count as race laps | – | B5.12.5 | B, 09 | n/e | verified from FIA document |
| SC-01 | Queue spacing at most (20 in poor visibility) | 10 | car lengths | B5.13.2(b) | B, 09 | n/e | verified from FIA document |
| SC-02 | Overtaking | Not allowed until the control line after the Safety Car has pulled in | – | B5.13.2(c) | B, 09 | n/e | verified from FIA document |
| SC-03 | Lapped cars | May unlap only when the message is sent; only cars lapped at the first safety-car line of that lap | – | B5.13.4(c) | B, 09 | n/e | verified from FIA document |
| SC-04 | Safety Car in | Returns to the pit lane at the end of the following lap, unless still needed | – | B5.13.5(b) | B, 09 | n/e | verified from FIA document |
| SC-05 | Overtake during a Safety Car | Disabled on deployment; enabled again once all cars have crossed the control line after the Safety Car pulls in | – | B7.2.2(c) | B, 09 | n/e | verified from FIA document |
| RED-01 | Red flag | Cars return slowly to the pit lane and queue in the fast lane; no overtaking | – | B5.14.2 | B, 09 | n/e | verified from FIA document |
| RED-02 | Race clock under a red flag | Does not stop; the suspension time is added to the maximum time | – | B5.14.2 | B, 09 | n/e | verified from FIA document |
| RED-03 | Work allowed during a suspension | Includes wheel and tyre changes | – | B5.14.4 | B, 09 | n/e | verified from FIA document |
| RED-04 | Before resumption | Cars between the Safety Car and the leader, and lapped cars, may complete one more lap | – | B5.15.2(c) | B, 09 | n/e | verified from FIA document |
| RED-05 | Restart type | Standing or rolling | – | B5.15.4, B5.15.5 | B, 09 | n/e | verified from FIA document; how the choice is made was not extracted |

### 4.7 Pit lane

| ID | Rule | Value | Units | Article | Section, issue | Effective from | Status |
|---|---|---|---|---|---|---|---|
| PIT-01 | Pit-lane speed limit | 80 | km/h | B1.6.3(a) | B, 09 | n/e | verified from FIA document |
| PIT-02 | The Race Director may amend the limit | Per event | km/h | B1.6.3(a) | B, 09 | n/e | verified from FIA document; whether it was amended at any 2026 event is `unverified` |
| PIT-03 | Speeding in the pit lane during a race | 5 s, 10 s, drive-through or stop-and-go | – | B1.6.3(a)(iii) | B, 09 | n/e | verified from FIA document |
| PIT-04 | Unsafe release during a race | Stop-and-go penalty | – | B1.6.2(b)(ii) | B, 09 | n/e | verified from FIA document |

### 4.8 Penalties

| ID | Rule | Value | Units | Article | Section, issue | Effective from | Status |
|---|---|---|---|---|---|---|---|
| PEN-01 | Time penalties available | 5 s, 10 s, drive-through, 10 s stop-and-go | – | B1.9.5 | B, 09 | n/e | verified from FIA document |
| PEN-02 | Serving a 5 s or 10 s penalty | At the next pit stop, before any work on the car; not when pitting behind the Safety Car queue or after a red flag | – | B1.9.6(b) | B, 09 | n/e | verified from FIA document |
| PEN-03 | If no further stop is made, added to the elapsed time | 5 or 10 | s | B1.9.6(b) | B, 09 | n/e | verified from FIA document |
| PEN-04 | Drive-through and stop-and-go: control-line crossings allowed before serving; not served under VSC or Safety Car | 2 | crossings | B1.9.6(c) | B, 09 | n/e | verified from FIA document |
| PEN-05 | Drive-through or stop-and-go given in the last three laps: added instead | 20 or 30 | s | B1.9.6(c) | B, 09 | n/e | verified from FIA document |
| PEN-06 | Any penalty imposed after the race: added | 5, 10, 20 (drive-through) or 30 (stop-and-go) | s | B1.9.6(d) | B, 09 | n/e | verified from FIA document |
| PEN-07 | Grid penalties | Any number of places at the next Sprint or Race | grid places | B1.9.5(h) | B, 09 | n/e | verified from FIA document |
| PEN-08 | Five reprimands in a season | 10 | grid places | B1.9.5(f) | B, 09 | n/e | verified from FIA document |

### 4.9 Tyres

| ID | Rule | Value | Units | Article | Section, issue | Effective from | Status |
|---|---|---|---|---|---|---|---|
| TYR-01 | Specifications per event | Three dry, one intermediate, one wet | – | B6.1.1(a) | B, 09 | n/e | verified from FIA document |
| TYR-02 | 2026 dry range | C1 (hardest) to C5; no C6 | – | Pirelli announcement, not an article | – | 2026 season | from secondary source (formula1.com, Pirelli press) |
| TYR-03 | Allocation, standard weekend | 13 dry (8 soft, 3 medium, 2 hard); 5 intermediate; 2 wet | sets | B6.2.4 | B, 09 | n/e | verified from FIA document |
| TYR-04 | Allocation, sprint weekend | 12 dry (6 soft, 4 medium, 2 hard); 6 intermediate; 2 wet | sets | B6.2.4 | B, 09 | n/e | verified from FIA document |
| TYR-05 | Dry race: dry specifications each driver must use, one of them a mandatory race specification; otherwise disqualified | 2 | specifications | B6.3.6 | B, 09 | n/e | verified from FIA document |
| TYR-06 | Exemption from TYR-05 | A driver who used intermediate or wet-weather tyres in the race. If the race is suspended and not restarted, 30 s is added instead of disqualification | – | B6.3.6 | B, 05–09 | 2026-02-27 (all season issues) | verified from FIA document (D-034) |
| TYR-07 | Mandatory race specifications per event, at most | 2 | specifications | B6.1.2(b)(ii) | B, 09 | n/e | verified from FIA document; which ones at each event is per-event data |
| TYR-08 | Race-specification sets kept for the race, standard weekend | 2 | sets | B6.3.8(a) | B, 09 | n/e | verified from FIA document |
| TYR-09 | Sets returned after each of FP1, FP2 and FP3, standard weekend | 2 | sets | B6.3.8(a) | B, 09 | n/e | verified from FIA document |
| TYR-10 | Q3 | One set of the softest specification is reserved for Q3; qualifiers hand one back | – | B6.3.8(a)(i) | B, 09 | n/e | verified from FIA document |
| TYR-11 | Intermediate and wet tyres | Only once the track is declared wet | – | B6.3.5 | B, 09 | n/e | verified from FIA document |
| TYR-12 | Start or restart behind the Safety Car in the wet | Wet tyres compulsory until the Safety Car lights go out | – | B6.3.7, B5.5.2(b) | B, 09 | n/e | verified from FIA document |

### 4.10 Active aerodynamics ("Driver Adjustable Bodywork")

FIA terms: **Corner Mode**, **Straight Mode**, **Activation Zone**, **Low Grip Activation Zone**, **Low Grip Conditions**. The simulator uses these names. There is no DRS in 2026 and no DRS concept in the model.

| ID | Rule | Value | Units | Article | Section, issue | Effective from | Status |
|---|---|---|---|---|---|---|---|
| AERO-01 | Adjustable parts | Front-wing flaps and the rear-wing flap, each with two fixed positions | – | C3.10.10, C3.11.6 | C, 21 | n/e | verified from FIA document |
| AERO-02 | Time to change position, at most | 400 | ms | C3.10.10, C3.11.6 | C, 21 | n/e | verified from FIA document |
| AERO-03 | Failure state | Returns to Corner Mode | – | C3.10.10, C3.11.6 | C, 21 | n/e | verified from FIA document |
| AERO-04 | Full activation | Front and rear both in Straight Mode, on driver command, inside an Activation Zone | – | B7.1.1(c) | B, 09 | n/e | verified from FIA document |
| AERO-05 | Partial activation | Front in Straight Mode, rear in Corner Mode | – | B7.1.1(d) | B, 09 | n/e | verified from FIA document |
| AERO-06 | Who may use it | Any driver once notified that the system is enabled. B7.1 sets no gap to another car | – | B7.1.2(a) | B, 09 | n/e | verified from FIA document; "no gap needed" also stated by formula1.com |
| AERO-07 | Low Grip Conditions | Only partial activation, and only in Low Grip Activation Zones | – | B7.1.2(b) | B, 09 | n/e | verified from FIA document |
| AERO-08 | Zones: notice given by the FIA to teams before the event; may be changed for safety | 4 | weeks | B7.1.1(e), (f) | B, 09 | n/e | verified from FIA document; zone positions are per-event data (section 5) |

### 4.11 Power unit energy

FIA terms: **ERS-K**, **Energy Store (ES)**, **Recharge** (harvesting energy with the ERS-K), **Overtake** (a mode allowing extra Recharge and an alternative power profile), **Boost** (driver-selected), **Detection Line**, **Activation Line**, **Detection Gap**. Formula 1's own material says "Overtake Mode" and "Boost Button".

| ID | Rule | Value | Units | Article | Section, issue | Effective from | Status |
|---|---|---|---|---|---|---|---|
| EN-01 | ERS-K electrical power, at most | 350 | kW | C5.2.7 | C, 21 | Round 1 | verified from FIA document |
| EN-02 | Deployment limit against speed, Overtake not active | Formulas in section 3 | kW | C5.2.8(i) | C, 21 | Round 1 | verified from FIA document |
| EN-03 | Deployment limit against speed, Overtake active | Formulas in section 3 | kW | C5.2.8(ii) | C, 21 | Round 1 | verified from FIA document |
| EN-04 | Deployment limit on specified circuit sectors below 310 km/h, Race or Sprint | 250 | kW | C5.2.8(iii) | C, 21 | Round 4 | verified from FIA document; which sectors is per-event data |
| EN-05 | ES state-of-charge window | 4 | MJ | C5.2.9 | C, 21 | Round 1 | verified from FIA document |
| EN-06 | Recharge per lap, base | 8.5 | MJ | C5.2.10 | C, 21 | Round 1 | verified from FIA document |
| EN-07 | Recharge per lap at designated circuits | 7 (8 in rounds 1–3) | MJ | C5.2.10(i) | C, 21 | Round 4 for 7 MJ | verified from FIA document; which circuits is per-event data |
| EN-08 | Recharge floor in Sprint Qualifying and Qualifying | 5 in Issues 16–19; 4 from Issue 20 (2026-08-05), which reads "5 4" (tracked change) | MJ | C5.2.10(ii) | C, 16–21 | 5 MJ from 2026-02-27; 4 MJ from 2026-08-05 | verified (5 MJ); unverified (4 MJ, section 7) |
| EN-09 | Extra Recharge with Overtake | 0.5 | MJ per lap | C5.2.10(iii) | C, 21 | Round 1 | verified from FIA document |
| EN-10 | No Recharge limit | On laps behind the Safety Car in Low Grip Conditions | – | C5.2.10 | C, 21 | n/e | verified from FIA document |
| EN-11 | MGU-K torque, at most | 500 | Nm | C5.2.11 | C, 21 | n/e | verified from FIA document |
| EN-12 | A "lap" for energy accounting | Timing line to timing line; entering the pit lane ends the lap | – | C5.2.2 | C, 21 | n/e | verified from FIA document |
| EN-13 | Reduced qualifying Recharge limits: events per season at most, and of those below 5 MJ at most | 12 and 4 | events | B7.2.1(c) | B, 09 | n/e | verified from FIA document |
| EN-14 | Overtake in qualifying and practice | Always active when enabled | – | B7.2.3(b) | B, 09 | n/e | verified from FIA document |
| EN-15 | Overtake in a race: activation | Active from the Activation Line if the car was closer than the Detection Gap to another car at the Detection Line; otherwise switched off there | – | B7.2.3(c) | B, 09 | n/e | verified from FIA document |
| EN-16 | Detection Gap | 1 | s | Per-event FIA information, not an article | – | n/e | from secondary source (formula1.com, PlanetF1) |
| EN-17 | Overtake after the start or a resumption | Enabled when the leader first crosses the Detection Line | – | B7.2.2(b) | B, 09 | n/e | verified from FIA document |
| EN-18 | Overtake in Low Grip Conditions | Disabled | – | B7.2.2(d) | B, 09 | n/e | verified from FIA document |
| EN-19 | Power reduction rules (harvesting at full throttle and ramp-down) | Values in section 3 | kW, kW/s | C5.12.4–C5.12.7 | C, 21 | See section 3 | verified from FIA document, with the gaps in section 7 |

### 4.12 Fuel and mass

| ID | Rule | Value | Units | Article | Section, issue | Effective from | Status |
|---|---|---|---|---|---|---|---|
| FUEL-01 | Fuel energy flow, at most | 3000 | MJ/h | C5.2.3 | C, 21 | Round 1 | verified from FIA document |
| FUEL-02 | Fuel energy flow below 10,500 rpm, at most | 0.27 × rpm + 165 | MJ/h | C5.2.4 | C, 21 | n/e | verified from FIA document |
| FUEL-03 | Fuel sample that must remain | 0.70 | litre | C6.5.2 | C, 21 | n/e | verified from FIA document |
| FUEL-04 | Maximum race fuel mass | None found in Article C6 | kg | C6 | C, 21 | n/e | unverified (the article was not read in full) |
| MASS-01 | Minimum mass, race | 724 + Nominal Tyre Mass | kg | C4.1 | C, 21 | n/e | verified from FIA document (to check, section 7) |
| MASS-02 | Minimum mass, qualifying | 726 + Nominal Tyre Mass | kg | C4.1 | C, 21 | n/e | as MASS-01 |
| MASS-03 | Heat Hazard mass increase in a race | 5 | kg | C4.6 | C, 21 | n/e | verified from FIA document |

### 4.13 Power-unit allocation and grid penalties

| ID | Rule | Value | Units | Article | Section, issue | Effective from | Status |
|---|---|---|---|---|---|---|---|
| PU-01 | Base allocation per driver | 3 engines, 3 turbochargers, 3 exhaust sets, 2 energy stores, 2 control electronics, 2 MGU-K, 5 of each ancillary | units | B8.2.2 | B, 09 | n/e | verified from FIA document |
| PU-02 | 2026 allowance: extra units of each element | 1 | units | B8.2.3 | B, 09 | n/e | verified from FIA document |
| PU-03 | Penalty, first extra element of a type | 10 | grid places | B8.2.8 | B, 09 | n/e | verified from FIA document |
| PU-04 | Penalty, later extra elements of that type | 5 | grid places | B8.2.8 | B, 09 | n/e | verified from FIA document |

## 5. Per-event values that are not in the regulations

Under B7.2.1(b) and B7.1.1(e) the FIA gives these to the teams at least four weeks before each event. The simulator stores them as event overrides. All are `unverified` until an event document is read for each race.

| Value | Public source found in Stage 0 | Status |
|---|---|---|
| Straight Mode Activation Zones (start and end) | FIA "Competition Notes – Circuit Map" PDF per event. Zone positions are on the drawing only, not in the text | unverified |
| Number of Straight Mode zones per circuit | PlanetF1 list (before São Paulo): Australia 5, China 4, Japan 2, Miami 3, Canada 3, Monaco 0, Barcelona 4, Austria 4, Britain 4, Belgium 5, Hungary 4, Netherlands 2, Italy 4, Spain 2, Azerbaijan 2, Bahrain (Sepang) 4, Singapore 5, United States 2, Mexico 3, Brazil 2 | from secondary source. The FIA Canada map text shows labels SM A1 to SM A4, which does not match "3"; unresolved |
| Low Grip Activation Zones | Same circuit map | unverified |
| Overtake Detection Line and Activation Line | Same circuit map, as text ("30 m after T11" style) | unverified per event |
| Detection Gap | Not found in an FIA document; 1 s in secondary sources | from secondary source |
| Recharge limit per session type | Not found in any public FIA document | unverified |
| "Specified circuit sectors" for the 250 kW limit | Not found | unverified |
| Mandatory race tyre specifications and compound nominations (which of C1–C5 is hard, medium, soft) | Pirelli press releases | from secondary source |
| Pit-lane speed limit if not 80 km/h | Race Director's notes | unverified |
| Sector lengths, speed-trap position | FIA circuit map, as text | verified for Canada only |

## 6. Not covered, and work carried into Stage 2

- Section F (Operational) has not been read. Sections D and E are not relevant.
- FIA-F1-DOC-034, -058 and -111, which the Technical Regulations cite for vehicle fundamentals, Boost and Low Grip power curves, were not found.
- The size of the VSC delta time, the Safety Car's lap time and how the restart type is chosen are not in the articles read.
- Only Section C Issues 16, 17 and 21 were compared, and only for C5.2 and C5.12. **Stage 2 task:** download every 2026 issue of Sections A, B and C into `reference/regulations/`, compare the articles listed in section 4 across issues, and fill in every blank "Effective from".
- **Stage 2 task:** read the FIA circuit map and event notes for each of the 23 events and fill in section 5.

## 7. To verify by eye

**Update, 2026-11-11 (D-034).** Every rule in the regulation files was checked against the text of all 13 issues in force during the 2026 races (`f1sim data check-regulations`: 72 match, 3 tracked changes, 0 mismatches). Their effective dates are now established from 2026-02-27. The seven items below now stand as follows:

| Item | Status |
|---|---|
| 1. C5.2.10(ii) qualifying floor | 5 MJ in Issues 16–19. Issues 20–21 read "5 4" (tracked change). Entered as EN-08: 4 MJ from 2026-08-05, still `unverified`. **A look at the PDF page is still worth it** |
| 2. C5.12.6 −250 kW floor | Absent from Issue 18 on (the cap there reads 700 kW). Not located reliably in Issues 16–17. **Still open** (used from Stage 4) |
| 3. A2.2.1 columns | **Resolved:** PTS-02 to PTS-04 match the table in Issues 02 and 03 |
| 4. B6.3.6 wet exemption | **Resolved:** not required of a driver who used intermediate or wet tyres; 30 s instead of disqualification if the race is suspended and not restarted |
| 5. B2.5.4(b)(iv) order | **Resolved:** Qualifying classification order (A-02 confirmed) |
| 6. C4.1 minimum mass | Not checked; the simulator does not use it |
| 7. Canada Straight Mode zones | **Resolved:** the FIA map lists four, A1 to A4 |

The original list follows. These items needed a person to open the PDF; each takes a minute or two.

1. **C5.2.10(ii), Section C Issue 21:** the Qualifying Recharge floor prints as `5 4MJ`. Is it 4 MJ? (B7.2.1(c) speaks of limits "below 5 MJ", which fits 4.)
2. **C5.12.6, Issues 17 to 21:** is the −250 kW floor on ERS-K power still there, and from which issue was it removed?
3. **A2.2.1:** do the three reduced-points columns match PTS-02 to PTS-04?
4. **B6.3.6:** the wording of the wet-race exemption from the two-specification rule.
5. **B2.5.4(b)(iv):** the order among drivers sent to the back of the grid.
6. **C4.1:** minimum mass of 724 kg and 726 kg plus Nominal Tyre Mass.
7. **Canada circuit map:** three or four Straight Mode zones?

## 8. How this becomes data

Regulations are stored as versioned files, not code: one YAML file per group under `f1sim/config/regulations/2026/`, each parameter carrying `value`, `units`, `article`, `section`, `issue`, `effective_from`, `effective_to` and `status`. The loader picks the entry in force on the event date, then applies any event override. Every experiment records the regulation versions it used. The format is in `CONTRACTS.md`.

**Built in Stage 1 (2026-11-11):**
- `points.yaml`: PTS-01 to PTS-05.
- `race.yaml`: RACE-01 to RACE-04, RACE-08, and GRID-04 (the 15-place back-of-grid threshold, added in Stage 2c for the computed grid).
- `tyres.yaml`: TYR-05.
- `energy.yaml`: EN-05, EN-06, EN-07 (two versions, 8 MJ then 7 MJ from 2026-04-28) and EN-09.
- `issues.yaml`: the section 2 issue history.

Rules marked "n/e" in this digest are entered as in force from 2026-01-01, with that note (A-01). The Stage 1 engine applies PTS-01, RACE-01 (via the scheduled-lap count), RACE-08 and TYR-05. The other rules join the files as the models that use them are built.

## Sources

- FIA regulations index: https://www.fia.com/regulations/category/110 and archive https://www.fia.com/regulation/category/110
- Section A Issue 03: https://www.fia.com/system/files/documents/fia_2026_f1_regulations_-_section_a_general_provisions_-_iss_03_-_2026-06-25.pdf
- Section B Issue 09: https://www.fia.com/system/files/documents/fia_2026_f1_regulations_-_section_b_sporting_-_iss_09_-_2026-10-01.pdf
- Section C Issue 21: https://www.fia.com/system/files/documents/fia_2026_f1_regulations_-_section_c_technical_-_iss_21_-_2026-10-19.pdf
- Section C Issue 17: https://www.fia.com/system/files/documents/fia_2026_f1_regulations_-_section_c_technical_-_iss_17_-_2026-04-28.pdf
- Section C Issue 16: https://www.fia.com/system/files/documents/fia_2026_f1_regulations_-_section_c_technical_-_iss_16_-_2026-02-27.pdf
- FIA Final Starting Grid, 2026 São Paulo GP (Document 59): https://www.fia.com/system/files/decision-document/2026_sao_paulo_grand_prix_-_final_starting_grid.pdf
- FIA Circuit Map, 2026 Canadian GP (Document 9): https://www.fia.com/system/files/decision-document/2026_canadian_grand_prix_-_competition_notes_-_circuit_map_v2.pdf
- Miami rule changes explained (secondary): https://www.motorsport.com/f1/news/f1-rule-changes-ahead-of-miami-gp-explained-whats-changing-and-why/10815017/
- Formula 1 key terms for 2026 (secondary): https://www.formula1.com/en/latest/article/explained-the-new-key-terms-for-formula-1s-new-for-2026-rules.3T5BU6TC9quGcIpGzoWkY0
- Straight Mode zones per circuit (secondary): https://www.planetf1.com/news/fia-brazilian-grand-prix-2026-interlagos
- Pirelli 2026 compound range (secondary): https://www.formula1.com/en/latest/article/pirelli-confirm-2026-tyre-compounds-as-f1-gets-set-for-a-new-era-of.6la0zKVsCYwWk9AAISz4Yw
- Bahrain Grand Prix moved to Sepang (secondary): https://www.mclaren.com/racing/formula-1/2026/malaysia-to-host-the-2026-bahrain-gp/
- Calendar and sprint weekends: https://api.jolpi.ca/ergast/f1/2026.json and https://api.openf1.org/v1/meetings?year=2026
