# Model performance

Backtest results for each model version. Every modelling change from Stage 3 onwards adds a row.

## Status

**Version 7, 2026-12-23.** Model v0 and three baselines were backtested on the 17 completed non-holdout 2026 races in Stage 3. Model v1 and two declared variants followed in Stage 4a, and model v2 (retirements and neutralisations) with two more in Stage 5a.
- v1 is better than v0 on probabilities, but still behind the plain qualifying-pace baseline on RPS.
- v2 is better than v1 on RPS, entirely through retirements. It is the first model ahead of the qualifying-pace baseline on RPS, by 0.003 [0.001, 0.004]; its finishing order is no better.
- **v3 (Stage 5b)** adds per-circuit pit loss, stationary-time spread and delays, double stacks and a calibrated pass rate. It was not kept: it does not lower RPS.
- **v4 (Stage 5c)** adds strategy contingency rules and plans that differ between cars. It was not kept either.
- **v5 (D-054)** fits the tyre costs to the plans teams chose (R-26). Its plans are now MEDIUM to HARD, as teams ran them. It passes the keep rule by an RPS margin of 0.000011, far inside its interval, so the forecast is effectively unchanged. Its engine tyre values predict lap times worse than v2's (R-27). **v5b is the current model:** the same, except that the engine keeps v2's lap-time tyre values. You chose it at the checkpoint over v5, which wins the declared tie-break by an RPS margin of 0.000001.
- **v6 (Stage 5d)** adds weather from the notices race control publishes before the start: the FIA rain risk and Low Grip Conditions. It was not kept: RPS rises by 0.000167. Interlagos, the one race with rain, gets better; Sepang, a damp start the model took for a wet one, gets worse. **v5b is still the current model.**
- **v7 (Stage 8a)** changes how the pace errors are spread. All three declared variants pass the keep rule and v7b has the lowest RPS, by 0.0002, inside its interval over races. **v7b is the current model:** you chose it at the checkpoint (D-064).
- **Holdout (Stage 8b): evaluated once.** On six races no model had used, v7b does better than on the 17 scored ones (RPS 0.090 against 0.129) and beats both main baselines in every race. The baselines improved too: these races were easier to predict.
- v0 is a deliberately minimal starting point (D-038), not a forecasting model anyone should rely on.
- Nothing in this project may yet be described as accurate.

## Rules for this file

- Each entry names:
  - the model version and its code version (git commit);
  - the data snapshot;
  - the regulation versions;
  - the seed;
  - the races used.
- Every metric is shown with a bootstrap interval over races. With about twenty races these intervals are wide; differences inside them are not findings.
- Holdout races never appear in this table until the final evaluation in Stage 8.
  - The holdout is rounds 10, 14 and 18, plus rounds 21, 22 and 23 once they are run (`DECISIONS.md` P-005, approved 2026-11-10).
  - Since Stage 3 they are also excluded from every model and baseline input (D-037).
- Predictions for race *k* use only information available before its scheduled start. Tests prove this on the real data (`tests/test_validation.py`).
- Results built on synthetic data are not recorded here.
- A model changed after its results were seen gets a new version and a new row. The earlier row is never edited.

Metric definitions: `MATHS.md` section 17, refined by D-039 (metrics) and D-040 (baseline probabilities).

## Model v0 and baselines

**Backtest `20261112T162052Z-backtest-763eb922`**, run 2026-11-12:
- **Model** v0 (D-038) on engine `stage1-skeleton`. Code is commit `c5ad6cd` plus the uncommitted Stage 2c to 3 work.
- **Data** snapshot `2026@20261112T160030Z-6be25813`.
- **Regulations** in force at each race's date (`config/regulations/2026`).
- **Runs.** Seed 20261112, 1,000 simulations per race. Bootstrap of 2,000 replicates over races, 95% percentile intervals.
- **Races (17).** Rounds 1 to 9, 11 to 13, 15 to 17, 19 and 20.
- **Command:**

  ```powershell
  uv run f1sim validate backtest -n 1000 --seed 20261112 --markdown
  ```

  On the same snapshot, rerunning gives the same numbers, for any worker count; only the backtest id carries a new date. After a new freeze and snapshot, the default snapshot changes, and so do the numbers.

**How to read the table:**
- Position error, Spearman and Kendall are computed over each race's classified finishers.
- Brier scores and log loss cover every starter.
- RPS is the ranked probability score over all finishing positions plus "not classified".
- Lower is better, except for Spearman and Kendall.

| Predictor | position error | Spearman | Kendall | Brier win | Brier podium | Brier points | Brier not classified | log loss win | RPS |
|---|---|---|---|---|---|---|---|---|---|
| simulator v0 | 2.36 [2.00, 2.74] | 0.776 [0.726, 0.831] | 0.635 [0.581, 0.690] | 0.023 [0.012, 0.035] | 0.076 [0.056, 0.097] | 0.218 [0.171, 0.261] | 0.190 [0.157, 0.222] | 0.089 [0.045, 0.143] | 0.158 [0.132, 0.186] |
| grid order | 2.57 [2.15, 3.02] | 0.731 [0.662, 0.801] | 0.595 [0.524, 0.666] | 0.029 [0.025, 0.034] | 0.071 [0.059, 0.083] | 0.185 [0.158, 0.210] | 0.154 [0.133, 0.175] | 0.113 [0.083, 0.162] | 0.139 [0.127, 0.152] |
| qualifying pace | 2.34 [1.99, 2.71] | 0.782 [0.732, 0.835] | 0.640 [0.587, 0.695] | 0.029 [0.025, 0.033] | 0.069 [0.058, 0.080] | 0.167 [0.143, 0.193] | 0.154 [0.133, 0.175] | 0.094 [0.084, 0.106] | 0.132 [0.119, 0.145] |
| long-run pace | 4.96 [4.56, 5.40] | 0.196 [0.062, 0.313] | 0.149 [0.050, 0.237] | 0.044 [0.041, 0.048] | 0.119 [0.107, 0.134] | 0.275 [0.241, 0.319] | 0.154 [0.133, 0.175] | 0.220 [0.168, 0.282] | 0.192 [0.174, 0.214] |

Paired differences, baseline minus simulator, by race. (S) means the simulator is better and (B) the baseline is better, where the interval excludes zero.

| Baseline minus simulator | position error | Spearman | Kendall | Brier win | Brier podium | Brier points | Brier not classified | log loss win | RPS |
|---|---|---|---|---|---|---|---|---|---|
| grid order | +0.21 [0.07, 0.39] (S) | -0.045 [-0.087, -0.012] (S) | -0.040 [-0.072, -0.013] (S) | +0.006 [-0.003, 0.015] | -0.006 [-0.015, 0.003] | -0.033 [-0.057, -0.006] (B) | -0.036 [-0.048, -0.024] (B) | +0.024 [-0.014, 0.053] | -0.019 [-0.035, -0.004] (B) |
| qualifying pace | -0.02 [-0.08, 0.03] | +0.006 [0.001, 0.013] (B) | +0.005 [-0.001, 0.012] | +0.006 [-0.002, 0.014] | -0.008 [-0.018, 0.002] | -0.051 [-0.074, -0.025] (B) | -0.036 [-0.048, -0.024] (B) | +0.005 [-0.038, 0.040] | -0.027 [-0.041, -0.012] (B) |
| long-run pace | +2.60 [2.13, 3.12] (S) | -0.580 [-0.712, -0.462] (S) | -0.486 [-0.582, -0.397] (S) | +0.022 [0.009, 0.033] (S) | +0.043 [0.020, 0.068] (S) | +0.058 [0.012, 0.111] (S) | -0.036 [-0.048, -0.024] (B) | +0.131 [0.054, 0.210] (S) | +0.034 [0.013, 0.057] (S) |

The simulator's log loss is also worse for podium (0.251 against 0.213 for qualifying pace, no clear difference) and much worse for points (1.190 against 0.520 to 0.582, baselines clearly better).

**What this shows:**
- **Finishing order.** v0 is as good as the qualifying-pace order, and better than the grid order, by 0.21 positions [0.07, 0.39]. That is expected: v0's pace comes from qualifying, and it lets a fast car that started from a penalty or the pit lane pass again. The largest gains over the grid are at Monza, Marina Bay and Interlagos, the races with the most grid penalties (6, 4 and 7 penalty notes). Monza and Marina Bay also had pit-lane starts.
- **Probabilities.** v0 is worse than the calibrated baselines for points, not classified and RPS, and its points log loss is about twice theirs.
  - The reason is known: v0 never retires a car, and its pace uncertainty is assumed, not calibrated. A driver it gives near-certain points, who then retires, costs about 6.9 in log loss.
  - The baselines fit their retirement rate and order noise on earlier races. v0 does neither.
- **Win probability.** No predictor is clearly better than v0. The intervals are wide.
- **Long-run pace from practice** is a poor predictor of the finishing order (Spearman 0.20). Fuel loads and run plans in practice are unknown, and this measure does not correct for them.
- **Sample size and conditions.**
  - 17 races. The first three ran under the earlier energy rules (D-034).
  - Three had laps on intermediate or wet tyres. Interlagos had 515 such laps, so it was largely wet; Sepang had 24 and Villeneuve 7.
  - v0 treats every race as dry.

**What later stages have to beat:** the qualifying-pace and grid baselines on every probabilistic metric, without losing the order metrics. The obvious first steps are a calibrated pace uncertainty (Stage 4) and a retirement model (Stage 5). Each change is kept only if held-out error falls (brief section 10.1).

## Model v1 (Stage 4a) and the variants tried

**Backtest `20261112T173419Z-backtest-ddd670c8`**, run 2026-11-12:
- **Models.** v0 (unchanged), v1 (D-044) and the declared variants v1b and v1c (D-045). The last model listed, v1, is the one the paired columns compare against.
- **Code** is commit `95cb318` plus the uncommitted Stage 4a work. The snapshot, seed, simulations, bootstrap and races are the same as for v0.
- **Command:**

  ```powershell
  uv run f1sim validate backtest -n 1000 --seed 20261112 --models v0,v1b,v1c,v1 --markdown
  ```

- **v0 reproduces.** Its columns are identical to the v0 section above.
- **Keep rule** (D-045, fixed before the first v1 result): RPS must fall on the paired comparison, and position error must not rise by more than 0.05.

| Predictor | position error | Spearman | Kendall | Brier win | Brier podium | Brier points | Brier not classified | log loss win | RPS |
|---|---|---|---|---|---|---|---|---|---|
| simulator v0 | 2.36 [2.00, 2.74] | 0.776 [0.726, 0.831] | 0.635 [0.581, 0.690] | 0.023 [0.012, 0.035] | 0.076 [0.056, 0.097] | 0.218 [0.171, 0.261] | 0.190 [0.157, 0.222] | 0.089 [0.045, 0.143] | 0.158 [0.132, 0.186] |
| simulator v1b | 2.36 [2.00, 2.74] | 0.774 [0.723, 0.830] | 0.632 [0.577, 0.689] | 0.024 [0.017, 0.032] | 0.068 [0.055, 0.081] | 0.196 [0.156, 0.237] | 0.187 [0.154, 0.220] | 0.089 [0.062, 0.123] | 0.148 [0.124, 0.173] |
| simulator v1c | 2.56 [2.11, 3.02] | 0.743 [0.675, 0.811] | 0.602 [0.535, 0.668] | 0.031 [0.020, 0.043] | 0.083 [0.061, 0.109] | 0.203 [0.160, 0.247] | 0.184 [0.151, 0.217] | 0.127 [0.072, 0.197] | 0.155 [0.129, 0.182] |
| **simulator v1** | 2.32 [1.95, 2.70] | 0.778 [0.725, 0.834] | 0.643 [0.591, 0.697] | 0.024 [0.017, 0.032] | 0.065 [0.052, 0.079] | 0.198 [0.157, 0.238] | 0.187 [0.154, 0.220] | 0.086 [0.063, 0.113] | 0.148 [0.124, 0.173] |
| grid order | 2.57 [2.15, 3.02] | 0.731 [0.662, 0.801] | 0.595 [0.524, 0.666] | 0.029 [0.025, 0.034] | 0.071 [0.059, 0.083] | 0.185 [0.158, 0.210] | 0.154 [0.133, 0.175] | 0.113 [0.083, 0.162] | 0.139 [0.127, 0.152] |
| qualifying pace | 2.34 [1.99, 2.71] | 0.782 [0.732, 0.835] | 0.640 [0.587, 0.695] | 0.029 [0.025, 0.033] | 0.069 [0.058, 0.080] | 0.167 [0.143, 0.193] | 0.154 [0.133, 0.175] | 0.094 [0.084, 0.106] | 0.132 [0.119, 0.145] |
| long-run pace | 4.96 [4.56, 5.40] | 0.196 [0.062, 0.313] | 0.149 [0.050, 0.237] | 0.044 [0.041, 0.048] | 0.119 [0.107, 0.134] | 0.275 [0.241, 0.319] | 0.154 [0.133, 0.175] | 0.220 [0.168, 0.282] | 0.192 [0.174, 0.214] |

Paired differences, other minus simulator v1, by race. (P) means v1 is better and (O) the other is better, where the interval excludes zero.

| Other minus simulator v1 | position error | Spearman | Kendall | Brier win | Brier podium | Brier points | Brier not classified | log loss win | RPS |
|---|---|---|---|---|---|---|---|---|---|
| simulator v0 | +0.05 [0.01, 0.09] (P) | -0.002 [-0.006, 0.003] | -0.008 [-0.016, -0.000] (P) | -0.002 [-0.007, 0.004] | +0.011 [0.003, 0.019] (P) | +0.020 [0.008, 0.032] (P) | +0.003 [0.000, 0.008] | +0.003 [-0.022, 0.033] | +0.011 [0.007, 0.014] (P) |
| simulator v1b | +0.05 [0.01, 0.09] (P) | -0.004 [-0.010, 0.002] | -0.011 [-0.020, -0.003] (P) | -0.000 [-0.002, 0.001] | +0.003 [-0.000, 0.006] | -0.001 [-0.003, 0.001] | +0.000 [0.000, 0.000] | +0.003 [-0.002, 0.011] | +0.000 [-0.001, 0.001] |
| simulator v1c | +0.24 [0.02, 0.54] (P) | -0.035 [-0.080, -0.003] (P) | -0.042 [-0.089, -0.004] (P) | +0.007 [0.000, 0.016] (P) | +0.018 [0.001, 0.042] (P) | +0.006 [-0.005, 0.023] | -0.003 [-0.009, 0.000] | +0.041 [-0.000, 0.102] | +0.008 [0.000, 0.018] (P) |
| grid order | +0.25 [0.10, 0.45] (P) | -0.046 [-0.089, -0.013] (P) | -0.048 [-0.082, -0.019] (P) | +0.005 [-0.000, 0.009] | +0.006 [0.000, 0.010] (P) | -0.013 [-0.034, 0.010] | -0.033 [-0.046, -0.020] (O) | +0.027 [0.004, 0.057] (P) | -0.009 [-0.023, 0.005] |
| qualifying pace | +0.03 [-0.04, 0.10] | +0.004 [-0.002, 0.012] | -0.003 [-0.012, 0.006] | +0.005 [0.000, 0.009] (P) | +0.003 [-0.002, 0.008] | -0.031 [-0.051, -0.011] (O) | -0.033 [-0.046, -0.020] (O) | +0.008 [-0.010, 0.024] | -0.016 [-0.028, -0.003] (O) |
| long-run pace | +2.64 [2.16, 3.18] (P) | -0.582 [-0.714, -0.461] (P) | -0.494 [-0.591, -0.403] (P) | +0.020 [0.012, 0.028] (P) | +0.054 [0.035, 0.076] (P) | +0.078 [0.036, 0.125] (P) | -0.033 [-0.046, -0.020] (O) | +0.134 [0.073, 0.205] (P) | +0.045 [0.025, 0.065] (P) |

Log loss for points: v0 1.190, v1b 0.814, v1c 0.879, v1 0.833, grid order 0.582, qualifying pace 0.520.

**Component metrics** (D-046), in seconds, mean over races with 95% intervals. Lower is better; bias is predicted minus actual.

| Component | simulator v0 | simulator v1b | simulator v1c | simulator v1 | v0 minus v1 | v1b minus v1 | v1c minus v1 |
|---|---|---|---|---|---|---|---|
| lap error | 2.826 [1.507, 4.924] | 2.750 [1.375, 4.954] | 2.883 [1.517, 5.073] | 2.752 [1.367, 4.962] | +0.073 [-0.417, 0.527] | -0.002 [-0.008, 0.005] | +0.131 [0.001, 0.327] |
| lap error, debiased | 0.820 [0.662, 1.052] | 0.813 [0.667, 1.020] | 0.941 [0.755, 1.171] | 0.809 [0.662, 1.018] | +0.011 [-0.032, 0.054] | +0.004 [-0.003, 0.010] | +0.132 [0.010, 0.314] |
| lap bias | -0.500 [-2.099, 2.034] | 0.380 [-1.377, 2.987] | 0.364 [-1.413, 2.977] | 0.385 [-1.373, 2.994] | -0.885 [-1.382, -0.381] | -0.006 | -0.021 |
| stint pace error | 0.605 [0.449, 0.839] | 0.609 [0.455, 0.828] | 0.763 [0.569, 1.001] | 0.609 [0.453, 0.825] | -0.004 [-0.049, 0.039] | +0.000 [-0.010, 0.011] | +0.154 [0.014, 0.348] |
| team pace error | 0.434 [0.314, 0.601] | 0.435 [0.329, 0.576] | 0.597 [0.427, 0.812] | 0.429 [0.327, 0.561] | +0.005 [-0.022, 0.047] | +0.006 [-0.006, 0.020] | +0.168 [0.009, 0.383] |
| degradation slope error | 0.045 [0.030, 0.061] | 0.031 [0.021, 0.043] | 0.031 [0.021, 0.043] | 0.031 [0.021, 0.043] | +0.013 [-0.000, 0.026] | 0 | 0 |

**Decisions under the rule:**
- **v1 is kept over v0.** RPS is better by 0.011 [0.007, 0.014], and position error by 0.05 [0.01, 0.09].
- **v1b is rejected.** Without the qualifying-to-race corrections there is no RPS gain, and position error is 0.05 worse.
- **v1c is rejected.** The sprint-weekend update is worse on RPS by 0.008 [0.000, 0.018] and on position error by 0.24. It is clearly worse on every component. A sprint has no pit stops, which makes its pace estimate noisy, and at weight 0.5 that noise outweighs the information.

**What this shows:**
- **The gain over v0 is in the probabilities,** not the order: podium Brier, points Brier and RPS improve, while rank correlation is unchanged.
- **It comes from the calibrated pace uncertainty.** v1's components are no better than v0's except degradation slope, where the interval just touches zero. The uncertainty is 0.40 s per team and 0.26 s per driver by mid-season, against v0's assumed 0.15 s and 0.10 s.
- **Debiased lap error is about 0.81 s for both models.** The absolute level is off by up to several seconds at some circuits (bias −4.4 s at Catalunya for both). Race pace relative to qualifying varies by circuit far more than the pooled ratio allows. A candidate cause is energy management in races, which is the subject of Stage 4c.
- **v1 is still behind the qualifying-pace baseline.** It is worse on RPS by 0.016 [0.003, 0.028], on points and on not classified. It has no retirements yet (Stage 5).

**Superseded runs.** Four earlier runs used v1 code with defects found during the work (D-044, LOG.md session 3). They are reported there and not used for any decision.

**Stage 4c engine check (2026-11-13).** The engine gained an energy model that is inert by default (D-048).
- The same command, rerun on that engine (`--models v0,v1`), reproduced the v0, v1 and baseline rows above exactly.
- The records stand; no model changed.

## Model v2 (Stage 5a) and the variants tried

**Backtest `20261115T162916Z-backtest-bd64e91c`**, run 2026-11-15:
- **Models.** v1 (unchanged), v2 (D-050) and its declared variants v2b and v2c. The last model listed, v2, is the one the paired columns compare against.
- **Code** is commit `99f577e` plus the uncommitted Stage 5a work. The snapshot, seed, simulations, bootstrap and races are the same as for v0 and v1.
- **Command:**

  ```powershell
  uv run f1sim validate backtest -n 1000 --seed 20261112 --models v1,v2b,v2c,v2 --markdown
  ```

- **v1 reproduces.** Its row and the baseline rows are identical to the v1 section above, so the incident code changes nothing when it is off.
- **Keep rule** (D-045): RPS must fall on the paired comparison, and position error must not rise by more than 0.05.

| Predictor | position error | Spearman | Kendall | Brier win | Brier podium | Brier points | Brier not classified | log loss win | RPS |
|---|---|---|---|---|---|---|---|---|---|
| simulator v1 | 2.32 [1.95, 2.70] | 0.778 [0.725, 0.834] | 0.643 [0.591, 0.697] | 0.024 [0.017, 0.032] | 0.065 [0.052, 0.079] | 0.198 [0.157, 0.238] | 0.187 [0.154, 0.220] | 0.086 [0.063, 0.113] | 0.148 [0.124, 0.173] |
| simulator v2b | 2.33 [1.96, 2.70] | 0.778 [0.726, 0.833] | 0.644 [0.592, 0.697] | 0.026 [0.020, 0.032] | 0.066 [0.054, 0.078] | 0.169 [0.145, 0.195] | 0.143 [0.122, 0.164] | 0.090 [0.070, 0.114] | 0.129 [0.116, 0.143] |
| simulator v2c | 2.32 [1.96, 2.69] | 0.782 [0.730, 0.836] | 0.647 [0.595, 0.702] | 0.026 [0.020, 0.033] | 0.066 [0.056, 0.077] | 0.170 [0.149, 0.193] | 0.153 [0.132, 0.173] | 0.091 [0.073, 0.112] | 0.133 [0.121, 0.145] |
| **simulator v2** | 2.32 [1.97, 2.68] | 0.781 [0.731, 0.835] | 0.647 [0.595, 0.699] | 0.026 [0.020, 0.033] | 0.066 [0.054, 0.078] | 0.168 [0.144, 0.195] | 0.143 [0.122, 0.164] | 0.091 [0.072, 0.112] | 0.129 [0.116, 0.143] |
| grid order | 2.57 [2.15, 3.02] | 0.731 [0.662, 0.801] | 0.595 [0.524, 0.666] | 0.029 [0.025, 0.034] | 0.071 [0.059, 0.083] | 0.185 [0.158, 0.210] | 0.154 [0.133, 0.175] | 0.113 [0.083, 0.162] | 0.139 [0.127, 0.152] |
| qualifying pace | 2.34 [1.99, 2.71] | 0.782 [0.732, 0.835] | 0.640 [0.587, 0.695] | 0.029 [0.025, 0.033] | 0.069 [0.058, 0.080] | 0.167 [0.143, 0.193] | 0.154 [0.133, 0.175] | 0.094 [0.084, 0.106] | 0.132 [0.119, 0.145] |
| long-run pace | 4.96 [4.56, 5.40] | 0.196 [0.062, 0.313] | 0.149 [0.050, 0.237] | 0.044 [0.041, 0.048] | 0.119 [0.107, 0.134] | 0.275 [0.241, 0.319] | 0.154 [0.133, 0.175] | 0.220 [0.168, 0.282] | 0.192 [0.174, 0.214] |

Paired differences, other minus simulator v2, by race. (P) means v2 is better and (O) the other is better, where the interval excludes zero.

| Other minus simulator v2 | position error | Spearman | Kendall | Brier win | Brier podium | Brier points | Brier not classified | log loss win | RPS |
|---|---|---|---|---|---|---|---|---|---|
| simulator v1 | -0.00 [-0.03, 0.02] | -0.003 [-0.009, 0.001] | -0.003 [-0.008, 0.001] | -0.002 [-0.003, -0.001] (O) | -0.001 [-0.003, 0.002] | +0.029 [0.008, 0.052] (P) | +0.044 [0.029, 0.059] (P) | -0.005 [-0.010, 0.002] | +0.019 [0.007, 0.031] (P) |
| simulator v2b | +0.01 [-0.01, 0.03] | -0.003 [-0.008, 0.001] | -0.003 [-0.007, 0.001] | -0.000 [-0.001, 0.000] | -0.000 [-0.001, 0.000] | +0.000 [-0.000, 0.001] | +0.000 [0.000, 0.000] | -0.000 [-0.002, 0.002] | +0.000 [-0.000, 0.000] |
| simulator v2c | +0.00 [-0.02, 0.02] | +0.001 [-0.001, 0.002] | +0.000 [-0.004, 0.004] | +0.000 [-0.000, 0.001] | +0.000 [-0.001, 0.001] | +0.002 [-0.003, 0.007] | +0.010 [0.005, 0.015] (P) | +0.001 [-0.001, 0.002] | +0.004 [0.001, 0.007] (P) |
| grid order | +0.25 [0.09, 0.45] (P) | -0.050 [-0.095, -0.015] (P) | -0.051 [-0.086, -0.021] (P) | +0.003 [-0.002, 0.007] | +0.005 [0.001, 0.009] (P) | +0.016 [0.002, 0.035] (P) | +0.011 [0.006, 0.016] (P) | +0.022 [-0.003, 0.058] | +0.010 [0.005, 0.017] (P) |
| qualifying pace | +0.02 [-0.04, 0.09] | +0.001 [-0.004, 0.006] | -0.007 [-0.014, 0.002] | +0.003 [-0.001, 0.007] | +0.003 [-0.001, 0.006] | -0.002 [-0.006, 0.004] | +0.011 [0.007, 0.016] (P) | +0.004 [-0.010, 0.016] | +0.003 [0.001, 0.004] (P) |
| long-run pace | +2.64 [2.17, 3.16] (P) | -0.585 [-0.715, -0.466] (P) | -0.497 [-0.593, -0.408] (P) | +0.018 [0.011, 0.026] (P) | +0.053 [0.036, 0.074] (P) | +0.107 [0.076, 0.148] (P) | +0.011 [0.006, 0.016] (P) | +0.130 [0.071, 0.198] (P) | +0.063 [0.049, 0.079] (P) |

Exact RPS means, other minus v2: v1 +0.0188 (v2 better in 13 races of 17), v2b +0.00007 (9 of 17), v2c +0.0037 (11 of 17).

Log loss for points: v1 0.833, v2b 0.542, v2c 0.540, v2 0.540, grid order 0.582, qualifying pace 0.520.

**Component metrics** are identical for all four models: lap error 2.752, debiased 0.809, stint pace 0.609, team pace 0.429, degradation slope 0.031. v2 changes no pace parameter.

**Decisions under the rule:**
- **v2 is kept over v1.**
  - RPS is better by 0.019 [0.007, 0.031], with position error unchanged.
  - It is clearly better on points Brier (+0.029) and not-classified Brier (+0.044), and on points log loss (+0.293 [0.144, 0.470]).
  - v1 is slightly better on win Brier, by 0.002 [0.001, 0.003]. Spreading probability over retirements takes a little from the favourites, and the 2026 winners mostly finished.
- **v2c is rejected.** With the field hazard for every team, RPS is worse by 0.004 [0.001, 0.007] and not-classified Brier by 0.010 [0.005, 0.015].
- **v2b against v2: a tie.** RPS differs by 0.00007, 9 races to 8. Under the rule the neutralisations stay (RPS does not rise; position error is 0.01 better). Nothing measurable supports them yet.

**What this shows:**
- **The whole gain is retirements and non-starts.** Not-classified Brier goes from 0.187, worse than every baseline, to 0.143, better than every baseline (+0.011 [0.007, 0.016] against qualifying pace).
- **v2 is the first model ahead of the qualifying-pace baseline on RPS,** by 0.003 [0.001, 0.004]. The baseline is still better on points log loss (−0.020 [−0.037, −0.002]).
- **Neutralisations change almost nothing in these metrics.** Every car follows one fixed plan, so a Safety Car compresses the field without changing who stops when. Stage 5c, with cars that react to a Safety Car, is where they should matter. They are not yet validated by any outcome.
- **The order is no better than v1's.** Rank correlation and position error do not move. The order still comes from qualifying and pace.

## Model v3 (Stage 5b) and the variants tried

**Backtest `20261116T104856Z-backtest-2d0bf35d`**, run 2026-11-16:
- **Models.** v2 (unchanged), v3 (D-052) and its declared variants v3b and v3c. The last model listed, v3, is the one the paired columns compare against.
- **Code** is commit `a9b9e76` plus the uncommitted Stage 5b work, on engine `stage5b-pits`. The snapshot, seed, simulations, bootstrap and races are the same as before.
- **Command:**

  ```powershell
  uv run f1sim validate backtest -n 1000 --seed 20261112 --models v2,v3b,v3c,v3 --markdown
  ```

- **It reproduces.** An earlier run of the same code, before the engine label changed (`20261116T103958Z-backtest-c071a850`), gave identical tables. v2's row is identical to the v2 section above.

| Predictor | position error | Spearman | Kendall | Brier win | Brier podium | Brier points | Brier not classified | log loss win | RPS |
|---|---|---|---|---|---|---|---|---|---|
| simulator v2 | 2.32 [1.97, 2.68] | 0.781 [0.731, 0.835] | 0.647 [0.595, 0.699] | 0.026 [0.020, 0.033] | 0.066 [0.054, 0.078] | 0.168 [0.144, 0.195] | 0.143 [0.122, 0.164] | 0.091 [0.072, 0.112] | 0.129 [0.116, 0.143] |
| simulator v3b | 2.31 [1.94, 2.68] | 0.781 [0.728, 0.835] | 0.647 [0.596, 0.698] | 0.026 [0.020, 0.033] | 0.066 [0.054, 0.078] | 0.168 [0.144, 0.194] | 0.143 [0.122, 0.164] | 0.091 [0.072, 0.112] | 0.129 [0.116, 0.143] |
| simulator v3c | 2.32 [1.96, 2.69] | 0.780 [0.727, 0.834] | 0.646 [0.596, 0.699] | 0.026 [0.020, 0.033] | 0.066 [0.055, 0.078] | 0.168 [0.144, 0.195] | 0.143 [0.122, 0.164] | 0.090 [0.073, 0.108] | 0.129 [0.116, 0.143] |
| **simulator v3** | 2.31 [1.95, 2.69] | 0.779 [0.725, 0.833] | 0.645 [0.594, 0.697] | 0.027 [0.021, 0.033] | 0.066 [0.055, 0.078] | 0.168 [0.143, 0.194] | 0.143 [0.122, 0.164] | 0.090 [0.073, 0.109] | 0.129 [0.116, 0.143] |
| grid order | 2.57 [2.15, 3.02] | 0.731 [0.662, 0.801] | 0.595 [0.524, 0.666] | 0.029 [0.025, 0.034] | 0.071 [0.059, 0.083] | 0.185 [0.158, 0.210] | 0.154 [0.133, 0.175] | 0.113 [0.083, 0.162] | 0.139 [0.127, 0.152] |
| qualifying pace | 2.34 [1.99, 2.71] | 0.782 [0.732, 0.835] | 0.640 [0.587, 0.695] | 0.029 [0.025, 0.033] | 0.069 [0.058, 0.080] | 0.167 [0.143, 0.193] | 0.154 [0.133, 0.175] | 0.094 [0.084, 0.106] | 0.132 [0.119, 0.145] |
| long-run pace | 4.96 [4.56, 5.40] | 0.196 [0.062, 0.313] | 0.149 [0.050, 0.237] | 0.044 [0.041, 0.048] | 0.119 [0.107, 0.134] | 0.275 [0.241, 0.319] | 0.154 [0.133, 0.175] | 0.220 [0.168, 0.282] | 0.192 [0.174, 0.214] |

Paired differences, other minus simulator v3, by race. (P) means v3 is better and (O) the other is better, where the interval excludes zero.

| Other minus simulator v3 | position error | Spearman | Kendall | Brier win | Brier podium | Brier points | Brier not classified | log loss win | RPS |
|---|---|---|---|---|---|---|---|---|---|
| simulator v2 | +0.01 [-0.03, 0.05] | +0.002 [-0.002, 0.007] | +0.002 [-0.003, 0.006] | -0.000 [-0.001, 0.000] | +0.000 [-0.001, 0.001] | +0.001 [0.000, 0.002] (P) | +0.000 [0.000, 0.000] | +0.000 [-0.003, 0.006] | -0.000 [-0.000, 0.000] |
| simulator v3b | -0.01 [-0.05, 0.03] | +0.002 [-0.002, 0.005] | +0.002 [-0.003, 0.006] | -0.000 [-0.001, 0.000] | -0.000 [-0.001, 0.001] | +0.001 [0.000, 0.001] (P) | +0.000 [0.000, 0.000] | +0.001 [-0.003, 0.006] | +0.000 [-0.000, 0.000] |
| simulator v3c | +0.01 [0.00, 0.02] | +0.001 [-0.001, 0.003] | +0.001 [0.000, 0.004] | -0.000 [-0.000, 0.000] | +0.000 [-0.000, 0.001] | +0.001 [-0.000, 0.001] | +0.000 [0.000, 0.000] | -0.000 [-0.001, 0.000] | -0.000 [-0.000, 0.000] |
| grid order | +0.26 [0.09, 0.47] (P) | -0.048 [-0.095, -0.011] (P) | -0.050 [-0.087, -0.019] (P) | +0.003 [-0.002, 0.007] | +0.005 [0.000, 0.010] (P) | +0.017 [0.002, 0.036] (P) | +0.011 [0.006, 0.016] (P) | +0.022 [-0.005, 0.064] | +0.010 [0.005, 0.017] (P) |
| qualifying pace | +0.03 [-0.03, 0.09] | +0.003 [-0.003, 0.009] | -0.005 [-0.013, 0.003] | +0.002 [-0.001, 0.006] | +0.003 [-0.001, 0.006] | -0.001 [-0.005, 0.005] | +0.011 [0.007, 0.016] (P) | +0.004 [-0.006, 0.015] | +0.003 [0.001, 0.004] (P) |
| long-run pace | +2.65 [2.17, 3.17] (P) | -0.583 [-0.713, -0.463] (P) | -0.496 [-0.591, -0.407] (P) | +0.018 [0.011, 0.025] (P) | +0.053 [0.036, 0.073] (P) | +0.108 [0.077, 0.148] (P) | +0.011 [0.006, 0.016] (P) | +0.130 [0.073, 0.199] (P) | +0.063 [0.049, 0.079] (P) |

Exact RPS means, other minus v3: v2 −0.00006 (v3 better in 8 races of 17, worse in 9), v3b +0.00003 (8 better, 8 worse, 1 equal), v3c −0.00001 (7 better, 10 worse).

Log loss for points: v2 0.540, v3b 0.538, v3c 0.537, v3 0.535, grid order 0.582, qualifying pace 0.520. v3 is better than v2 by 0.005 [0.002, 0.010].

**Component metrics** are identical for all four models, as for v2: v3 changes no pace parameter.

**Walk-forward values** (from the backtest notes):
- **Overtaking scale:** 1.00 at round 1 (no history), 1.39 at round 2, a peak of 1.61 at round 5, then falling to 1.21 by round 20.
- **Lane loss:** 14.7 s (Albert Park) to 25.9 s (Marina Bay), against the 20 s v2 assumes everywhere. The bypass offset settled at 3.4–3.8 s.
- **Stationary times:** log sd 0.14–0.15 and delay probability 0.16–0.23, once a few races were in.

**Decision under the rule:**
- **v3 is not kept.** RPS does not fall against v2.
- Neither variant beats v2.
- **Model v2 stays the current model.**

**What this shows:**
- **Pit-stop detail and a calibrated pass rate barely move the forecasts while every car runs one fixed plan.** Every RPS difference is under 0.0001, inside any noise.
- **v3 does put probability where points are scored a little better** (points log loss), and its position error is 0.01 better. Neither passes the declared rule.
- **The engine's pass model cannot reproduce real pass counts with one scale.** With the user's priors it makes about a third to two thirds of the real passes; Monaco is the exception (R-25).

## Model v4 (Stage 5c) and the variants tried

**Backtest `20261116T122719Z-backtest-b3a8d631`**, run 2026-11-16:
- **Models.** v2 (unchanged), v4 (D-053) and its declared variants v4b and v4c. The last model listed, v4, is the one the paired columns compare against.
- **Code** is commit `4e13303` plus the uncommitted Stage 5c work, on engine `stage5c-policies`. The snapshot, seed, simulations, bootstrap and races are the same as before.
- **Command:**

  ```powershell
  uv run f1sim validate backtest -n 1000 --seed 20261112 --models v2,v4b,v4c,v4 --markdown
  ```

- **It reproduces.** An earlier run of the same code under the previous engine label (`20261116T122001Z-backtest-d5ed2fc2`) gave identical tables. v2's row is identical to the v2 section above.

| Predictor | position error | Spearman | Kendall | Brier win | Brier podium | Brier points | Brier not classified | log loss win | RPS |
|---|---|---|---|---|---|---|---|---|---|
| simulator v2 | 2.32 [1.97, 2.68] | 0.781 [0.731, 0.835] | 0.647 [0.595, 0.699] | 0.026 [0.020, 0.033] | 0.066 [0.054, 0.078] | 0.168 [0.144, 0.195] | 0.143 [0.122, 0.164] | 0.091 [0.072, 0.112] | 0.129 [0.116, 0.143] |
| simulator v4b | 2.32 [1.97, 2.68] | 0.781 [0.730, 0.834] | 0.646 [0.594, 0.699] | 0.026 [0.020, 0.033] | 0.066 [0.055, 0.078] | 0.168 [0.144, 0.195] | 0.143 [0.122, 0.164] | 0.091 [0.072, 0.112] | 0.129 [0.116, 0.143] |
| simulator v4c | 2.33 [1.98, 2.69] | 0.778 [0.726, 0.832] | 0.644 [0.592, 0.698] | 0.028 [0.022, 0.033] | 0.067 [0.057, 0.079] | 0.167 [0.143, 0.193] | 0.143 [0.122, 0.164] | 0.094 [0.078, 0.113] | 0.129 [0.117, 0.142] |
| **simulator v4** | 2.33 [1.97, 2.69] | 0.778 [0.724, 0.833] | 0.645 [0.594, 0.698] | 0.027 [0.021, 0.033] | 0.067 [0.056, 0.079] | 0.168 [0.144, 0.194] | 0.143 [0.122, 0.164] | 0.092 [0.074, 0.111] | 0.129 [0.116, 0.142] |
| grid order | 2.57 [2.15, 3.02] | 0.731 [0.662, 0.801] | 0.595 [0.524, 0.666] | 0.029 [0.025, 0.034] | 0.071 [0.059, 0.083] | 0.185 [0.158, 0.210] | 0.154 [0.133, 0.175] | 0.113 [0.083, 0.162] | 0.139 [0.127, 0.152] |
| qualifying pace | 2.34 [1.99, 2.71] | 0.782 [0.732, 0.835] | 0.640 [0.587, 0.695] | 0.029 [0.025, 0.033] | 0.069 [0.058, 0.080] | 0.167 [0.143, 0.193] | 0.154 [0.133, 0.175] | 0.094 [0.084, 0.106] | 0.132 [0.119, 0.145] |
| long-run pace | 4.96 [4.56, 5.40] | 0.196 [0.062, 0.313] | 0.149 [0.050, 0.237] | 0.044 [0.041, 0.048] | 0.119 [0.107, 0.134] | 0.275 [0.241, 0.319] | 0.154 [0.133, 0.175] | 0.220 [0.168, 0.282] | 0.192 [0.174, 0.214] |

Paired differences, other minus simulator v4, by race. (P) means v4 is better and (O) the other is better, where the interval excludes zero.

| Other minus simulator v4 | position error | Spearman | Kendall | Brier win | Brier podium | Brier points | Brier not classified | log loss win | RPS |
|---|---|---|---|---|---|---|---|---|---|
| simulator v2 | -0.01 [-0.04, 0.01] | +0.004 [-0.001, 0.010] | +0.002 [-0.003, 0.006] | -0.000 [-0.001, -0.000] (O) | -0.001 [-0.002, -0.000] (O) | +0.001 [0.000, 0.001] (P) | +0.000 [0.000, 0.000] | -0.001 [-0.003, 0.001] | -0.000 [-0.000, 0.000] |
| simulator v4b | -0.01 [-0.04, 0.01] | +0.003 [-0.002, 0.010] | +0.001 [-0.004, 0.005] | -0.000 [-0.001, -0.000] (O) | -0.001 [-0.001, -0.000] (O) | +0.001 [0.000, 0.001] (P) | +0.000 [0.000, 0.000] | -0.001 [-0.003, 0.001] | -0.000 [-0.000, 0.000] |
| simulator v4c | +0.00 [-0.02, 0.03] | +0.001 [-0.002, 0.004] | -0.001 [-0.005, 0.002] | +0.001 [0.000, 0.002] (P) | +0.001 [-0.000, 0.001] | -0.001 [-0.001, -0.000] (O) | +0.000 [0.000, 0.000] | +0.003 [0.001, 0.005] (P) | +0.000 [-0.000, 0.000] |
| grid order | +0.24 [0.07, 0.45] (P) | -0.046 [-0.093, -0.010] (P) | -0.050 [-0.087, -0.019] (P) | +0.002 [-0.002, 0.007] | +0.004 [-0.000, 0.008] | +0.017 [0.003, 0.036] (P) | +0.011 [0.006, 0.016] (P) | +0.021 [-0.004, 0.058] | +0.010 [0.005, 0.017] (P) |
| qualifying pace | +0.01 [-0.04, 0.07] | +0.005 [-0.002, 0.012] | -0.005 [-0.013, 0.003] | +0.002 [-0.001, 0.006] | +0.002 [-0.002, 0.005] | -0.001 [-0.005, 0.004] | +0.011 [0.007, 0.016] (P) | +0.003 [-0.010, 0.014] | +0.003 [0.001, 0.004] (P) |
| long-run pace | +2.63 [2.15, 3.16] (P) | -0.581 [-0.713, -0.462] (P) | -0.496 [-0.591, -0.406] (P) | +0.018 [0.011, 0.025] (P) | +0.052 [0.035, 0.073] (P) | +0.108 [0.077, 0.149] (P) | +0.011 [0.006, 0.016] (P) | +0.128 [0.070, 0.198] (P) | +0.063 [0.049, 0.079] (P) |

Exact RPS means, other minus v4: v2 −0.00009 (v4 better in 6 races of 17, worse in 11), v4b −0.00008 (6 better, 11 worse), v4c +0.00005 (9 better, 8 worse).

Log loss for points: v2 0.540, v4b 0.540, v4c 0.532, v4 0.535, grid order 0.582, qualifying pace 0.520.

**Component metrics** are identical for all four models: v4 changes no pace parameter.

**Walk-forward values** (from the backtest notes):
- **Stop-lap spread:** 0.048–0.080 of race distance; 0.053 by round 19.
- **Other stop count:** 0.20 (round 1, the prior) to 0.36; about 0.32 late in the season.
- **The base plan** is a one-stop finishing on softs at all 17 races: MEDIUM to SOFT at 15, HARD to SOFT at 2 (Miami, Canada).

**Decision under the rule:**
- **v4 is not kept.** RPS does not fall against v2.
- Neither variant beats v2.
- **Model v2 stays the current model.**

**What this shows:**
- **Three stages of race dynamics (5a's neutralisations, 5b, 5c) have not moved RPS.** Only retirements did (5a).
- **What limits the forecast now** is the pace model, the tyre costs that choose the plans (R-26) and the pass model (R-25), not the race dynamics around them.

## Model v5 (tyre costs from the plans teams chose, D-054) and the variants tried

**Backtest `20261116T203518Z-backtest-1b217485`**, run 2026-11-16:
- **Models.** v2 (unchanged), v5 and its declared variants v5b and v5c. The last model listed, v5, is the one the paired columns compare against.
- **Code** is commit `c2e350d` plus the uncommitted D-054 work. The engine is unchanged (`stage5c-policies`); the snapshot, seed, simulations, bootstrap and races are the same as before.
- **Command:**

  ```powershell
  uv run f1sim validate backtest -n 1000 --seed 20261112 --models v2,v5b,v5c,v5 --markdown
  ```

- **It reproduces.** A second run (`20261116T171319Z-backtest-1b217485` first, then this one) gave identical tables. v2's row is identical to the v2 section above.

| Predictor | position error | Spearman | Kendall | Brier win | Brier podium | Brier points | Brier not classified | log loss win | RPS |
|---|---|---|---|---|---|---|---|---|---|
| simulator v2 | 2.32 [1.97, 2.68] | 0.781 [0.731, 0.835] | 0.647 [0.595, 0.699] | 0.026 [0.020, 0.033] | 0.066 [0.054, 0.078] | 0.168 [0.144, 0.195] | 0.143 [0.122, 0.164] | 0.091 [0.072, 0.112] | 0.129 [0.116, 0.143] |
| simulator v5b | 2.31 [1.96, 2.68] | 0.782 [0.731, 0.835] | 0.647 [0.596, 0.701] | 0.026 [0.020, 0.033] | 0.066 [0.054, 0.078] | 0.168 [0.144, 0.195] | 0.143 [0.122, 0.164] | 0.091 [0.072, 0.113] | 0.129 [0.116, 0.143] |
| simulator v5c | 2.33 [1.97, 2.70] | 0.778 [0.725, 0.833] | 0.644 [0.592, 0.697] | 0.027 [0.021, 0.033] | 0.067 [0.056, 0.078] | 0.168 [0.144, 0.193] | 0.143 [0.122, 0.164] | 0.093 [0.076, 0.112] | 0.129 [0.117, 0.143] |
| **simulator v5** | 2.31 [1.96, 2.68] | 0.782 [0.731, 0.835] | 0.647 [0.596, 0.701] | 0.026 [0.020, 0.033] | 0.066 [0.054, 0.078] | 0.168 [0.144, 0.195] | 0.143 [0.122, 0.164] | 0.091 [0.072, 0.113] | 0.129 [0.116, 0.143] |
| grid order | 2.57 [2.15, 3.02] | 0.731 [0.662, 0.801] | 0.595 [0.524, 0.666] | 0.029 [0.025, 0.034] | 0.071 [0.059, 0.083] | 0.185 [0.158, 0.210] | 0.154 [0.133, 0.175] | 0.113 [0.083, 0.162] | 0.139 [0.127, 0.152] |
| qualifying pace | 2.34 [1.99, 2.71] | 0.782 [0.732, 0.835] | 0.640 [0.587, 0.695] | 0.029 [0.025, 0.033] | 0.069 [0.058, 0.080] | 0.167 [0.143, 0.193] | 0.154 [0.133, 0.175] | 0.094 [0.084, 0.106] | 0.132 [0.119, 0.145] |
| long-run pace | 4.96 [4.56, 5.40] | 0.196 [0.062, 0.313] | 0.149 [0.050, 0.237] | 0.044 [0.041, 0.048] | 0.119 [0.107, 0.134] | 0.275 [0.241, 0.319] | 0.154 [0.133, 0.175] | 0.220 [0.168, 0.282] | 0.192 [0.174, 0.214] |

Paired differences, other minus simulator v5, by race. (P) means v5 is better and (O) the other is better, where the interval excludes zero.

| Other minus simulator v5 | position error | Spearman | Kendall | Brier win | Brier podium | Brier points | Brier not classified | log loss win | RPS |
|---|---|---|---|---|---|---|---|---|---|
| simulator v2 | +0.01 [0.00, 0.02] | -0.000 [-0.001, 0.000] | -0.001 [-0.002, 0.000] | +0.000 [-0.000, 0.000] | +0.000 [-0.000, 0.000] | +0.000 [-0.000, 0.000] | +0.000 [0.000, 0.000] | -0.000 [-0.001, 0.000] | +0.000 [-0.000, 0.000] |
| simulator v5b | +0.00 [0.00, 0.00] | +0.000 [0.000, 0.000] | +0.000 [0.000, 0.000] | +0.000 [0.000, 0.000] | +0.000 [0.000, 0.000] | +0.000 [-0.000, 0.000] | +0.000 [0.000, 0.000] | +0.000 [0.000, 0.000] | +0.000 [-0.000, 0.000] |
| simulator v5c | +0.02 [0.00, 0.05] | -0.004 [-0.010, -0.000] (P) | -0.004 [-0.008, 0.000] | +0.001 [-0.000, 0.002] | +0.001 [-0.000, 0.002] | -0.001 [-0.002, 0.000] | +0.000 [0.000, 0.000] | +0.002 [-0.001, 0.005] | +0.000 [-0.000, 0.001] |
| grid order | +0.26 [0.10, 0.46] (P) | -0.050 [-0.095, -0.016] (P) | -0.052 [-0.087, -0.022] (P) | +0.003 [-0.002, 0.007] | +0.005 [0.001, 0.009] (P) | +0.017 [0.002, 0.035] (P) | +0.011 [0.006, 0.016] (P) | +0.022 [-0.002, 0.058] | +0.010 [0.005, 0.017] (P) |
| qualifying pace | +0.03 [-0.03, 0.10] | +0.000 [-0.004, 0.006] | -0.008 [-0.014, 0.000] | +0.003 [-0.001, 0.007] | +0.003 [-0.001, 0.006] | -0.001 [-0.006, 0.004] | +0.011 [0.007, 0.016] (P) | +0.004 [-0.010, 0.016] | +0.003 [0.001, 0.004] (P) |
| long-run pace | +2.65 [2.18, 3.17] (P) | -0.586 [-0.716, -0.466] (P) | -0.498 [-0.594, -0.409] (P) | +0.018 [0.011, 0.026] (P) | +0.053 [0.036, 0.074] (P) | +0.107 [0.076, 0.148] (P) | +0.011 [0.006, 0.016] (P) | +0.130 [0.071, 0.198] (P) | +0.063 [0.050, 0.079] (P) |

Exact RPS means, other minus v5: v2 +0.000011 (v5 better in 11 races, worse in 5, equal in 1), v5b +0.000001 (8 better, 6 worse, 3 equal), v5c +0.000214 (11 better, 6 worse). Against v2: v5b −0.000009 and v5c +0.000204.

Log loss for points: v2 0.540, v5b 0.540, v5c 0.535, v5 0.540, grid order 0.582, qualifying pace 0.520.

**Component metrics** (seconds; v5 and v5c carry the fitted tyre values, v2 and v5b the lap-time ones):

| Component (s) | simulator v2 | simulator v5b | simulator v5c | simulator v5 | v2 minus v5 | v5b minus v5 | v5c minus v5 |
|---|---|---|---|---|---|---|---|
| lap error | 2.752 [1.367, 4.962] | 2.752 [1.367, 4.962] | 3.061 [1.656, 5.377] | 3.061 [1.656, 5.377] | -0.309 [-0.455, -0.161] (O) | -0.309 [-0.455, -0.161] (O) | +0.000 [0.000, 0.000] |
| lap RMSE | 2.979 [1.633, 5.195] | 2.979 [1.633, 5.195] | 3.316 [1.936, 5.618] | 3.316 [1.936, 5.618] | -0.337 [-0.491, -0.187] (O) | -0.337 [-0.491, -0.187] (O) | +0.000 [0.000, 0.000] |
| lap bias | 0.385 [-1.373, 2.994] | 0.385 [-1.373, 2.994] | 0.591 [-1.335, 3.339] | 0.591 [-1.335, 3.339] | -0.205 [-0.487, 0.057] | -0.205 [-0.487, 0.057] | +0.000 [0.000, 0.000] |
| lap error, debiased | 0.809 [0.662, 1.018] | 0.809 [0.662, 1.018] | 0.887 [0.723, 1.094] | 0.887 [0.723, 1.094] | -0.078 [-0.128, -0.029] (O) | -0.078 [-0.128, -0.029] (O) | +0.000 [0.000, 0.000] |
| stint pace error | 0.609 [0.453, 0.825] | 0.609 [0.453, 0.825] | 0.644 [0.483, 0.855] | 0.644 [0.483, 0.855] | -0.035 [-0.072, 0.007] | -0.035 [-0.072, 0.007] | +0.000 [0.000, 0.000] |
| team pace error | 0.429 [0.327, 0.561] | 0.429 [0.327, 0.561] | 0.429 [0.327, 0.561] | 0.429 [0.327, 0.561] | +0.000 [0.000, 0.000] | +0.000 [0.000, 0.000] | +0.000 [0.000, 0.000] |
| degradation slope error | 0.031 [0.021, 0.043] | 0.031 [0.021, 0.043] | 0.054 [0.041, 0.068] | 0.054 [0.041, 0.068] | -0.022 [-0.036, -0.010] (O) | -0.022 [-0.036, -0.010] (O) | +0.000 [0.000, 0.000] |

**Walk-forward values** (from the backtest notes):
- **The common plan** is MEDIUM to HARD at 15 of 17 races, with the stop on laps 8–30. It is MEDIUM to SOFT at Albert Park (no history) and Shanghai (one race).
- **Stop premium:** 9 s (one race of history), rising to 24–39 s from Canada on; 30.5 s by Interlagos.
- **Wear by Interlagos:** HARD 0.047, MEDIUM 0.072, SOFT 0.121 s per lap.
- **Offsets by Interlagos:** MEDIUM −0.18 s, SOFT −0.62 s. Between Silverstone and Marina Bay both offsets sat at the order constraint's bound of 0.
- **Temperature:** 3.5–7.3 s. **Severity sd:** 0.2–1.1.

**Plan scores** (`uv run f1sim validate plans --markdown`; seen while designing D-054, so not confirmatory). They give the log-likelihood per car of race k's real plans, from the races before it:

| Race | Real plans | Log-likelihood per car: lap-time costs | plan-choice costs | uniform | Cheapest plan: lap-time costs | plan-choice costs | Real most common | Stops: plan-choice / real |
|---|---|---|---|---|---|---|---|---|
| albert_park | 10 | -13.13 | -12.80 | -9.64 | MEDIUM@26,SOFT | MEDIUM@26,SOFT | MEDIUM-HARD (8 of 10) | 1.97 / 1.20 |
| shanghai | 14 | -9.61 | -5.49 | -9.53 | MEDIUM@30,SOFT | MEDIUM@46,SOFT | MEDIUM-HARD (10 of 14) | 1.04 / 1.07 |
| suzuka | 18 | -9.32 | -3.99 | -9.34 | MEDIUM@23,SOFT | MEDIUM@8,HARD | MEDIUM-HARD (17 of 18) | 1.06 / 1.00 |
| miami | 16 | -9.46 | -4.80 | -9.58 | HARD@25,SOFT | MEDIUM@12,HARD | MEDIUM-HARD (14 of 16) | 1.06 / 1.06 |
| catalunya | 7 | -10.49 | -9.68 | -10.04 | MEDIUM@16,SOFT | MEDIUM@25,HARD | MEDIUM-HARD-HARD (6 of 7) | 1.11 / 2.00 |
| red_bull_ring | 12 | -10.27 | -9.95 | -10.26 | MEDIUM@25,SOFT | MEDIUM@23,HARD | MEDIUM-HARD-HARD (5 of 12) | 1.20 / 2.00 |
| silverstone | 1 | -9.29 | -10.80 | -9.27 | MEDIUM@19,SOFT | MEDIUM@22,HARD | MEDIUM-HARD-MEDIUM (1 of 1) | 1.19 / 2.00 |
| hungaroring | 10 | -10.20 | -10.58 | -10.22 | MEDIUM@27,SOFT | MEDIUM@29,HARD | MEDIUM-HARD-HARD (3 of 10) | 1.32 / 1.80 |
| marina_bay | 16 | -9.32 | -8.24 | -9.85 | MEDIUM@25,SOFT | MEDIUM@27,HARD | SOFT-MEDIUM (7 of 16) | 1.39 / 1.19 |
| rodriguez | 3 | -9.70 | -11.28 | -10.26 | MEDIUM@28,SOFT | MEDIUM@29,HARD | MEDIUM-SOFT-SOFT (2 of 3) | 1.44 / 2.00 |

- **Mean per car over 10 races:** plan-choice costs −8.76 [−10.39, −6.95], lap-time costs −10.08 [−10.82, −9.54], uniform −9.80. Plan-choice minus lap-time: +1.32 [−0.03, +2.83].
- Monza and Zandvoort restarted after an early red flag and are not scored. Baku, Sepang and Interlagos have no plans that count.
- **Two-stop races are under-predicted:** 1.1–1.4 expected stops where teams made 2.

**Decision under the rule:**
- **v5 and v5b both pass** (RPS falls against v2; position error falls by 0.007). v5c does not.
- **The declared tie-break would keep v5,** with an RPS 0.000001 below v5b's.
- **You chose v5b** at the checkpoint (2026-11-17): it forecasts the same and keeps v2's lap-time accuracy. **Model v5b is the current model.**
- **v5's lap times are worse than v2's and v5b's** (debiased lap error +0.078 s), because the engine then carries the plan-fitted wear (R-27).

**What this shows:**
- **The fix is for strategy, not the forecast.** Plans are now MEDIUM to HARD, as teams ran them; the forecast is unchanged within its intervals.
- **Lap times and plans disagree about tyre wear** (R-27). Plans say the soft wears about 2.5 times as fast as the hard, and that a stop costs about 33 s of track position beyond its pit loss. Lap times within a race show the soft wearing about as fast as the hard.

## Model v6 (Stage 5d, weather from the pre-start notices, D-055) and the variants tried

**Backtest `20261117T130440Z-backtest-94ec9b51`**, run 2026-11-17:
- **Models.** v5b (the current model, unchanged), v6 and its declared variants v6b and v6c. The last model listed, v6, is the one the paired columns compare against.
- **Code** is commit `b0bb77f` plus the uncommitted Stage 5d work, on engine `stage5d-weather`. The snapshot, seed, simulations, bootstrap and races are the same as before.
- **Command:**

  ```powershell
  uv run f1sim validate backtest -n 1000 --seed 20261112 --models v5b,v6b,v6c,v6 --markdown
  ```

- **It reproduces.** A second run gave identical tables (`20261117T125704Z-backtest-94ec9b51` first, then this one).
- **v5b's row is identical** to the v5 section above. The engine without weather gives the same races under the new label.

| Predictor | position error | Spearman | Kendall | Brier win | Brier podium | Brier points | Brier not classified | log loss win | RPS |
|---|---|---|---|---|---|---|---|---|---|
| simulator v5b | 2.31 [1.96, 2.68] | 0.782 [0.731, 0.835] | 0.647 [0.596, 0.701] | 0.026 [0.020, 0.033] | 0.066 [0.054, 0.078] | 0.168 [0.144, 0.195] | 0.143 [0.122, 0.164] | 0.091 [0.072, 0.113] | 0.129 [0.116, 0.143] |
| simulator v6b | 2.31 [1.96, 2.68] | 0.782 [0.731, 0.835] | 0.647 [0.596, 0.701] | 0.026 [0.020, 0.033] | 0.066 [0.055, 0.078] | 0.168 [0.144, 0.195] | 0.143 [0.122, 0.164] | 0.091 [0.072, 0.112] | 0.129 [0.116, 0.143] |
| simulator v6c | 2.31 [1.95, 2.68] | 0.782 [0.731, 0.836] | 0.647 [0.596, 0.702] | 0.026 [0.020, 0.032] | 0.066 [0.055, 0.078] | 0.168 [0.143, 0.194] | 0.144 [0.124, 0.164] | 0.091 [0.072, 0.112] | 0.129 [0.116, 0.143] |
| **simulator v6** | 2.31 [1.95, 2.68] | 0.782 [0.731, 0.836] | 0.648 [0.596, 0.702] | 0.026 [0.020, 0.033] | 0.066 [0.055, 0.078] | 0.168 [0.144, 0.194] | 0.144 [0.123, 0.164] | 0.091 [0.072, 0.112] | 0.129 [0.116, 0.143] |
| grid order | 2.57 [2.15, 3.02] | 0.731 [0.662, 0.801] | 0.595 [0.524, 0.666] | 0.029 [0.025, 0.034] | 0.071 [0.059, 0.083] | 0.185 [0.158, 0.210] | 0.154 [0.133, 0.175] | 0.113 [0.083, 0.162] | 0.139 [0.127, 0.152] |
| qualifying pace | 2.34 [1.99, 2.71] | 0.782 [0.732, 0.835] | 0.640 [0.587, 0.695] | 0.029 [0.025, 0.033] | 0.069 [0.058, 0.080] | 0.167 [0.143, 0.193] | 0.154 [0.133, 0.175] | 0.094 [0.084, 0.106] | 0.132 [0.119, 0.145] |
| long-run pace | 4.96 [4.56, 5.40] | 0.196 [0.062, 0.313] | 0.149 [0.050, 0.237] | 0.044 [0.041, 0.048] | 0.119 [0.107, 0.134] | 0.275 [0.241, 0.319] | 0.154 [0.133, 0.175] | 0.220 [0.168, 0.282] | 0.192 [0.174, 0.214] |

Paired differences, other minus simulator v6, by race. (P) means v6 is better and (O) the other is better, where the interval excludes zero.

| Other minus simulator v6 | position error | Spearman | Kendall | Brier win | Brier podium | Brier points | Brier not classified | log loss win | RPS |
|---|---|---|---|---|---|---|---|---|---|
| simulator v5b | +0.01 [0.00, 0.02] | -0.001 [-0.002, 0.000] | -0.001 [-0.002, 0.000] | -0.000 [-0.000, 0.000] | +0.000 [-0.000, 0.001] | +0.000 [-0.000, 0.001] | -0.001 [-0.002, -0.000] (O) | -0.000 [-0.001, 0.001] | -0.000 [-0.001, 0.000] |
| simulator v6b | +0.01 [0.00, 0.02] | -0.001 [-0.002, 0.000] | -0.001 [-0.002, 0.000] | -0.000 [-0.000, 0.000] | +0.000 [-0.000, 0.000] | +0.000 [-0.000, 0.001] | -0.000 [-0.001, -0.000] (O) | -0.000 [-0.001, 0.000] | -0.000 [-0.000, 0.000] |
| simulator v6c | +0.01 [0.00, 0.02] | -0.000 [-0.001, 0.000] | -0.001 [-0.002, 0.000] | +0.000 [-0.000, 0.000] | +0.000 [-0.000, 0.000] | -0.000 [-0.001, 0.000] | +0.001 [-0.000, 0.002] | +0.000 [-0.000, 0.001] | +0.000 [-0.000, 0.000] |
| grid order | +0.27 [0.11, 0.46] (P) | -0.051 [-0.095, -0.017] (P) | -0.053 [-0.088, -0.024] (P) | +0.003 [-0.002, 0.007] | +0.005 [0.001, 0.009] (P) | +0.017 [0.002, 0.036] (P) | +0.010 [0.005, 0.015] (P) | +0.022 [-0.002, 0.057] | +0.010 [0.004, 0.017] (P) |
| qualifying pace | +0.04 [-0.03, 0.11] | -0.000 [-0.005, 0.005] | -0.008 [-0.016, -0.000] (P) | +0.003 [-0.001, 0.007] | +0.003 [-0.001, 0.006] | -0.001 [-0.006, 0.004] | +0.010 [0.005, 0.015] (P) | +0.004 [-0.010, 0.016] | +0.003 [0.001, 0.004] (P) |
| long-run pace | +2.66 [2.18, 3.18] (P) | -0.586 [-0.717, -0.467] (P) | -0.499 [-0.595, -0.410] (P) | +0.018 [0.011, 0.026] (P) | +0.053 [0.036, 0.074] (P) | +0.107 [0.077, 0.148] (P) | +0.010 [0.005, 0.015] (P) | +0.129 [0.071, 0.198] (P) | +0.063 [0.049, 0.079] (P) |

Exact RPS means, other minus v6: v5b −0.000167 (v6 better in 2 races, worse in 6, the same in 9), v6b −0.000127, v6c +0.000126. Against v5b: v6b +0.000040 (1 better, 1 worse, 15 the same), v6c +0.000293.

RPS minus v5b, by race, in units of 0.0001 (races with neither a rain risk nor a Low Grip notice are identical):

| Race | Rain risk | Low Grip before the start | v6 | v6b | v6c |
|---|---|---|---|---|---|
| Miami | 40% | no | +7.6 | 0 | +7.3 |
| Canada | 50% | no | −3.7 | 0 | −5.1 |
| Red Bull Ring | 10% | no | +2.3 | 0 | +3.0 |
| Hungaroring | 20% | no | +4.2 | 0 | +4.8 |
| Zandvoort | 30% | withdrawn | +3.0 | 0 | +1.7 |
| Sepang | 90% | yes | +26.6 | +13.4 | +51.0 |
| Marina Bay | 5% | no | +0.6 | 0 | +0.5 |
| Interlagos | 80% | yes | −12.0 | −6.6 | −13.3 |

Log loss for points: v5b 0.540, v6b 0.540, v6c 0.538, v6 0.538.

**Component metrics** are identical for all four models: v6 changes no dry pace parameter, and the component metrics score dry representative laps.

**Walk-forward values** (from the backtest notes):
- **The rain scale** is 1.0 until Miami, 0.85 at Canada, then 0.74, 0.69 and 0.67, and 0.53 from Marina Bay. No earlier race had tyre-changing rain, while the risks summed to 2.45 by Interlagos.
- **Per-lap rain** is 0.05 at Miami (40%), 0.10 at Sepang (90%) and 0.05 at Interlagos (80%).
- **Wet starts:** Sepang and Interlagos.

**Decision under the rule:**
- **v6 is not kept;** RPS rises against v5b. Neither variant beats v5b.
- **Model v5b stays the current model.** The engine keeps the weather, which is off unless given, for scenarios and Stage 6.

**What this shows:**
- **The rain risk spreads the forecast without sharpening it.** In 2026 rain came at only one race in 17.
- **A Low Grip notice before the start does not tell a damp track (Sepang) from a wet one (Interlagos).**

## Calibration of v5b (Stage 7b, D-060)

![Calibration of v5b over 17 races](reports/2026-calibration-v5b.png)

From the stored forecasts of backtest `20261117T130440Z-backtest-94ec9b51`; drawn by `f1sim plot ID --predictor v5b`. Method in MATHS.md 15.

| Event | Expected | Happened |
|---|---|---|
| Win | 17 | 17 |
| Podium | 51 | 51 |
| Points | 170 | 170 |
| Not classified | 77 | 69 |

The first three totals match by construction: every race has one winner, three podium places and ten scorers. What matters is the shape.

- **Win forecasts above 30%** (14, in 13 races): 45.5% forecast, 78.6% happened. Difference +33 points [+12, +52], resampling whole races.
- **Points forecasts of 10% or less** (106): 2.0% forecast, 9.4% happened. Difference +7 points [+3, +12].
- **The grid and qualifying-pace baselines show the same two gaps,** so part of it may be this season rather than this model.
- **These two groups were picked after seeing the graph,** so the intervals make them look surer than they are. It is a question for Stage 8 (R-28), not a result.

## Model v7 (Stage 8a, the distribution of the pace errors, D-062) and the variants tried

**Backtest `20261223T135001Z-backtest-3e7c2404`**, run 2026-12-23:
- **Models.** Three declared variants of v5b that change only how the pace errors are spread (MATHS.md 1.5): v7 (Student-t), v7b (Student-t, with separate scales for the faster and slower half of the teams) and v7c (normal with a robust sd). The paired columns compare against v5b.
- **Code** is commit `82036b9` plus the uncommitted Stage 8a work. The snapshot, seed, simulations, bootstrap and races are the same as for the earlier models.
- **Command:**

  ```powershell
  uv run f1sim validate backtest -n 1000 --seed 20261112 --models v7,v7b,v7c,v5b --markdown
  ```

- **v5b and the baselines reproduce** their earlier rows.
- **Keep rule** (D-045): RPS must fall on the paired comparison, and position error must not rise by more than 0.05. If several pass, the lowest RPS (D-062).

| Predictor | position error | Spearman | Kendall | Brier win | Brier podium | Brier points | Brier not classified | log loss win | RPS |
|---|---|---|---|---|---|---|---|---|---|
| simulator v7 | 2.31 [1.95, 2.68] | 0.782 [0.731, 0.836] | 0.647 [0.595, 0.702] | 0.025 [0.018, 0.032] | 0.065 [0.053, 0.078] | 0.169 [0.145, 0.196] | 0.143 [0.122, 0.164] | 0.087 [0.067, 0.109] | 0.129 [0.116, 0.143] |
| **simulator v7b** | 2.32 [1.96, 2.68] | 0.781 [0.731, 0.836] | 0.646 [0.594, 0.700] | 0.025 [0.019, 0.032] | 0.065 [0.053, 0.079] | 0.168 [0.144, 0.195] | 0.143 [0.122, 0.164] | 0.088 [0.068, 0.112] | 0.129 [0.116, 0.143] |
| simulator v7c | 2.31 [1.95, 2.68] | 0.782 [0.731, 0.836] | 0.648 [0.596, 0.702] | 0.025 [0.018, 0.032] | 0.065 [0.053, 0.078] | 0.169 [0.144, 0.197] | 0.143 [0.122, 0.164] | 0.086 [0.066, 0.110] | 0.129 [0.116, 0.143] |
| simulator v5b | 2.31 [1.96, 2.68] | 0.782 [0.731, 0.835] | 0.647 [0.596, 0.701] | 0.026 [0.020, 0.033] | 0.066 [0.054, 0.078] | 0.168 [0.144, 0.195] | 0.143 [0.122, 0.164] | 0.091 [0.072, 0.113] | 0.129 [0.116, 0.143] |
| grid order | 2.57 [2.15, 3.02] | 0.731 [0.662, 0.801] | 0.595 [0.524, 0.666] | 0.029 [0.025, 0.034] | 0.071 [0.059, 0.083] | 0.185 [0.158, 0.210] | 0.154 [0.133, 0.175] | 0.113 [0.083, 0.162] | 0.139 [0.127, 0.152] |
| qualifying pace | 2.34 [1.99, 2.71] | 0.782 [0.732, 0.835] | 0.640 [0.587, 0.695] | 0.029 [0.025, 0.033] | 0.069 [0.058, 0.080] | 0.167 [0.143, 0.193] | 0.154 [0.133, 0.175] | 0.094 [0.084, 0.106] | 0.132 [0.119, 0.145] |
| long-run pace | 4.96 [4.56, 5.40] | 0.196 [0.062, 0.313] | 0.149 [0.050, 0.237] | 0.044 [0.041, 0.048] | 0.119 [0.107, 0.134] | 0.275 [0.241, 0.319] | 0.154 [0.133, 0.175] | 0.220 [0.168, 0.282] | 0.192 [0.174, 0.214] |

Paired differences, other minus simulator v5b, by race. (P) means v5b is better and (O) the other is better, where the interval excludes zero.

| Other minus simulator v5b | position error | Spearman | Kendall | Brier win | Brier podium | Brier points | Brier not classified | log loss win | RPS |
|---|---|---|---|---|---|---|---|---|---|
| simulator v7 | -0.01 [-0.02, 0.00] | +0.000 [-0.001, 0.002] | -0.000 [-0.003, 0.002] | -0.001 [-0.002, -0.000] (O) | -0.001 [-0.002, 0.001] | +0.001 [-0.000, 0.002] | +0.000 [0.000, 0.000] | -0.004 [-0.006, -0.002] (O) | -0.000 [-0.000, 0.000] |
| simulator v7b | +0.01 [-0.01, 0.02] | -0.000 [-0.002, 0.001] | -0.001 [-0.004, 0.001] | -0.001 [-0.002, -0.000] (O) | -0.001 [-0.002, 0.001] | +0.000 [-0.001, 0.001] | +0.000 [0.000, 0.000] | -0.003 [-0.005, -0.000] (O) | -0.000 [-0.001, 0.000] |
| simulator v7c | -0.01 [-0.02, 0.00] | +0.000 [-0.001, 0.002] | +0.001 [-0.002, 0.003] | -0.001 [-0.002, -0.000] (O) | -0.001 [-0.003, 0.001] | +0.001 [-0.000, 0.003] | +0.000 [0.000, 0.000] | -0.005 [-0.007, -0.002] (O) | -0.000 [-0.001, 0.000] |
| grid order | +0.26 [0.10, 0.46] (P) | -0.050 [-0.095, -0.016] (P) | -0.052 [-0.087, -0.022] (P) | +0.003 [-0.002, 0.007] | +0.005 [0.001, 0.009] (P) | +0.017 [0.002, 0.035] (P) | +0.011 [0.006, 0.016] (P) | +0.022 [-0.002, 0.058] | +0.010 [0.005, 0.017] (P) |
| qualifying pace | +0.03 [-0.03, 0.10] | +0.000 [-0.004, 0.006] | -0.008 [-0.014, 0.000] | +0.003 [-0.001, 0.007] | +0.003 [-0.001, 0.006] | -0.001 [-0.006, 0.004] | +0.011 [0.007, 0.016] (P) | +0.004 [-0.010, 0.016] | +0.003 [0.001, 0.004] (P) |
| long-run pace | +2.65 [2.18, 3.17] (P) | -0.586 [-0.716, -0.466] (P) | -0.498 [-0.594, -0.409] (P) | +0.018 [0.011, 0.026] (P) | +0.053 [0.036, 0.074] (P) | +0.107 [0.076, 0.148] (P) | +0.011 [0.006, 0.016] (P) | +0.130 [0.071, 0.198] (P) | +0.063 [0.050, 0.079] (P) |

Exact RPS means, other minus v5b: v7 −0.00007 (better in 11 races of 17), v7b −0.00021 (13 of 17), v7c −0.00012 (10 of 17).

**Component metrics** are identical for all four models: the point estimates of pace do not change.

**A second seed** (20261224, `20261223T135612Z-backtest-74e41d02`, v7b against v5b): RPS −0.00028, 14 of 17 races; position error +0.02 [−0.01, +0.06]. The differences by race correlate at 0.98 between the seeds, so the gain is not simulation noise. Over both seeds it is −0.00025 [−0.00055, +0.00013], resampling races.

**Under the rule:**
- **All three pass, and v7b has the lowest RPS.** The gain is small, and its interval over races includes zero. One race goes clearly the other way: Montreal, +0.002.
- **Win forecasts improve for all three.** Win Brier falls by about 0.001 and win log loss by 0.003 to 0.005, with intervals that exclude zero at the first seed. At the second seed v7b's win log loss interval includes zero.
- **v7c is worse on points log loss** (+0.008 [0.002, 0.014]): without tails it is too sure about cars outside the points. That is the case for keeping the tails.

- **You chose v7b** at the checkpoint (2026-12-23). **Model v7b is the current model.**

**Calibration of the two groups of R-28** (reported, not part of the rule):

| Model | Win forecasts above 30%: forecast | happened | n | Favourite: forecast | won | Points forecasts of 10% or less: forecast | happened |
|---|---|---|---|---|---|---|---|
| v5b | 45.5% | 78.6% | 14 | 42.0% | 64.7% | 2.0% | 9.4% |
| v7 | 47.2% | 75.0% | 16 | 45.5% | 64.7% | 1.9% | 9.3% |
| v7b | 47.3% | 75.0% | 16 | 45.6% | 64.7% | 2.3% | 9.3% |
| v7c | 45.9% | 63.2% | 19 | 47.1% | 64.7% | 1.8% | 9.0% |

- **The gap mostly remains.** The favourite's average forecast rises by 3 to 5 points, against a gap of 23. So a few large pace errors explain only a small part of it.
- **The low points forecasts do not move.** Cars given 10% or less still score about four times as often as forecast.
- **The rest may be luck.** The favourite won 11 of the 17 races. If v5b's probabilities were right, 11 or more would happen in 4% of such seasons, and with v7b's in 8%. The holdout is the only clean test.

![Calibration of v7b over 17 races](reports/2026-calibration-v7b.png)

## Holdout evaluation (Stage 8b, D-065)

**Run once, on 2026-12-23,** by a protocol committed before rounds 21 to 23 were downloaded (`e25da76`). Rounds 10, 14, 18, 21, 22 and 23, which no model had used.
- Backtest `20261223T152904Z-backtest-dc0b97c6`, code `9a62729`, snapshot `2026@20261223T152517Z-e53eae63`, engine `stage5d-weather`, seed 20261112, 1,000 simulations per race. Regulations as in force at each race; no new FIA issue since 11 November.
- Command: `uv run f1sim validate holdout --final`. It refuses to run again.

| Predictor | Position error | Spearman | Brier win | Brier podium | Brier points | Win log loss | RPS |
|---|---|---|---|---|---|---|---|
| **simulator v7b** | 1.34 [0.95, 1.90] | 0.935 [0.880, 0.968] | 0.021 [0.014, 0.028] | 0.054 [0.043, 0.071] | 0.097 [0.084, 0.110] | 0.072 [0.057, 0.091] | 0.090 [0.080, 0.103] |
| simulator v5b | 1.32 [0.95, 1.85] | 0.938 [0.890, 0.968] | 0.023 [0.017, 0.030] | 0.058 [0.047, 0.073] | 0.098 [0.085, 0.112] | 0.080 [0.065, 0.098] | 0.091 [0.081, 0.104] |
| grid order | 1.80 [1.16, 2.68] | 0.854 [0.720, 0.951] | 0.032 [0.027, 0.038] | 0.062 [0.048, 0.078] | 0.127 [0.090, 0.171] | 0.103 [0.088, 0.122] | 0.114 [0.098, 0.135] |
| qualifying pace | 1.48 [1.03, 2.09] | 0.921 [0.856, 0.964] | 0.033 [0.028, 0.038] | 0.061 [0.045, 0.080] | 0.104 [0.090, 0.120] | 0.106 [0.091, 0.123] | 0.102 [0.094, 0.114] |
| long-run pace | 3.99 [3.43, 4.48] | 0.499 [0.353, 0.624] | 0.043 [0.038, 0.048] | 0.111 [0.098, 0.123] | 0.199 [0.169, 0.226] | 0.190 [0.134, 0.273] | 0.154 [0.144, 0.165] |

**1. Does it do as well on new races?** Yes: no metric is worse than expected, and six are better.

| Simulator v7b | 17 scored races | Holdout (6) | 95% range for six such races | Inside |
|---|---|---|---|---|
| Position error | 2.32 | 1.34 | 1.70 to 3.06 | better |
| Spearman | 0.781 | 0.935 | 0.682 to 0.880 | better |
| Kendall | 0.646 | 0.823 | 0.547 to 0.744 | better |
| Brier win | 0.025 | 0.021 | 0.013 to 0.039 | yes |
| Brier podium | 0.065 | 0.054 | 0.043 to 0.092 | yes |
| Brier points | 0.168 | 0.097 | 0.120 to 0.222 | better |
| Brier not classified | 0.143 | 0.116 | 0.104 to 0.184 | yes |
| Log loss win | 0.088 | 0.072 | 0.051 to 0.138 | yes |
| Log loss podium | 0.206 | 0.179 | 0.145 to 0.308 | yes |
| Log loss points | 0.536 | 0.317 | 0.391 to 0.691 | better |
| RPS | 0.129 | 0.090 | 0.105 to 0.157 | better |

- **These races were easier to predict.** Grid order and qualifying pace also did better than their own ranges on RPS and position error. Fewer cars dropped out (3.2 a race against 4.1). Both were noticed afterwards.
- **So do not read 1.34 as the model's usual position error.** Over all 23 races it is 2.06.

**2. Does it beat the baselines on RPS?** Yes, in every one of the six races.

| RPS | v7b | v5b | Grid order | Qualifying pace |
|---|---|---|---|---|
| 10 Belgium | 0.087 | 0.088 | 0.125 | 0.100 |
| 14 Spain (Madrid) | 0.086 | 0.087 | 0.100 | 0.100 |
| 18 United States | 0.077 | 0.078 | 0.097 | 0.087 |
| 21 Las Vegas | 0.121 | 0.121 | 0.162 | 0.129 |
| 22 Qatar | 0.076 | 0.078 | 0.095 | 0.095 |
| 23 Abu Dhabi | 0.094 | 0.097 | 0.102 | 0.104 |

- The margin over qualifying pace is 0.012 [0.010, 0.015], against 0.003 on the scored races. It is larger than the scored races suggest for any six (up to 0.006), and I have no tested explanation.

**3. Was the switch to v7b right?** The evidence supports it. RPS is 0.0014 lower [0.001, 0.002] (5 of 6 races) and win log loss 0.008 lower [0.005, 0.011] (6 of 6). Position error is 0.02 higher [0.00, 0.05].

**4. Are favourites underestimated again** (R-28)? The same direction, but not proof.

| Favourite's win | Races | Average forecast | Won | Chance of that many or more if the forecasts were right |
|---|---|---|---|---|
| v7b, holdout | 6 | 46% | 4 | 28% |
| v7b, scored | 17 | 46% | 11 | 8% |
| v7b, all | 23 | 46% | 15 | 4% |

- The other half of R-28 did not repeat: of 31 cars given 10% or less for points, none scored (1.8% forecast; 9.3% happened on the scored races).

![Calibration of v7b on the six holdout races](reports/2026-holdout-calibration-v7b.png)

**Limits.** Six races are a sanity check. Resampling only six makes intervals too narrow. Lap times are the same under both models, because they differ only in how the pace errors are spread.

## Real grid drops (Stage 9c)

**Does the model charge the right price for a low start?** Measured on 2026-12-26 for the what-if page (D-070). No model was changed.
- Model v7b, code `a5d909e`, snapshot `2026@20261223T152517Z-e53eae63`, engine `stage5d-weather`, seed 1, 1,000 simulations per race from the official grid. Regulations as in force at each race. All 23 completed races, the six holdout races included.
- **The cars:** 29 starters began at least three places below where they qualified, all after penalties, in 13 races. 22 of them had new power unit parts. 27 were classified.
- **The measure:** the real finishing place minus the average place forecast for the car when it finishes. Fewer cars dropped out than forecast, which moves everyone back, so the dropped cars are compared with all other finishers. A minus means that they did better. 95% intervals from resampling whole races.

| Dropped cars against the other finishers | Cars | In places | In ranks among the finishers |
|---|---|---|---|
| All 23 races | 27 | −0.94 [−1.83, +0.24] | −1.35 [−2.26, −0.15] |
| The 17 scored races | 18 | −1.20 [−2.07, +0.04] | −1.48 [−2.65, +0.25] |
| The 6 holdout races | 9 | −0.41 [−2.15, +2.49] | −1.09 [−2.22, +0.78] |

- **Reading:** dropped cars finished about one place higher than the model expected. That is what a cost of a low start that is too high would look like, and it fits R-25 (too few passes in the engine). It is not proof: five of the six intervals include zero. Within the 13 races alone it is −1.13 places [−2.08, +0.08].
- **Another explanation is the new engine parts,** which the model does not know about. With them the difference is −1.30 places [−2.18, −0.13] (21 cars), without them +0.29 [−1.41, +2.15] (6 cars). I made this split after seeing the first result, and six cars are few.
- **For the page:** the real gain from a better start may be smaller than it says.
- If a model change follows, it has to be declared and measured on the 17 scored races alone.

## Not yet run

| Baseline | Status |
|---|---|
| Bookmaker probabilities | Only if you supply them (`templates/bookmaker_odds.csv`) |
| Lap-time, tyre and strategy metrics (MATHS.md 17) | Stage 4 and later: v0 has no tyre or strategy model to score |
