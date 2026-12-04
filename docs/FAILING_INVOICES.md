# The invoices we still get wrong, and how to fix them

Dev split, code of `ff35e5a`, Fri 4 Dec 2026. **All 300 pay / not_pay decisions are right.** 11 fields on 10 invoices
are wrong, and all 10 are scans or photos. There are four causes:

| # | Cause | Wrong fields | Fix | Where |
|---|---|---|---|---|
| 1 | Tilted page: values land next to the wrong label | 7 | Straighten the rows before grouping them | `src/panky/ocr.py` |
| 2 | Dates that do not fit the payment terms | 5 (4 also cause 1) | Invoice date + days = due date | `src/panky/extract.py` |
| 3 | Subtotal is the VAT amount, or the net of one VAT rate only | 3 (2 also cause 1) | Add up the net amounts of all rates | `src/panky/extract.py` |
| 4 | City shortened, or its typo corrected | 2 | Take the city as printed after the postcode | `src/panky/extract.py` |

Fixes 2, 3 and 4 were tried on the saved answers of all 300 dev invoices. Together they **repair 10 of the 11 fields and
break none**. The last one, an invoice number, needs fix 1. Run it yourself, without model calls:

```
uv run --env-file .env python -m panky.run --split train --out train_submission.csv
uv run python eval/try_fixes.py logs/train_submission_detail.jsonl
```

The rules were written while looking at these invoices, so "breaks none" is measured on the same data. Confirm on the
holdout, as a total only, before merging.

## Fix 1: straighten the rows (do this first)

`lines_from_boxes` puts words in one row when their heights overlap. On a page tilted by 2 to 3 degrees, the right end of
a row is as high as the next row on the left, so every value moves to a neighbouring label. Apertus then reads a wrong text
correctly. `doc-78c1088ab234`:

```
now:         CONSEGNATO IL   05.10.25   SCADENZA   17.10.25      <- 17.10.25 is the invoice date
straightened: CODICE CLIENTE   80.613     DATA       17.10.25
              CONSEGNATO IL   05.10.25   SCADENZA   27.10.25
```

Take the tilt out of the boxes before they are grouped:

```python
def straightened(boxes, width):
    """The boxes as if the page lay straight, by the median slope of its longer lines."""
    slopes = [(b[1][1] - b[0][1]) / (b[1][0] - b[0][0]) for b in boxes if b[1][0] - b[0][0] > 0.08 * width]
    slope = np.median(slopes) if slopes else 0
    return [[(x, y - slope * x) for x, y in box] for box in boxes]
```

Before merging, know that:

- It was only tried on the text of the 6 tilted invoices, not with new Apertus answers. The label and value rows came out
  right on all 6.
- The QR slip on page 2 of `doc-78c1088ab234` came out worse: a photo is not tilted equally everywhere. Use the slope of the
  lines nearby, or straighten only above about 1 degree.
- The text of tilted pages changes, so Apertus has to read them again, and the new answers belong in `cache/llm/`. 31 of the
  300 first pages are tilted by more than 2 degrees.

## Fixes 2 to 4: checks after reading

The code is in [`eval/try_fixes.py`](../eval/try_fixes.py), as `dates`, `subtotal` and `city`.

- **Dates:** if invoice date + payment days is not the due date, take the printed dates for which it is.
- **Subtotal:** every `VAT 2.6% on 13'288.95` line names a net amount. If these amounts plus their VAT give the total, their sum
  is the subtotal. `rate_bases` in `extract.py` only knows the table form (`8.1 %  3'645.-  295.25`), so it misses these lines.
- **City:** compare with the word after the postcode. Only add a canton (`Ecublens VD`) or restore the printed letter order
  (`Urdofr`), because the OCR also misreads cities (`Locamo` for Locarno).

On `doc-3c7920f2fa82` and `doc-9dda9d507640`, `confirm_with_page` already offered Apertus the right subtotal, and it kept the wrong
one. Another question will not help there: either the sum decides, or the straightened text does.

## The invoices

| Invoice | Field | Correct | We read | Fix |
|---|---|---|---|---|
| [doc-36ebc6c52d7c](#doc-36ebc6c52d7c) | Invoice number | 0021/2025 | C74556 | 1 |
| [doc-78c1088ab234](#doc-78c1088ab234) | Invoice date | 2025-10-17 | 2025-10-05 | 1, 2 |
| | Due date | 2025-10-27 | 2025-10-17 | 1, 2 |
| [doc-7abadb98b0d4](#doc-7abadb98b0d4) | Invoice date | 2026-03-17 | 2026-03-09 | 1, 2 |
| [doc-c4355fa09866](#doc-c4355fa09866) | Invoice date | 2024-09-17 | 2024-09-16 | 1, 2 |
| [doc-1a672882f85f](#doc-1a672882f85f) | Due date | 2026-03-27 | 2026-04-25 | 2 |
| [doc-9dda9d507640](#doc-9dda9d507640) | Subtotal | 18840.00 | 1526.04 | 1, 3 |
| [doc-c73c9b743a13](#doc-c73c9b743a13) | Subtotal | 49233.38 | 49017.38 | 1, 3 |
| [doc-3c7920f2fa82](#doc-3c7920f2fa82) | Subtotal | 13412.70 | 13288.95 | 3 |
| [doc-50cf520a84da](#doc-50cf520a84da) | City | Ecublens VD | Ecublens | 4 |
| [doc-aa17a1933033](#doc-aa17a1933033) | City | Urdofr | Urdorf | 4 |

### doc-36ebc6c52d7c
C74556 is the customer number, one column to the right.

![](failing_invoices/doc-36ebc6c52d7c.jpg)

### doc-78c1088ab234
We took the delivery date (Consegnato il) as the invoice date, and the invoice date as the due date.

![](failing_invoices/doc-78c1088ab234.jpg)

### doc-7abadb98b0d4
The delivery date was taken as the invoice date.

![](failing_invoices/doc-7abadb98b0d4.jpg)

### doc-c4355fa09866
The same vendor and the same mistake.

![](failing_invoices/doc-c4355fa09866.jpg)

### doc-1a672882f85f
The text was right. Apertus answered a date that is not on the page; 10.02.2026 + 45 days is the printed 27.03.2026.

![](failing_invoices/doc-1a672882f85f.jpg)

### doc-9dda9d507640
The VAT amount was taken as the subtotal.

![](failing_invoices/doc-9dda9d507640.jpg)

### doc-c73c9b743a13
Only the 2.6% part was taken. The subtotal itself is at the bottom of the page before.

![](failing_invoices/doc-c73c9b743a13.jpg)

### doc-3c7920f2fa82
Only the 2.6% part was taken.

![](failing_invoices/doc-3c7920f2fa82.jpg)

### doc-50cf520a84da
The canton belongs to the city.

![](failing_invoices/doc-50cf520a84da.jpg)

### doc-aa17a1933033
The typo is printed, and the task is to copy it as printed.

![](failing_invoices/doc-aa17a1933033.jpg)

## So that it does not come back

1. Give each fix a test made from the lines above: a tilted table, `VAT 2.6% on ...` with two rates, a delivery date next to an
   invoice date, `Ecublens VD`, `Urdofr`.
2. After every change to the OCR or the reading, run `make errors` and compare with the table above. A new row means the
   change broke something.
3. To see whole pages next to what we read, run `uv run python eval/failures.py train_submission.csv` and open
   `eval/cache/failures.html` (it only shows dev invoices).
