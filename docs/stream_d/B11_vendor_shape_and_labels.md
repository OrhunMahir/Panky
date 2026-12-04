# B11: the vendor's invoice-number shape and forbidden labels (`decide.py`)

Batu's two tasks from `docs/TONIGHT_PLAN.md` (Fri 4 Dec), offline, no gateway. Base: `main` a92a2ac.
PR for Julien (decide.py is his to merge).

## What changed

1. **Per-vendor number shape** (PR #52 idea 4). `Records.shapes` holds the one shape of each vendor's paid
   invoices (`0021/2025` -> `dddd/dddd`). Measured on `elsinore.sqlite`: 117 of 117 vendors with history have one
   shape; 265 of 265 training invoices of these vendors fit it; the 7 that do not are the invoices with no number.
   - A reading in the vendor's shape is accepted (this also covers shapes outside the three global ones, should
     a vendor have one).
   - A reading in another shape, or none, is replaced by the **one** number printed in the vendor's shape: at an
     invoice-number label first, then anywhere on the page. The vendor's postcode (records) and the read postcode
     are never candidates. With no such number, or two, the reading stays: the shape never refuses on its own.
2. **Forbidden labels.** A number printed only after a customer, order or delivery-note label (`Kundennummer`,
   `Codice cliente`, `N° client`, `Bestell-Nr.`, `Lieferschein`, `DDT`, `Customer no.` ...) is not the invoice
   number: it is replaced as above, else missing. An invoice date printed only after a delivery, order or
   service-period label (`Lieferdatum`, `Consegnato il`, `Date de livraison`, `Delivery date` ...) is replaced by
   the one date printed after an invoice-date label, else left empty (`issued_on` decides nothing).
   - The label of a value is the cell right before it on its line, or the header cell above it in its column.
   - **Guard found on dev:** when the OCR merges a header row with its values (`DATA EMISSIONE   DATA ORDINE
     06.10.25 ...`), two labels stand side by side and which value is whose cannot be told: no label is read.
     Without this guard the date rule broke 2 correct dev dates (`doc-0ed2ad643a72`, `doc-78c1088ab234`); due-date
     labels were dropped from the forbidden list for the same reason (a tilted row put the invoice date after
     `SCADENZA`).
3. Both apply only where the decision passes the records (`checked(x, text, rec)`, `corrected(..., rec=rec)` in
   `panky.run` and `evaluation.replay`). `panky.extract`'s proposals to Apertus call `checked(x, text)` without
   records and are unchanged, so **the prompts and the committed model cache stay valid**.

## Measured (all offline, this branch vs `main` a92a2ac)

Readings are the training answers (`data/train.csv`), the saved 70B dev readings of `9a877a0`
(`eval/dev_predictions_9a877a0_70b.csv`), and the committed test cache. "Missed number" sets the number to null;
"confused number" sets it to each other printed number with an invoice number's shape (up to 3 per invoice), which
is what a model does when it takes a customer or order number.

| Set | Readings | Decisions right, main -> branch | Numbers right, main -> branch |
|---|---|---|---|
| dev 300 | correct fields | 300 -> 300 | 300 -> 300 |
| dev 300 | missed number | 293 -> **300** | 285 -> **294** |
| dev 300 | confused number (393 cases) | 362 -> **393** | 0 -> **165** |
| dev 300 | 70B readings of 9a877a0 | 295 -> 295 | 300 -> 300 |
| holdout 100 (once) | correct fields | 100 -> 100 | 100 -> 100 |
| holdout 100 (once) | missed number | 100 -> 100 | 98 -> **100** |
| holdout 100 (once) | confused number (115 cases) | 115 -> 115 | 0 -> **52** |
| damaged dev100 (real readings) | right decisions | 85 -> **86** | 0 false pays -> 0 |

- **No new wrong decision anywhere**; every change is a repair. The 31 confused-number repairs on dev are duplicates
  of paid invoices that a wrong number hid (`already_paid`), plus one invoice with no number where a customer
  number had been taken (`missing:number`).
- Dates: the correct date is kept on 300/300 dev and 100/100 holdout. On the 9a877a0 readings one wrong date
  becomes empty (score unchanged).
- `missing:number` fires on dev 4/300 (= the 4 invoices with no number), main and branch alike.
- **Test, aggregate only (rule 6c):** rerun from the committed caches with the model server unreachable (0 cache
  misses): the file is **byte-identical** to `submissions/final_test_ocr2.csv` (sha256 7a186cf6...). `missing:number`
  stays at 9/200, no decision and no field changes. The change does not move the current file; it guards the next
  combined run (new readings from the re-read and the medium OCR) against missed and confused numbers.

**Damaged copies (dev100, seed 7):** the damaged run's detail file (100 real readings of `data/degraded/`) replayed
on main and on this branch, each text taken from the damaged PDF's OCR, not from `train/` (asserted per invoice,
100/100; no new OCR, no model call):

| | main | this PR |
|---|---|---|
| False pays | 0 | 0 |
| False refusals | 15 | 14 |
| Decision score | 0.8295 | 0.8409 |
| Extraction score | 0.9165 | 0.9184 |

One false refusal repaired, no new false refusal, no new false pay; the extraction changes on 3 invoices.

## After the merge: what `main` keeps (re-measured Fri 23:10, `main` e0e3809 vs a92a2ac)

Two team PRs narrowed task 1 after PR #53 was merged:
- **PR #56:** a number in the vendor's shape counts only right at an invoice-number label, never one printed
  elsewhere on the page (no page-wide search).
- **PR #61, rule 6a(i):** a field Apertus left empty is never filled in by code. A number found for an empty reading
  only adds `already_paid`; it no longer saves the invoice from `missing:number`. The second look of PR #54 asks
  Apertus again before such a refusal.

Same offline harness as above, gold readings, `main` e0e3809 against a92a2ac (before #53):

| Set | Readings | Decisions right | Numbers right |
|---|---|---|---|
| dev 300 | correct fields | 300 -> 300 | 300 -> 300 |
| dev 300 | confused number (393 cases) | 362 -> **393** | 0 -> **165** |
| dev 300 | missed number, no second look | 293 -> 174 | 285 -> 4 |
| holdout 100 | correct fields | 100 -> 100 | 100 -> 100 |
| holdout 100 | confused number (115 cases) | 115 -> 115 | 0 -> 52 |
| holdout 100 | missed number, no second look | 100 -> 58 | 98 -> 4 |
| dev 300 | 70B readings of 9a877a0 | 295 -> 295 | 300 -> 299 |

- The confused-number repairs (hidden duplicates, customer numbers) and the date rule (300/300, 100/100 correct
  dates kept) are all still in `main`.
- "Missed number" now refuses by design (6a(i)); the row is a worst case without PR #54's second look, not a
  measurement of the pipeline. The one number lost on the 9a877a0 readings is the same rule (`doc-26a020f115d1`,
  Apertus read none; the decision is not_pay either way).
- The damaged-copy row above (85 -> 86) was measured by Orhun on PR #53 itself, before #56 and #61.

## Not measured here (needs the real dev logs or the gateway)

- The final pipeline's own dev readings (8a03719 / 3e6d21f) are not in the repo (`logs/` is gitignored). Whoever
  has `logs/<dev run>_detail.jsonl`:

  ```
  make replay DETAIL=logs/<dev run>_detail.jsonl OUT=runs/b11_dev.csv
  make peek PREDICTIONS=runs/b11_dev.csv SPLIT=dev        # expect 0.9986, 300/300 decisions
  ```
- Julien's combined run picks this up with no extra step (it is in `decide.py`).

## Risks

- The page-wide search could pick another number in the vendor's shape when the true number is hidden. Measured:
  0 of the 8 train invoices with no number (dev and holdout) get one. Postcodes are excluded; 5-digit vendors are the
  exposed ones (`00015`-style numbers next to 5-digit postcodes).
- The label rules read OCR layout. On tilted pages labels and values can swap rows; the merged-header guard and
  "every occurrence must be after a forbidden label" keep it conservative. It never fired wrongly on correct
  dev/holdout fields.
