# Branch `fable-solution`: candidate C1 (Fri 4 Dec, late evening)

Julien's candidate on top of `main` 9db567c. **Not uploaded to Kaggle and not merged.** It differs from the medium-OCR
upload (0.96039, submission 59361205) in 2 decisions and 4 rows of fields, which is inside the team's near-duplicate
rule, so its evidence is the gates below, not a public score.

## What it adds to main

1. **An invoice number counts for the decision only at an invoice-number label** (`decide.read_number`). A number with
   the right shape that stands at no label is written as read, but the invoice gets `missing:number`; the second look
   (`panky.reread`) pays it when it finds the number at a label on the straightened view. `reread.supported()` uses
   the same label test as the decision.
   - Why: when the real number is hidden, Apertus takes a project, contact or reference number.
   - Train: 167 of 168 invoices to pay print their number at a label. The one other (`doc-cbc2b69c6550`, header rows
     swapped by the OCR) is paid again by the second look.
2. **`extract.correct_by_qr`**: a reading that differs from the invoice's own QR bill is corrected to the QR bill's value.
   An empty reading stays empty (rule 6a(i)).
   - Why: on all 235 training invoices with a QR, the creditor's name and address, the currency, IBAN, amount and
     reference, and the invoice number in the message are exactly the true values (typos included). The message is
     empty exactly when the number is hidden.
3. **`PANKY_READER=m2`**: the PP-OCRv6 medium models for the first reading (two readings per line as before).
   The second view of `panky.reread` stays on the small models (`VIEW_READER`).
4. **`panky.second_opinion`**: two runs with two OCR readers are combined. The first run's answer stands unless it
   refuses for reading reasons only and the second run pays with no reason at all; then the second run's answer is
   taken whole. A firm reason always stands, and the second opinion never refuses what the first run pays.

## Measured

| Set | main | this branch |
|---|---|---|
| Dev 300 (small OCR) | 0.9986, 0 wrong decisions | **0.9987**, 0 wrong decisions |
| Holdout 100 (small OCR, compared without labels) | | 0 decisions changed, 1 field changed |
| Damaged copies, medium OCR, second opinion (replay, no second look) | 12 false refusals, 0 false pays | **10 false refusals, 0 false pays** |
| Test | medium upload 0.96039 | 2 decisions and 4 rows differ; pays 90 |

On test, 4 of the 34 pays without a QR had a number at no label. The second look found 2 of them at a label, 1 is
paid by the second opinion, and 1 stays refused. The QR bill corrects 1 number, 1 city and 1 reference.

**Not measured yet:** dev and holdout with the medium OCR (the reading finishes in the night), and the second opinion
on dev.

## How to rebuild `submissions/candidate_c1_test.csv` (sha256 `5d398a17…`)

```bash
PANKY_READER=m2 uv run python -m panky.run --split test --out runs/first.csv
PANKY_READER=2  uv run python -m panky.run --split test --out runs/second.csv
uv run python -m panky.second_opinion runs/first.csv runs/second.csv --out runs/final.csv
```

Verified byte for byte on Julien's machine from his caches. **Rule 7d is not met yet:** the medium OCR cache
(`cache/ocr`, reader `m2`), the new Apertus answers in `cache/llm` and the checksums of the two medium model files
(det `92078b73…`, rec `eef44482…`) are not committed, and `make reproduce` does not run the two readers yet.

## Known open points

- 6 test invoices break invariants that hold on all of train (payment terms of 10/14/20/30/45/60 days, reference
  check digits, zip format per country, never-empty fields). They are certain reading errors and not fixed yet.
- The findings behind these rules are in `TEAM_STATUS_JULIEN.md` (section 7, not in git).


## Candidate C3 (Kaggle 0.97397, submission 59364731): rule 7d

`submissions/candidate_c3_test.csv` (sha256 `7d21e8c408e65855…`) is rebuilt byte for byte from the
committed caches, with the model server unreachable and no OCR run:

```bash
make reproduce-c3
```

which runs:

```bash
PANKY_READER=m2 LLM_BASE_URL=http://127.0.0.1:9 LLM_NAME=apertus-v1-5-8b LLM_NAME_STRONG=apertus-v1-5-70b LLM_ROUTE=all \
  uv run python -m panky.run --split test --out runs/c3_first.csv
PANKY_READER=2  LLM_BASE_URL=http://127.0.0.1:9 LLM_NAME=apertus-v1-5-8b LLM_NAME_STRONG=apertus-v1-5-70b LLM_ROUTE=all \
  uv run python -m panky.run --split test --out runs/c3_second.csv
uv run python -m panky.second_opinion runs/c3_first.csv runs/c3_second.csv --out runs/reproduce_c3.csv
```

Committed for it:
- `cache/llm`: every answer both runs read (703)
- `cache/ocr`: the first reading of all 416 test pages with both readers (`m2` and `2`), and the second-look views (`view1`)
- `cache/qr`: all 200 test invoices

With every page cached, RapidOCR builds no engine, so the medium model files are never downloaded during a rerun.
Running the medium reader on pages that are not cached downloads them from modelscope (det sha256 `92078b73…`,
rec `eef44482…`).
