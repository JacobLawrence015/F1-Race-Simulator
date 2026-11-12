# Model performance

Backtest results for each model version. Every modelling change from Stage 3 onwards adds a row.

## Status

**Version 0, 2026-11-12.** Model v0 and three baselines have been backtested on the 17 completed non-holdout 2026 races. v0 is a deliberately minimal starting point (D-038), not a forecasting model anyone should rely on. Nothing in this project may yet be described as accurate.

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

## Not yet run

| Baseline | Status |
|---|---|
| Bookmaker probabilities | Only if you supply them (`templates/bookmaker_odds.csv`) |
| Lap-time, tyre and strategy metrics (MATHS.md 17) | Stage 4 and later: v0 has no tyre or strategy model to score |
| Reliability diagrams | Stage 7 and 8, from the stored forecasts (D-041) |
