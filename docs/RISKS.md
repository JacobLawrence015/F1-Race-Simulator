# Risks and unknowns

Version 0 (Stage 0), 2026-11-10. Reviewed at every stage checkpoint.

## Risks

| ID | Risk | Likelihood | Impact | What reduces it |
|---|---|---|---|---|
| R-01 | **A data source changes or closes again.** Formula 1 put its data API behind a sign-in in October 2026. OpenF1 and Jolpica are unofficial and volunteer-run, and Jolpica has said its free limits will fall | High: it has just happened once | High: no data, no calibration, no backtests | Download and freeze the raw 2026 timing data early (proposal P-006). Everything is rebuilt from the raw cache, offline. Adapters are separate and replaceable. **Done 2026-11-11 for rounds 1 to 20 and testing** (1,237 responses, hashed, offline rerun proven; D-025). Rounds 21 to 23 are added by rerunning after each race. Telemetry and pre-2026 history are not frozen yet |
| R-02 | **FastF1 needs a paid F1TV account** for most features | Certain | Medium: the brief names it as a source; history before 2023 depends on it | Decision P-001: OpenF1 and Jolpica as the base, FastF1 optional |
| R-03 | **The assistant cannot run anything on your computer**, and its own workspace lacks `pyarrow`, `fastf1` and internet access from code | **Closed 2026-11-10** | – | P-002 option C: work runs in Claude Code on the Windows machine; tests, downloads and git run there |
| R-04 | **No public energy, active-aero or fuel data** | Certain | Medium: those model parts rest on assumptions | A small, configurable model; every assumption labelled; sensitivity analysis names the ones that matter |
| R-05 | **Small sample.** Twenty races so far, three under earlier energy rules, at least one wet | Certain | High for any accuracy claim | Bootstrap intervals over races; a frozen holdout; conclusions worded to match the uncertainty |
| R-06 | **Regulations change often and were read by machine.** Nine Sporting issues and thirteen Technical issues exist for 2026. Three extracted values were garbled by tracked changes | Medium | Medium: a wrong rule value in a backtest | Seven items to check by eye (`REGULATIONS.md` section 7). Versioned regulation files. Stage 2 compares all issues |
| R-07 | **Per-event FIA values are not public** (Recharge limits per session, the 250 kW sectors) | High | Low to medium | Stored as `unverified` event overrides; base values used and flagged |
| R-08 | **Names and numbers differ between sources**, and drivers change mid-season | High | Medium: silent mismatches would corrupt estimates | One crosswalk; an unresolved name is an error, never a skipped row |
| R-09 | **Source quirks.** OpenF1 "overtakes" are position changes without location; `tyre_age_at_start` was 0 in 79 of 80 race stints; `gap_to_leader` mixes numbers and text; `rainfall` is on/off; lap 1 is timed differently by OpenF1 and Jolpica | Certain | Medium | Validation rules per table; cross-source checks; every discrepancy logged with the value chosen. **Stage 2a:** a 3-hour disagreement on the Miami race start, which would have caused leakage, is now handled by D-026. Source conventions are in D-028. **Stage 4b, telemetry:**
- OpenF1 car data sometimes holds stale values. In the Hungary race this hit every driver, from about lap 7, with 80% of samples repeated, so that race's telemetry is unusable.
- Samples are sometimes dropped, with gaps up to about 1.5 s.
- OpenF1's lap start times can disagree with its car-data clock.
- Some FIA circuit maps give no sector lengths (Red Bull Ring).
- All four are handled in D-047 by filters, alignment and a timed-sector fallback, and their counts are reported |
| R-10 | **Leakage through timestamps.** A wrong `available_from`, or a source revising old sessions after the race | Medium | High: backtests would flatter the model | `available_from` on every record; one read path; leakage tests in the normal suite; snapshots are hashed and never edited |
| R-11 | **Over-fitting.** Many settings, few races | High | High | Holdout races untouched until the end; settings recorded in `DECISIONS.md` before use; added complexity must lower held-out error |
| R-12 | **Scope.** Eight stages of work | High | High: no usable result for a long time | A working end-to-end skeleton in Stage 1; every stage leaves something that runs; checkpoints |
| R-13 | **Tiny numeric differences between Linux and Windows** can flip an overtake and change a hash | Low | Medium: false alarms in regression tests | Platform-tagged hashes; Windows is the reference |
| R-14 | **Python 3.15 is one month old** | Happened once (PyYAML has no 3.15 wheel) | Low | Code kept compatible with 3.13 and later; PyYAML built as pure Python (D-019); 3.14 has every wheel as a fallback |
| R-22 | **fia.com has no API.** Documents are read from HTML pages and PDF text, so a layout change can break parsing; that has already happened once, with the two page templates | Medium | Medium: grids, penalties and circuit lengths missing | Parsers raise on anything unreadable rather than returning nothing (D-033). Raw pages and PDFs are frozen. Tests use both known layouts |
| R-23 | **Windows Smart App Control blocks compiled package files.** It is in enforce mode on this PC and judges unsigned `.pyd` files by Microsoft's cloud reputation. The verdicts changed overnight on 2026-11-12, and they also change from hour to hour | Happened (2026-11-12) | High: pandas would not import, so nothing past the engine ran | **Resolved 2026-11-12: you switched Smart App Control off** (state 0), after a Python 3.14 environment was tried and pyarrow was blocked there instead. The cost is a lost layer of protection. In return, the assistant follows the extra-care rules in D-036 for every download, install and new site. Settings are never changed, and blocks are never worked round, from the code side |
| R-24 | **The neutralisation model is not validated by any outcome.** With one fixed plan per car, Safety Cars, VSCs and red flags hardly move the backtest metrics (v2b ties v2, D-050). The catch-up ratio, queue gap, restart gap and pit bypass are assumed | Certain until Stage 5c | Medium: Safety Car strategy calls rest on it | Check simulated against real gap compression at restarts and pit-loss savings under neutralisation (Stage 5b pit data); backtest again once cars react to a Safety Car (5c) |
| R-21 | **Stored experiment size.** A named 1,000-simulation demo experiment takes about 72 MB, mostly the lap table; zstd would save only about 19% | Certain | Low now, higher with many experiments | Reconsider in Stage 7 (for example, not storing sector times while they are a fixed split, or a smaller lap table by default). Changing the stored format needs your approval |
| R-15 | **Run time of the optimiser** | Medium | Medium | Staged evaluation; profiling first; worker processes; store summaries only for screening runs |
| R-16 | **Terms of use.** The APIs are unofficial; FIA documents and timing data belong to their owners; FastF1 sign-in uses your F1TV account | Medium | Unknown | Personal, non-commercial use; polite request rates; raw data kept local and git-ignored, never redistributed. You should read each source's terms; this is not legal advice |
| R-17 | **Circuits with no usable history:** Madrid (new) and Sepang (last raced in 2017) | Certain for those events | Medium there | Best-effort mode with global rates and wide intervals; limits stated in the report |
| R-18 | **Wet races.** The weather model starts wholly assumed | Certain when it rains | High for those races | Clear warning in the report; calibrate on the 2026 wet and mixed races; expect poor calibration |
| R-19 | **Context lost between sessions** | Medium | Medium | `SPEC.md`, `CONTRACTS.md`, `DECISIONS.md`, `LOG.md` kept current; the resume prompt in the brief |
| R-20 | **Telemetry volume and rate limits.** Roughly 2,900 driver-session downloads for 2026; size not measured | Medium | Low to medium: slows Stage 4 | Timing data first; telemetry only for the sessions a model needs; resumable downloads |

## Unknowns, and how each gets resolved

| ID | Unknown | Resolved by |
|---|---|---|
| U-01 | Which Python your PowerShell starts, and whether the packages install on 3.15 | **Resolved 2026-11-10:** `python` is 3.14.7, `py` and uv find 3.15.2; the core packages install from wheels; PyYAML needs its pure-Python build (D-018, D-019) |
| U-02 | Raw responses, exact counts and rate-limit headers from OpenF1 and Jolpica on your connection | **Resolved 2026-11-10:** 30/30 requests OK, counts in LOG.md session 2; no rate-limit headers sent, so A-06 stays an assumption |
| U-03 | What FastF1 returns without and with sign-in; whether its 2026 telemetry has any aero or energy channel | `probes/probe_fastf1.py`, only if you want FastF1 |
| U-04 | Whether the MultiViewer circuit API (corner positions) is reachable and what it holds | **Resolved 2026-11-10:** reachable from the Windows machine; returns corners, marshal sectors and a `pitLoss` estimate (secondary source) |
| U-05 | How soon after a session the data appear | Run the probe after a Las Vegas session (20–22 November) |
| U-06 | The seven regulation items to verify by eye | **Mostly resolved 2026-11-11 (D-034):** items 3, 4, 5 and 7 settled from the text; item 1 narrowed to a tracked change (still worth a look at the PDF page); item 2 partly open; item 6 not needed |
| U-07 | Whether per-event Recharge limits are published anywhere | Read the FIA event notes for two or three events in Stage 2 |
| U-08 | Whether OpenF1's tyre ages can be trusted in 2026 | **Partly answered 2026-11-12:** 226 of 1,127 race stints in the scored races start with a non-zero age. The rest read 0, which is wrong for any set used earlier in the weekend. The cross-check against earlier sessions is still to do (Stage 4b or 5, with the sets-available model) |
| U-09 | Whether the effect of Overtake can be measured at the Detection Gap with timing data this coarse | A feasibility check at the start of Stage 5 |
| U-10 | Telemetry size per session | **Resolved 2026-11-12:** OpenF1 `car_data` averages 4.76 MB served and 0.23 MB stored per driver-session (Q and R). The 748 files of the 17 scored races are 3.56 GB served and 174 MB stored, and took 28 minutes (D-042) |
| U-11 | How many 2026 races were wet or mixed | **Partly resolved 2026-11-12:** of the 17 scored races, 3 had laps on intermediate or wet tyres (Interlagos 515 laps, Sepang 24, Villeneuve 7). Holdout races are not looked at |
