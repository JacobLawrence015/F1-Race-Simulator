# Model performance

Backtest results for each model version. Every modelling change from Stage 3 onwards adds a row.

## Status

**No model exists and no backtest has been run. NOT RUN.** Nothing in this project may yet be described as accurate.

## Rules for this file

- Each entry names the model version (git commit), the data snapshot, the regulation versions, the seed and the races used.
- Every metric is shown with a bootstrap interval over races. With about twenty races these intervals are wide; differences inside them are not findings.
- Holdout races never appear in this table until the final evaluation in Stage 8. The proposed holdout is rounds 10, 14, 18, 21, 22 and 23 (`DECISIONS.md` P-005, approved 2026-11-10).
- Predictions for race *k* use only information available before its scheduled start.
- Results built on synthetic data are not recorded here.

## Results

| Model version | Date | Races | Finishing-position error | Spearman | Brier: win | Brier: podium | Brier: points | Log loss: win | Ranked probability score | Lap-time error (s) | Notes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| – | – | – | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | No model yet |

## Baselines

| Baseline | Date | Races | Finishing-position error | Spearman | Brier: win | Brier: podium | Brier: points | Notes |
|---|---|---|---|---|---|---|---|---|
| Grid order | – | – | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | Stage 3 |
| Qualifying pace | – | – | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | Stage 3 |
| Long-run pace | – | – | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | Stage 3 |
| Simulator, incidents off | – | – | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | Stage 3 |
| Bookmaker probabilities | – | – | NOT RUN | NOT RUN | NOT RUN | NOT RUN | NOT RUN | Only if you supply them |

Metric definitions are in `MATHS.md` section 17.
