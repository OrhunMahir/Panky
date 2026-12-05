# Rows along the tilt of a page, as a second reading (Sat 5 Dec, night)

Branch `orhun/tilt-second-opinion`. **Not uploaded to Kaggle and not merged.** Without `PANKY_ROWS` set, the branch
reads, decides and writes exactly what `main` (1f8a6b5) does: train and test replay to the same bytes.

## What was wrong

`ocr.lines_from_boxes` puts two line boxes into one row when their heights on the page overlap. On a photo or a scan
that lies askew, the right end of a printed line stands a row lower or higher than its left end, and an amount is
joined to the label of the neighbouring line. A dev photo tilted by 3 degrees read

    Zwischensumme
    zuzüglich MWST 8.1% auf 12 020.00   CHF 12 020.00
    Total   973.62
    CHF 12 993.62

where the page prints `Zwischensumme CHF 12 020.00`, `zuzüglich MWST ... 973.62`, `Total CHF 12 993.62`.
36% of the dev pages and 36% of the test pages get other rows once the rows follow the tilt (49% and 50% of the
invoices); test is not more tilted than dev.

## What the branch adds

1. `lines_from_boxes(..., level=True)`: on a page whose long line boxes are tilted by more than `TILT` = 1 degree,
   every box is set level by the slope of the lines at its height before the rows are formed (the slope comes from the
   median of the upper and of the lower half of the long boxes, so a photo taken at an angle is followed too). What
   stands in a box does not change, only which boxes share a row. A straight page keeps its rows.
2. `PANKY_ROWS=level` reads the pages that way, under a cache key of its own (`...:level1`). It is a second run of the
   same invoices, not a replacement (see the dev result below).
3. `panky.second_opinion`, taken unchanged from Julien's `fable-solution`: the first run's answer stands unless it
   refuses for reading reasons only and the second run pays with no reason at all; then the second run's answer is
   taken whole. A firm reason always stands, and the second run never refuses what the first one pays.
4. `ocr.two_readings` (from `orhun/ocr-one-detection`): the two readings of a page share one detection. Half the OCR
   time; on the Mac all 609 dev pages gave the same cells as the committed cache.

## Measured

Rows along the tilt as the **only** reading, dev 300 (read on Orhun's Mac, 253 new Apertus questions):

| | main | rows along the tilt |
|---|---|---|
| Extraction | 0.9986 | 0.9987 |
| Wrong decisions | 0 | 1 false refusal |
| Product | 0.9986 | 0.9947 |

6 fields that were wrong are right (3 invoice dates, 2 due dates, a net total), 5 that were right are wrong, and one
good invoice is refused: from the tidy VAT table of a tilted multi-rate page Apertus takes the net of the 8.1% rate
for the net total. So it is not the first reading.

Main first, rows along the tilt as the second opinion:

| Set | main | combined | answered by the second reading |
|---|---|---|---|
| Dev 300 | 0 wrong decisions | 0 wrong decisions, same file | 0 of 74 refusals for reading reasons only |
| Holdout 100 (read once) | 0.995, 0 wrong decisions | the same file byte for byte | 0 of 30 |
| Damaged copies of dev (93 whose files match the baseline's) | 10 false refusals, 0 false pays | **9 false refusals, 0 false pays** | 1 of 33 |
| Test 200 (counts only) | pays 91 | pays 93 | 2 of 52 |

On test the combined file differs from main's current output in 2 decisions (both from refuse to pay) and in the
dates of one invoice. The second run was read on Batu's machine, the dev, holdout and damaged-copy runs on Orhun's.

## How to rebuild `submissions/candidate_tilt_second_opinion_test.csv` (sha256 `51bd61cf…e702`)

    make reproduce-second

runs, with the model server unreachable and from the committed caches only,

    uv run python -m panky.run --split test --out runs/reproduce_first.csv
    PANKY_ROWS=level uv run python -m panky.run --split test --out runs/reproduce_second.csv
    uv run python -m panky.second_opinion runs/reproduce_first.csv runs/reproduce_second.csv --out runs/reproduce_second_opinion.csv

and compares the result with the file byte for byte (checked in the cloud clone: identical, 0 model calls).
The run files and their detail files are in `eval/tilt_rows/`.

## Open points

- The second opinion changed no decision on dev and holdout, so their labels say nothing about the 2 test decisions;
  the only labelled evidence is the damaged copies (1 good invoice paid, no fraud paid).
- The team rule against uploading files that differ by 1 or 2 decisions: this file differs from the PR #42 upload in
  3 decisions and from main's current output in 2.
- `TILT` was set from the look of dev pages (below 1 degree the two groupings differ in a few header rows and
  neither is better) and not tuned on a score.
