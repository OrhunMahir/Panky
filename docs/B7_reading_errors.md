# B7: Root causes of the remaining reading errors (dev)

Owner: Batu (Stream D). For: Orhun (reading: `extract.py`, `ocr.py`, `qr.py`, `llm.py`) and Julien (`decide.py`).
Input: `eval/dev_predictions_9a877a0_70b.csv` and `eval/dev_errors_9a877a0_70b.txt` (PR 20; candidate commit
`9a877a0`, 70B route + 8B fallback). Dev only, 300 invoices; no holdout invoice was opened.
Method: for each of the 40 wrong fields I searched the committed RapidOCR text (`cache/ocr/`) for the true value
and for the predicted value (all usual date and number formats), and opened the page image wherever the text
alone didn't settle it.

**Starting point:** extraction 0.9924, decision 0.9823 (2 false pays, 3 false refusals), product 0.9749.

## 1. Headline

- **4 of the 5 wrong decisions come from one cause: Apertus takes the wrong number as `subtotal`** on
  invoices with a VAT summary (it takes the base of one VAT line instead of the "total excl. VAT" line). The
  wrong subtotal then breaks the arithmetic check (3 false refusals) or hides a real inconsistency (1 false pay).
- **The 5th wrong decision:** Apertus filled in a total that is not printed (it copied the net, VAT 0%), so a
  "total not visible" invoice was paid.
- Field errors are mostly dates (24 of 40). Half of them are on one template whose date line RapidOCR can't read.

## 2. Errors by cause

| # | Cause | Kind | Fields wrong | Invoices | Decisions wrong |
|---|---|---|---|---|---|
| D | `subtotal` = base of one VAT line ("VAT 2.6% on 13'288.95") instead of the net-total label | Apertus picked the wrong value | 7 | 7 | **4** (1 FP, 3 FR) |
| A | Letter-spaced capitals header ("DATA EMISSIONE 29/05/2024 · DATA DI SCADENZA …") comes out of OCR as "DA 2 D0 RA RA D0 0 RA"; Apertus then takes the service date | OCR misread | 11 (issued 6, due 5) | 6 | 0 |
| B | Date taken from the wrong column in a table header that OCR scrambles (delivery date instead of invoice date; issue and due swapped; wrong year) | Apertus picked the wrong value | 7 | 6 | 0 |
| C | `due_on` left empty although printed ("entro il 27.02.2025", "Payable jusqu'au 05.06.2026") | Apertus missed it | 6 | 6 | 0 |
| E | OCR character errors: "Rue de l'Industrie" read as "de I'Industrie" (3, one of them a digital PDF), "Sàrl" read as "Sârl" (1) | OCR misread | 4 | 4 | 0 |
| F | Apertus "corrects" the printed text: "Urdofr" → "Urdorf", drops the canton in "Ecublens VD" | Format / normalisation | 2 | 2 | 0 |
| G | Total covered on the page; Apertus wrote the net (VAT 0%) as total | Apertus filled a hidden field | 1 | 1 | **1** (FP) |
| H | Invoice number in a scrambled header not returned (1); IBAN not in the OCR text at all (1) | 1 Apertus missed, 1 OCR missed | 2 | 2 | 0 |
| | **Total** | | **40** | | **5** |

By kind: OCR misread 16 (A, E, 1 of H), Apertus picked or filled the wrong value 15 (D, B, G), Apertus left a
printed field empty 7 (C, 1 of H), format 2 (F). No case looked genuinely ambiguous: every true value is printed
and readable by eye.

### The invoices behind each cause

- **D (subtotal):** `doc-2dd0c8d16ed9` (FP: the page prints Imponibile 6,804 but computes VAT on 7,812; Apertus took 7,812, which made the
  invoice look consistent), `doc-31a9e4663d56` (FR), `doc-b27ce875afc2` (FR), `doc-bfe324cb0799` (FR),
  `doc-3c7920f2fa82`, `doc-c73c9b743a13`, `doc-f6ba3958e24d`.
- **A (spaced capitals):** Telecom Bianchi template `doc-01923a4d70d5`, `doc-2b0360670f61`, `doc-5296d84c09d2`,
  `doc-8d9d333985d5`, `doc-ee62e57ead9d` (issued + due each), and `doc-8e1447a84e30` (issued; the OCR line reads "IN 20 0 250000 02 000 002025.").
- **B (wrong column):** `doc-7abadb98b0d4`, `doc-a801ba8ccd2d`, `doc-c4355fa09866` (delivery date taken as issue date),
  `doc-78c1088ab234` (issue and due swapped), `doc-94e15e82cb77` (due year 2025 instead of 2024), `doc-1a672882f85f` (due 25.04 instead of the printed 27.03).
- **C (due empty):** `doc-b0c06da93841`, `doc-ba4648a0a168`, `doc-bfe324cb0799`, `doc-f6d6c07ae533`, `doc-f959d9bc4dcd`, `doc-5b8f64eac54d`.
- **G:** `doc-aec6fe7e1c57`. **E:** `doc-87b1c0c7d443`, `doc-a44a035e1ca0`, `doc-a68f10ba059e` (digital), `doc-4b7ece7e66ab`.
  **F:** `doc-aa17a1933033`, `doc-50cf520a84da`. **H:** `doc-26a020f115d1` (number), `doc-15407651d6ed` (IBAN).

## 3. Top 3 fixes

### Fix 1: anchor `subtotal` to its label (cause D): +7 fields, **4 decisions**

- **Prompt (`extract.py`, Orhun):** "subtotal is the amount printed next to *Total excl. VAT / Total before VAT /
  Net total / Total exkl. MWST / Nettobetrag total / Imponibile / Totale netto / Total HT*. Never the amount after
  'VAT x% on' or a per-rate base in the VAT summary."
- **Check (code):** a finder lists numbers on lines with those labels in the OCR text. If Apertus' subtotal isn't
  one of them and a labelled candidate exists, ask the second focused question with the candidates (same pattern
  as O4 for check digits).
- **Do not** choose the candidate that makes subtotal + VAT = total. `doc-2dd0c8d16ed9` is a deliberately
  inconsistent invoice (refuse): picking the "consistent" number is exactly what turned it into a false pay.
- **Expected on dev (from true fields, optimistic):** 7 subtotal fields right; false refusals 3 → 0, false pays 2 → 1;
  decision 0.9823 → 0.9971.
- **Measured by Julien on dev (4 Dec), both versions lost:** a label-based net (amount after Netto / Subtotal /
  Total HT / Imponibile / exkl. MWST) fixed 1–2 subtotals and broke 7–9 on the 8B and 70B readings, because
  net-like labels also sit on item-group and line-item rows. A focused re-ask of the net when net and total fit no
  Swiss VAT rate changed 1 invoice and fixed no false refusal: the model re-reads the same wrong amount. Any new
  version must be measured on the real readings (`make replay`) and kept only if the holdout does not drop.

### Fix 2: date consistency with the payment terms (causes B and C, part of A): up to +13 fields, 0 decisions

- **Check (code):** parse the terms ("30 Tage netto", "10 giorni netti", "60 giorni", "net 30 days", "30 jours").
  Flag when `due_on < issued_on`, when `due_on − issued_on` ≠ the stated terms, or when `due_on` is empty but
  the text has a sentence with a date after "entro il / bis / by / jusqu'au / Fälligkeit / Scadenza / due".
  On a flag, ask the second focused question with every date found in the OCR text.
- **Why it works here:** in all 6 B cases the right pair is among the printed dates and matches the terms
  (e.g. `doc-7abadb98b0d4`: dates 09.03, 17.03, 27.03 and "10 giorni" → issued 17.03, due 27.03).
- **Expected on dev:** B 7 fields + C 6 fields. Dates weigh 2 (due) and 1 (issued) and drive no decision.
  Risk: an invoice that really prints inconsistent terms; then only a re-read happens, never a computed date.

### Fix 3: re-read garbled header lines from the image (cause A): +11 fields, 0 decisions

- **Detect (code, `ocr.py`):** a line of mostly 1 to 3 character tokens in capitals ("DA 2 D0 RA RA D0 0 RA").
  That is RapidOCR failing on letter-spaced small capitals.
- **Re-read:** send that page region to Apertus as an image (the gateway accepts images) with "transcribe this
  line exactly", or re-run RapidOCR on the crop at a higher scale; add the result to the OCR text as evidence.
  Apertus still does the extraction.
- **Expected on dev:** 6 invoices, 11 date fields. One template accounts for 5 of them, so test invoices on the
  same template gain too. Risk: extra calls on a few percent of invoices only.

### Quick wins (small, no risk measured)

- **Total must be printed (cause G, Julien/Orhun):** keep `total` only if that number appears on an OCR line with a
  total label (Total, Totale, Montant total, Endbetrag, Amount due, Zu bezahlen). Otherwise null → `missing:total`
  → not_pay. Fixes the last false pay. With Fix 1: **decision 1.0 on dev**.
- **"de I'" → "de l'" (cause E):** a normaliser for `I'` before a vowel or capital in French street names. +3 fields.
- **Copy, don't correct (cause F):** one prompt line: "copy names, streets and cities exactly as printed, with typos
  and canton suffixes ('Ecublens VD')". +2 fields.

## 4. Expected total effect on dev (estimate, to confirm with `make eval`)

| Change | Fields fixed | False pays | False refusals | Decision |
|---|---|---|---|---|
| Now (`9a877a0`) | | 2 | 3 | 0.9823 |
| + Fix 1 (subtotal label), estimate; two measured versions lost (section 3) | 7 | 1 | 0 | 0.9971 |
| + total-label check | 1 | 0 | 0 | 1.0 |
| + Fix 2 (dates vs terms) | up to 13 | 0 | 0 | 1.0 |
| + Fix 3 (garbled header re-read) | up to 11 | 0 | 0 | 1.0 |

Fixing all of these on dev risks overfitting: confirm once on the holdout, and only keep a fix that doesn't drop it.

## 5. For REPORT.md, section 4.2 "What we tried and dropped" (proposed new row)

| Idea | Measured result | Why dropped |
|---|---|---|
| Correct `subtotal` (or `total`) so the invoice adds up (pick the candidate for which subtotal + VAT = total) | Error analysis on dev, `9a877a0`: the one false pay caused by the subtotal (`doc-2dd0c8d16ed9`) is an invoice that is inconsistent on purpose; the "consistent" number hides the reason to refuse | Rejected before implementing: the task is to extract what is printed, and an inconsistency is itself a refusal reason. We anchor the subtotal to its printed label instead. |
