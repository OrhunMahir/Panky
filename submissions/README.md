# Submissions kept for comparison

## v10.csv: Kaggle public 0.94656 (identical to the v9 upload)

- **Reading:** `panky.run --split test --model apertus-v1-5-70b` (every question to the 70B; no invoice
  needed the 8B fallback on test), with the extraction code of main `68eb182` (PRs #4 to #6: field fixes
  and the check-digit second reading). That is **before** PR #7 (VAT question and signals) and PR #9 (`check_labels`).
- **Decision:** decide v10 (main `ddf83b9`, PR #11), applied to that run's saved answers with a replay
  (as `make replay`, no model calls). `corrected()` wrote the checked fields.
- **Env:** `LLM_BASE_URL=https://gateway.keera.ch/api/v1`, `LLM_NAME=apertus-v1-5-8b`, `--model apertus-v1-5-70b`.
- **Reproducing it exactly** needs that run's cached answers (`cache/llm` on Julien's machine, not committed).
  The 70B is not deterministic enough to rebuild the same 200 readings from an empty cache.

# Shared for error analysis (dev only; the holdout is never listed)

- `../shared/dev_predictions_main_70b.csv`: main `e22353f` + make replay, `LLM_ROUTE=all`, all 300 dev invoices
  (extraction 0.9931, decision 0.9813, product 0.9745; holdout 0.9739).
- `../shared/dev_errors_main_70b.md`: `make errors` on it, every wrong field and decision, truth next to prediction.
