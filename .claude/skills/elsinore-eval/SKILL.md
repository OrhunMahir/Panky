---
name: elsinore-eval
description: How our team measures the Artificialy invoice pipeline (Hack Apertus Basel). Use when checking whether a change (prompt, OCR, rule, model, parsing) helped, scoring on dev or the holdout, looking at what the pipeline gets wrong, comparing OCR engines or models, preparing a Kaggle upload or final pick, or writing evaluation numbers for the report or pitch.
---

# Elsinore evaluation

Four people with four Claude sessions change the same pipeline. This skill makes every session measure the same way, so every number is comparable and lands in one run log, `eval/runs.csv`. Artificialy grades the evaluation procedure as "the most important metric": the run log becomes the report's evaluation section.

The tools live in `src/evaluation/`; `make help` lists their targets. If they are missing, the kit's `install-eval.sh` adds them.

## The splits

- **dev**: the training invoices not in the holdout. Read individual errors here; tune prompts and rules here.
- **holdout**: 100 training invoices in `eval/holdout_ids.txt`, fixed once by `make holdout` and committed. Read only its aggregate numbers; every error you study comes from dev.
- **test**: the 200 Kaggle invoices in `data/test/`. They enter the pipeline only as input to a full run that writes `submission.csv`. Every test answer comes from the method; the Kaggle rules forbid hand answers, hand labels, and probing submissions for single invoices.

Predictions are always a CSV in the `submission.csv` format (`id`, `extraction` as JSON of `utils.models.InvoiceExtraction`, `disposition`), for exactly one split: `make split-ids SPLIT=dev` lists its ids.

## Measuring a change

1. **Find the error first.** `make errors PREDICTIONS=<last dev predictions>` lists every wrong field and decision on dev, truth next to prediction, with counts per field and format; `FIELD=total` narrows it. Change one thing aimed at the biggest group.
2. **Replay instead of re-running** when only the decision rules changed: `make replay DETAIL=logs/<run>_detail.jsonl OUT=runs/<name>.csv` re-decides a panky.run's saved readings with the current `decide.py` in about a second, no model calls; then peek or eval that CSV.
3. **Peek while iterating.** `make peek PREDICTIONS=<file> SPLIT=dev` prints the table against the best run without logging. Use it freely on uncommitted work.
4. **Log the committed result.** Commit the pipeline code that produced the predictions, so the row's commit can reproduce them (Artificialy may rerun the commits we name). Then:
   `make eval PREDICTIONS=<file> SPLIT=dev CHANGE="<one line, plain words>" RUN_SECONDS=<seconds the dev run took>`
   Add `MODEL=apertus-v1-5-70b` when the predictions came from another model than `.env`'s `LLM_NAME`; the row records it.
5. **Confirm on the holdout** when dev improved: run the pipeline on the holdout ids and `make eval ... SPLIT=holdout` with the same `CHANGE`.
6. **Decide.** Keep the change when dev improves and the holdout product does not drop: dev decides, the holdout confirms, so we never slowly tune to the holdout. Otherwise revert it; the logged row stays as evidence. The table prints the product's 95% bootstrap interval: about ±2.5 points on dev and ±5 on the holdout, so a smaller difference between two runs is noise, not progress.
7. **Share.** Paste the table into the chat with one line on the biggest per-field or per-format movement, and commit `eval/runs.csv` (a union merge keeps everyone's rows).

Done when the row is committed and the table with its deltas is shown.

## What a logged row holds

Every invoice of the split is scored with `utils.metric`, the code Kaggle uses; an invoice the file does not answer scores 0, as on Kaggle. The row holds who, commit, `LLM_NAME`, the change, extraction, decision (balanced accuracy), product, **false pays** (paid a `not_pay` invoice), **false refusals**, seconds per invoice, a hash of the predictions file (same commit, same hash proves an identical rerun), the score of each of the 11 fields, the scores per format (`digital` vs `image`), and an empty `kaggle_public`.

The test invoices are rotated, stained and struck out, so the clean holdout overestimates. Measure robustness with degraded copies: `make degrade SPLIT=dev LIMIT=50`, then the OCR benchmark with `DEGRADED=1`.

## Reporting

- Quote **holdout** numbers in the report and pitch; dev numbers are for tuning.
- `make history SPLIT=holdout` prints every holdout run as a markdown table, oldest first, best marked: the report's evaluation table and the data for the pitch's "score over time" chart.
- For the OCR choice, cite `eval/ocr_bench/results.md`.

## Kaggle uploads

- 50 uploads a day (reset 01:00 Swiss time). Upload at milestones only, from a committed state, and write the public score into that row's `kaggle_public` cell.
- Once extraction is stable, upload one submission with every disposition set to `pay`: the leaderboard then shows extraction × 0.5, our true test extraction score. Later products divided by it give the test decision score.
- Final picks (2): the best holdout run and a safer variant. The report names the commit and model revision of each.

## Comparing OCR engines

When choosing or changing the OCR step, run the OCR ceiling benchmark: [`ocr-bench.md`](ocr-bench.md). Its current results are in `eval/ocr_bench/results.md`.
