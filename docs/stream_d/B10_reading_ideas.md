# B10: Better reading that holds on the private half

Owner: Batu (Stream D). For: Orhun (`ocr.py`, `extract.py`), Julien (`decide.py`, eval). Proposal only: no file
of the pipeline is changed. Prototypes: `eval/reading_bench.py`, `eval/reading_bench_fr.py`.
Data used: training invoices only (dev and damaged copies of dev from `make degrade`). No test invoice was
opened and no Kaggle score was used to choose anything. The few test numbers below are aggregates over all 200
test files (page shape, tilt, null rates of our own final CSV), used only to see whether test looks like train.

## 1. Bottom line

- **Dev cannot tell us any more what helps.** The final code replays dev from the committed cache at 0.9986 with
  0 wrong decisions (offline, 0 model calls). Every remaining idea moves dev by at most one or two fields, which is
  noise. Tuning further on dev is how the dev-to-public gap (0.998 vs 0.960) grows.
- **Change the yardstick, not the rules, and make it look like test.** We already have a harder, legal, labelled
  set: the damaged copies of dev (`make degrade`, train data only). On them the final pipeline reads 0.913 and
  decides 0.809 (16 false refusals, 1 false pay; `eval/robustness_degraded_dev100.md`). But three of four copies are
  turned by a quarter or half turn, and the real test pages are all portrait (2.1). Drop the quarter turns from
  `degrade` (keep half turns, ±4° skew, stains, strike-through, blur, JPEG), then judge every reading change on
  two sets: clean dev must not drop, realistic damaged copies must rise. That kind of gain does not depend on
  which invoices we happened to see, so it is the kind that carries to the private half.
- **The OCR is not where most of the remaining risk is.** A quarter-turn guard lifts the OCR ceiling on the copies
  from 0.924 to 0.985, but straightening alone gives only +0.004 and real invoices are never quarter-turned. Of the
  16 false refusals on the copies, 8 had every needed value in the OCR text already: Apertus chose the wrong line.
- **Ranked proposal (section 3):** (1) realistic damaged copies as the yardstick, (2) re-read before refusing,
  (3) two readings that must agree on the key fields, (4) straighten tilted pages, (5) quarter-turn guard only when
  a page reads as noise, then PP-OCRv6 medium, low-confidence line re-OCR, QR anchoring. (2) and (3) need Apertus
  calls, which only Orhun's machine can make tonight (the gateway is not reachable from here).

## 2. What we measured

### 2.1 Test looks like train, with slightly more tilt (aggregates, no single invoice)

| Input property | Train (400) | Test (200) |
|---|---|---|
| Pages in landscape or with a PDF rotation flag | 0 | 0 |
| Pages with a text layer (digital) | 11% (90 of 803) | 9% (37 of 416) |
| First pages tilted by more than 1° (projection profile) | 4.8% | 6.0% |
| First pages tilted by more than 2° | 1.2% | 2.0% |

So: no quarter-turned pages in the real data, and a little more tilt on test than on train. Tilt is exactly what
breaks our row grouping (`docs/FAILING_INVOICES.md`, cause 1: 7 of the last 11 dev field errors).

Null rates of our own final CSV against the train truth:

| Field empty | Train truth | Dev prediction | Test prediction |
|---|---|---|---|
| number | 2.0% | 1.3% | **4.5%** |
| total | 3.5% | 4.7% | 2.0% |
| IBAN | 5.0% | 3.3% | 3.5% |
| UID | 7.2% | 7.3% | 7.5% |
| reference with a bad check digit | 0% | 0% | 0.5% (1 invoice) |

The number gap is the B8 shape-gate risk again (up to about 5 invoices refused for a number we read but dropped).
The total gap is within sampling noise for 200 invoices. Neither is used to tune anything here.

### 2.2 OCR ceiling: does the text Apertus gets even hold the true value?

`eval/reading_bench.py` runs the pipeline's own reader (`panky.ocr.read`, page at scale 3) on differently prepared
page images and scores each text with the ceiling test of `src/evaluation/ocr_bench.py` (one pass/fail per non-null
true field, weighted like the score). Apertus cannot copy a value the OCR never produced, so this is the upper
bound of the extraction.

Pipeline code at `main` 891d50d; OCR = RapidOCR PP-OCRv6 small, as in production. 40 = the first 40 dev ids
(sorted); damaged = their `make degrade` copies (seed 7).

| Variant | Clean dev 40 | Damaged copies 40 | Damaged: invoices with a missed value |
|---|---|---|---|
| base (today's reader) | 0.9928 | 0.9235 | 19 |
| orient (quarter-turn guard + straighten, then today's reader) | **0.9928** (no loss) | **0.9845** | **6** |
| deskew only (straighten, no quarter-turn guard) | n/a | 0.9271 | 19 |
| union (base text + orient text) | 0.9928 | 0.9845 | 6 |

Per field on the damaged copies, base → orient: due date 0.78 → 0.98, reference 0.79 → 1.00, IBAN 0.93 → 1.00,
issue date 0.90 → 0.98, total 0.95 → 0.97, UID 0.89 → 0.91, number 0.98 → 1.00.

**Read this honestly:** almost all of the gain comes from the quarter-turn guard (deskew alone: +0.004, measured on the same copies, where it cannot undo a quarter turn). The real
train and test pages are all portrait with no rotation flag (2.1), so real invoices are not quarter-turned and
this gain will **not** show on the private half. The damaged copies overstate this one kind of damage: three of
four copies are turned by 90°, 180° or 270°. Straightening alone is small on the copies and zero on clean dev, but it
is the fix for 7 of the last 11 real dev field errors (`FAILING_INVOICES.md`) and test is slightly more tilted.

### 2.3 The damaged-copy false refusals: would a second reading have the value?

`eval/reading_bench_fr.py`: for each false refusal on the damaged copies (reasons from
`eval/robustness_degraded_dev100.md`), is the true value of each field behind the refusal in today's text (first
letter) and in the straightened text (second letter)?

| Invoice | Refused for | Needed values: today / straightened |
|---|---|---|
| doc-012a8d7faaf8 | vat_implausible:printed_vat | subtotal YY, total YY |
| doc-01923a4d70d5 | missing:number | number YY |
| doc-04916c5389a0 | missing:uid, vat_implausible | uid nn, subtotal YY, total YY |
| doc-16d52538f5be | vat_implausible:printed_vat | subtotal YY, total YY |
| doc-2176af276782 | missing:iban | iban **nY** |
| doc-26929a84e62e | vat_implausible:printed_vat | subtotal YY, total nn |
| doc-29cc9b7acf52 | vat_implausible | subtotal YY, total YY |
| doc-31a9e4663d56 | vat_implausible | subtotal nn, total YY |
| doc-32adda4e9648 | vat_implausible | subtotal YY, total YY |
| doc-36cf221fc9e5 | vat_implausible:printed_vat | subtotal YY, total YY |
| doc-36ebc6c52d7c | missing:uid, missing:number | uid **nY**, number **nY** |
| doc-3930c9d3cd8b | missing:iban, vat_implausible | iban **nY**, subtotal YY, total YY |
| doc-3932ad008ce0 | missing:uid | uid **nY** |
| doc-4279dcd054e1 | missing:uid | uid nn |
| doc-463d725f31d5 | vat_implausible | subtotal nn, total YY |
| doc-556c87eec7cd | missing:uid, missing:iban, vat_implausible:printed_vat | uid **nY**, iban **nY**, subtotal **nY**, total YY |

- **5 of 16** refusals had a needed value missing from today's text and present after straightening (most of them
  on quarter-turned copies, see 2.2).
- **8 of 16** had every needed value in today's text already: the OCR was fine, Apertus (or a printed-VAT line
  read wrong) produced the refusal. Only a second, independent reading can fix these, and it is not OCR work.
- 3 of 16 (and part of 04916c) miss a value in both texts: a better OCR model or a crop re-read is the only hope.

## 3. Ranked ideas

Impact is on the private half, estimated from the damaged copies (the clean dev ceiling is already about 1.0).
One wrong decision on 100 invoices costs about 0.01 of balanced accuracy, so ideas that remove false refusals come first.

| # | Idea | What it fixes | Evidence | Expected private gain | Effort | Risk |
|---|---|---|---|---|---|---|
| 1 | **Realistic damaged copies as the yardstick** (no quarter turns in `src/evaluation/degrade.py`) | We stop tuning on a dev set that is at 0.9986 and start measuring robustness, which is what differs between seen and unseen invoices | Dev replay 0.9986, 0 wrong decisions (1); copies today 0.913 / 0.809 | Indirect, but it is what lets #2–#6 be judged without overfitting | 15 min (one line in `degrade_page`) + one pipeline run on the copies (~10 min with the gateway) | None: eval only |
| 2 | **Re-read before refusing** | A refusal caused by our reading (missing:number/uid/iban/total, vat_implausible) instead of by the invoice | On the copies 16 of 17 wrong decisions are such refusals; 5 have the missing value in a straightened text, 8 have every value in today's text (2.3) | Largest lever on balanced accuracy: one false refusal per 100 invoices is about 0.01 | 2–3 h: for a not_pay whose reasons are all reading-type, extract again (second text from the straightened page, the other model, or `--images`) and re-decide; keep the refusal unless the second reading passes every check | Medium: a second reading can "find" a value that is truly hidden. Guards: the new value must be on the page (`on_page`) and pass its check digit; refusals for blacklist, duplicate, unknown vendor or text addressed to the model are never re-read |
| 3 | **Two readings must agree on the key fields** (IBAN, total, number, UID, reference) | One reading decides alone; also catches a false pay | Not measured (needs Apertus). The other thread's ExtractConf note: two structurally different calls, re-ask only where they disagree | Medium | 3 h; doubles calls on the 70B | Medium: on disagreement ask one focused question with both candidates; never pick the "consistent" one (B7: that hid a real refusal) |
| 4 | **Straighten tilted pages before the OCR** (median slope of the long text boxes, only above ~0.3°) | Values next to the wrong label on tilted scans and photos (dates, number, subtotal) | Fixes the row grouping on all 6 tilted dev invoices behind 7 of the last 11 dev field errors (FAILING_INVOICES.md); copies +0.004; clean dev unchanged | Small but general: test is slightly more tilted than train (2.1) | 1–2 h in `ocr.py`, new `READER` key, re-read cache | Low |
| 5 | **Quarter-turn guard, only when a page reads as noise** (try 90/180/270 at small scale, keep the most confident) | A rotated page (the partner listed rotation among the tampering kinds) | Copies 0.9235 → 0.9845; clean dev unchanged (0.9928) | Near zero on this test set (no landscape pages), insurance for the jury's live demo and real use | 1 h | Low if gated on a noisy page; ungated it adds about 4 small OCR passes per page |
| 6 | **PP-OCRv6 medium models** (other thread: +1.9 pt recognition, +2.1 pt detection, better diacritics) | Character errors (`l'Industrie`, `Sàrl`), weak detection on scans | Not measured: the container cannot download the models. `uv run python eval/reading_bench.py --variants base,medium --set degraded` on Orhun's machine settles it in about 10 minutes | Small to medium, general | 1 line + new `READER`; about 2.5× OCR time | Low if the clean dev ceiling does not drop |
| 7 | **Re-OCR low-confidence lines** at 2× scale or with contrast equalisation, keep the more confident reading (extends `better_lines`) | Letter-spaced headers read as `DA 2 D0 RA` (B7 cause A, one template) | B7: 11 dev date fields came from this before the second reading | Small (dates, weight 1–2) | 2 h | Low |
| 8 | **QR as anchor for the OCR, not for the answer** | A QR-bill that decodes while the printed IBAN/reference in the OCR text does not match it: re-OCR that region at higher scale before asking Apertus | QR on part of the invoices only; a mismatch after a good re-read stays a refusal, as now | Small | 1–2 h | Low: the payload is still parsed strictly and never written over the printed value |
| 9 | **Text layer of digital PDFs** (9–11% of files) as extra evidence | Character errors on digital files | Digital is already 1.0 on dev, 0.98 on holdout | Very small | 1 h | **Never the source of values**: text under a covering patch stays in the text layer, and Artificialy asked for the printed (visible) fields |

What not to do: correct a value towards the vendor master or towards the value that makes the sums add up (B7:
that hid a deliberately inconsistent invoice), tune the number-shape or VAT thresholds on dev again, or look at
which test invoices change (rule 6c(iii)).

## 4. Suggested order for tonight (Orhun's machine, gateway needed)

1. Remove the quarter turns from `degrade_page` (keep `rng.choice([0, 180])`), then `make degrade SPLIT=dev LIMIT=100`.
2. Run the final code on the damaged copies once (it is the baseline: 0.913 / 0.809 at 132d120, re-run at main).
3. Add #2 (re-read before refusing) and measure clean dev and the copies. Keep it if clean dev stays at 0.998 and
   the copies' false refusals drop without new false pays. Then confirm once on the holdout, total only.
4. Merge #4 (straightening, with #5 gated) behind a new `READER`, same two sets, same rule.
5. Only then a Kaggle upload, and only as the second final, so that #42 stays as the safe pick.

## 5. Reproduce

```
make degrade SPLIT=dev LIMIT=100
uv run python eval/reading_bench.py --variants base,orient,union,deskew --set degraded --limit 40
uv run python eval/reading_bench.py --variants base,orient,union --set clean --limit 40
uv run python eval/reading_bench.py --variants base,orient --set degraded --ids eval/degraded_refusals_ids.txt
uv run python eval/reading_bench_fr.py
```

Offline replay of the final on dev (0 model calls, every answer from `cache/llm/`): set `LLM_ROUTE=all`,
`LLM_NAME=apertus-v1-5-8b`, `LLM_NAME_STRONG=apertus-v1-5-70b`, any `LLM_BASE_URL` and `LLM_API_KEY`, then
`uv run python -m panky.run --split train --ids <(make split-ids SPLIT=dev) --out runs/dev_replay.csv` and
`make peek PREDICTIONS=runs/dev_replay.csv SPLIT=dev`.
