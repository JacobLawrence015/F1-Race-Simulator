# Stage plan (revised after Stage 0)

Version 1, 2026-11-10. The brief's Section 17 stays the base. This file records what Stage 0 changes, and what needs your decision before Stage 1.

**Status, 2026-11-11:**
- Stage 0b: done (LOG.md, session 2; commit `a36d70d`).
- Stage 1: done; you said "continue".
- Stage 1b: done; you said "continue". Rounds 1 to 20 and pre-season testing are frozen; rerun after rounds 21 to 23 to add them.
- Stage 2 is split (D-029):
  - 2a (tables, crosswalk, snapshots, DataView, event selection): done; you said "continue".
  - 2b (file importer and templates): done; you said "continue".
  - 2c (FIA documents, official and computed grids, penalties, circuit lengths): done. The São Paulo acceptance test passes, and all 20 completed races match.
  - 2d (regulation files checked against all 13 issues; compound nominations): done; you said "continue". **Stage 2 is complete.**
- Stage 3 (validation harness, model v0, baselines, `MODEL_PERFORMANCE.md` v0): done; you said "commit, then continue" (commit `95cb318`).
- Stage 4 is split (D-042):
  - 4a (lap filters, race fits, curve comparison, model v1, component metrics, telemetry freeze): done; you said "yes, continue" (commit `6cfe440`).
  - 4b (circuit segmentation, segment-type car profiles, clipping index, Ferrari segment gain and loss for one event): done; you said "continue" (commit `ebfbeab`). This met Stage 4's done criterion of a segment-level Ferrari explanation for one event (Mexico City).
  - 4c (energy model in the engine, inert by default; experiment schema 2; driver traits; Ferrari profile): done and at its checkpoint, 2026-11-13. **Stage 4 is complete.**
- Stage 4c was committed on your "commit, and continue" (commit `99f577e`).
- Stage 5 is split (D-050):
  - 5a (non-starts, retirements, Safety Car, VSC, red flag; model v2; experiment schema 3; the 2023–2025 OpenF1 race history, D-051): done; you said "yes" to committing it (commit `a9b9e76`). v2 is kept over v1.
  - 5b (per-circuit pit-lane loss, stationary-time distributions, double stacks, overtaking calibration, the Overtake feasibility check; model v3, D-052): done; you said "commit and continue" (commit `4e13303`). **v3 is not kept; v2 stays current.** The engine keeps the new pit features, which are off unless given.
  - 5c (strategy policies, plans that differ between cars, team orders; model v4, D-053): done; you said "yes commit, then fix the tyre costs" (commit `c2e350d`). **v4 is not kept.** The engine keeps the policy layer, which is off unless given.
  - R-26 fix (tyre costs fitted to the plans teams chose; model v5; `f1sim validate plans`, D-054): done; you said "commit, then v5b" (commits `f661488` and `b0bb77f`). v5 and v5b both pass the rule, by an RPS margin far inside its interval. **v5b is the current model:** you chose it over v5, which wins the tie-break by 0.000001, because it keeps v2's lap-time accuracy. Its plans are now MEDIUM to HARD. Lap times and plans disagree about wear (R-27).
  - 5d (weather in the engine; weather from the pre-start notices, model v6; scenario profiles; D-055): done; you said "commit and continue" (commit `e9df827`). **v6 is not kept; v5b stays current.** **Stage 5 is complete.**
- Stage 6 is split (D-056):
  - 6a (real races as inputs; manual strategies and `f1sim strategy`; per-car policies; the comparison on common random numbers, `f1sim compare`): done; you said "only commit" (commit `b2e921e`), and later "lets carry on".
  - 6b (the optimiser, `f1sim optimise`; the race strategies are scored in; the Pareto front; the manual-versus-optimised report under both sets of tyre costs; D-057): done; you approved the storage format and said "commit and continue" (commit `c739711`). **Stage 6 is complete.**
- Stage 7 is split (D-058):
  - 7a (stored optimiser runs; real races in `f1sim simulate`; `f1sim inspect`, `f1sim report`, `f1sim experiments list/show/compare`; experiment schema 4, D-059): done; you approved my four recommendations and the commit (commit `bab663f`).
  - 7b (`f1sim plot`, `f1sim export`, `f1sim segments map`, calibration graphs, D-060; an engine fix found on the way, D-061): done, 2026-12-23; you said "commit, delete the duplicate and continue" (commit `82036b9`). **Stage 7 is complete.**
- Stage 8 is split (D-062):
  - 8a (calibration review: the three v7 variants; `f1sim sensitivity`, D-063): done, 2026-12-23; you said "yes, switch to v7b, commit and continue" (D-064). **v7b is the current model.**
  - 8b (rounds 21 to 23 frozen, with your permission; the holdout evaluated once, with the final model, by the protocol of D-065): done, 2026-12-23; you said "yes, commit and start 8c" (commit `4e1fc85`). v7b beats the baselines on all six races.
  - 8c (performance, D-067; the starting grid, D-068; README and user guide): done, 2026-12-23; you said "yes, commit and open the six held-back races" (commit `b8d7d8f`). The races are open since (D-069). **Stage 8 is complete.**
- Stage 9, the what-if page (D-070), is new work after the brief's stages. You approved its plan on 2026-12-23. It has three steps:
  - 9a (behind the page: the prepared races, the answers and the local server, `f1sim app`): done, 2026-12-23; you said "yes, commit and build the page" (commit `ede6b25`).
  - 9b (the page itself, by the approved mock-up): done, 2026-12-26; you said "yes, commit and start step 3" (commit `a5d909e`).
  - 9c (examples from real grid drops, user guide, README): done, 2026-12-26; you said "yes, commit, change the version to 1.1.0, tag and push" (commit `fe4b23a`).

## 1. Decisions needed from you

**Outcome, 2026-11-10: all nine approved as recommended. For P-002 the user chose option C (Claude Code on the Windows machine).**

Full reasoning for each is in `DECISIONS.md` under the same ID.

| ID | Question | Recommendation | Why it is yours to decide |
|---|---|---|---|
| P-001 | **Data sources.** FastF1 now needs a paid F1TV account for most features. Build on OpenF1, Jolpica and FIA documents, with FastF1 as an optional add-on? | Yes | Changes a named source and defers the FastF1 adapter listed for Stage 2 |
| P-002 | **Who runs the code.** I cannot run anything on your computer. Choose a working protocol (section 2) | Option C if you are willing to use a tool that runs on your PC; otherwise A | Changes how test evidence is produced |
| P-003 | **Existing code.** Move the five existing `.py` files to `legacy/` at the start of Stage 1 and import `tracks.py` as `assumed` overtaking priors? | Yes | Your files; the brief said there were none |
| P-004 | **Circuit history window.** Without FastF1, circuit history (Safety Car rates, pit-lane times) covers 2023–2025 instead of 2018–2025. Accept? | Yes for now | Affects simulation results |
| P-005 | **Holdout races.** Rounds 10, 14 and 18, plus rounds 21, 22 and 23 once they are run | Yes | The brief asks for the set to be recorded; it must be fixed before any tuning |
| P-006 | **Freeze the raw data early.** Download all completed 2026 timing data right after the Stage 1 skeleton works, ahead of the rest of Stage 2 | Yes | Reorders the plan |
| P-007 | **Pre-start notices in backtests.** Allow timestamped race-control and weather records dated before the scheduled start (for example the FIA's rain-risk message), while all race laps and results stay blocked | Yes | Touches the leakage rule |
| P-008 | **Three factual notes for `SPEC.md`:** the calendar has 23 races (Bahrain was reinstated at Sepang); FastF1 needs F1TV; existing code is present | Add as dated notes, original text unchanged | `SPEC.md` changes only with your approval |
| P-009 | **Strict-mode minimum data table** in `MIN_DATA.md` | Approve as a starting point | Thresholds decide when strict mode refuses to run |

## 2. Working protocol options (P-002)

The brief assumes the assistant can run code and tests itself. In this session that is true only inside a separate Linux workspace with Python 3.13, no `pyarrow`, no `fastf1` and no internet from code.

| Option | How it works | Evidence you get | Cost and risk |
|---|---|---|---|
| **A. Bridge** | I write files into this folder and run what I can in my workspace. You run one PowerShell command per checkpoint and paste the summary | My Linux results plus your Windows results | A few minutes of your time per step. Windows-only failures surface one round-trip late. Parquet and download code is first run by you |
| **B. Bridge with installs** | As A, and you allow package installs in this workspace's network settings. A new chat is needed for the change to take effect | As A, with Parquet tests also run by me | Still not Windows; still no live downloads from my code |
| **C. A tool that runs on your PC** | Use an assistant that executes commands in the project folder itself, for example Claude Code on Windows. Start it with the resume prompt in the brief's Appendix A | Tests, downloads and git run where the software will live | A different tool to set up. The documents in `docs/` are written so that any new session can continue from them |

Option C matches the brief as written and removes risk R-03. Options A and B work, more slowly, and every report will mark what was run where.

## 3. Changes to the plan

| Stage | Change | Reason |
|---|---|---|
| 0b (new, small) | You run `probes/probe_env.py` and `probes/probe_sources.py` and answer P-001 to P-009. Seven regulation values are checked by eye | Closes every NOT RUN item in the Stage 0 reports |
| 1 | Add: create the Python environment and pin dependencies; move the old scripts if P-003 is approved; record the first run time on your laptop | Housekeeping the brief did not need to mention |
| 1b (new, moved forward from Stage 2) | A minimal, resumable downloader for OpenF1 and Jolpica timing data. Freeze raw copies of every completed 2026 session (no telemetry yet): about 1,100 and 450 requests | Risk R-01. Raw data in hand protects everything after it |
| 2 | Adapters for OpenF1, Jolpica and FIA documents (starting grid, circuit map). FastF1 adapter becomes optional. Add: the identifier crosswalk; the compound-nominations table; comparing every 2026 regulation issue to fill in effective dates; per-event values from FIA documents | P-001; gaps found in Stage 0 |
| 2 | Acceptance test for the computed grid: the 2026 São Paulo Grand Prix must match the FIA grid in all 22 positions | A real, already-verified case |
| 3 | Holdout fixed as in P-005 before any metric is looked at. Baselines that give only an order are converted to probabilities walk-forward | Keeps the comparison fair |
| 4 | Order inside the stage: lap filters, tyre model, pace model, circuit segmentation, lap-number trend, clipping index. Telemetry is downloaded here, only for the sessions needed | Each step feeds the next |
| 5 to 8 | Unchanged | – |

Testing and validation are not skipped or shortened anywhere.

## 4. The plan at a glance

| Stage | Outcome | Done when |
|---|---|---|
| 0 | Discovery and design | You approve the design (this checkpoint) |
| 0b | Open items closed | Probe output received; decisions recorded |
| 1 | Walking skeleton | `f1sim simulate --demo -n 1000` runs on Windows; determinism, reproduction and integrity tests pass; run time recorded |
| 1b | Raw 2026 data frozen | Every completed session's timing data is cached and hashed; a rerun works offline |
| 2 | Data acquisition | A completed race is fetched into a snapshot; bad files are rejected with row-level errors; leakage test passes |
| 3 | Validation harness | Backtest over all completed non-holdout races produces the baseline table |
| 4 | Performance models | Component metrics; backtest compared with Stage 3; segment-level Ferrari gain and loss for one event |
| 5 | Race dynamics | Behaviour tests pass; backtest compared with earlier stages |
| 6 | Strategy | Reproducible optimisation; manual against optimised with paired intervals |
| 7 | Reporting | Reports, graphs, exports, `inspect`, history |
| 8 | Validation campaign | Holdout evaluation, calibration review, sensitivity analysis, user guide |
| 9 | What-if page | `f1sim app` opens a page that answers "what if this driver had started there?" for every race and driver, with the numbers of `f1sim simulate` |

## 5. The rest of the 2026 season

Three races remain: Las Vegas (22 November UTC), Qatar (29 November) and Abu Dhabi (6 December). They matter in two ways:

- They are the only races that cannot have leaked into anything, which is why they are in the proposed holdout.
- They are the only chance this year to measure how soon data are published after a session.

Predicting them before they happen would need Stages 1 to 3 finished first. That is not promised.

## 6. Next step

On your "continue", and with P-001 to P-009 answered: Stage 0b if anything is still open, then Stage 1.
