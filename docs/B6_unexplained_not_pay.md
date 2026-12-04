# B6: the not_pay invoices we still pay (dev split)

Owner: Batu (Stream D). For: Julien (`decide.py`) and Orhun (extraction). Date: Fri 4 Dec 2026.

## Status update (Fri 4 Dec, 13:45): covered by decide v10

Julien's `decide.py` v10 (branch `decide-v2`, commit 1cf7d03) already contains both fixes:
vendor lookup by UID only, and a printed-VAT-lines check. Re-run of the same analysis with v10 on the true dev
fields and the OCR text: **0 false pays, 0 false refusals** on the 300 dev invoices.

| Invoices | v10 decision | v10 reason |
|---|---|---|
| The 8 unknown-UID invoices below | not_pay | `unknown_vendor` |
| doc-15407651d6ed (net ≠ sum of VAT bases) | not_pay | `vat_implausible:printed_vat` |
| doc-2dd0c8d16ed9, doc-dbf11c9a2639 (the other R2 hits) | not_pay | `vat_implausible` |

Nothing is left for `decide.py` from this review. What follows is the analysis as written against
`main` 68eb182 / d2c6519. It explains *why* these invoices are refused, which is what the report and the
pitch need.

## Method

- Dev split only: 300 train ids minus `eval/holdout_ids.txt`. The holdout was not opened.
- `decide()` as on `origin/main` (68eb182) and `orhun/decision-signals` (d2c6519, identical rules), run on the
  **true** fields from `train.csv`. That removes reading errors, so what is left is a gap in the rules.
  Result: **16 false pays, 0 false refusals**.
- 7 of the 16 are VAT arithmetic (a wrong VAT amount, or a VAT line that is printed but not added). The
  `vat:total_not_subtotal_plus_vat` signal on `orhun/decision-signals` catches these once Apertus reads the VAT
  lines correctly. That leaves **9 invoices whose arithmetic looks clean**. This matches the "about 9" in Orhun's
  pipeline run. The other ~8 of the 17 false pays at d2c6519 are reading errors. They are not covered here
  because the predictions file is not in the repo.
- Each of the 9 was read on its OCR text (`cache/ocr/`). Candidate signals were measured on all 300 dev invoices
  with the true labels.

## Result in one line

8 of the 9 are **suppliers whose UID is not in the vendor master**. `decide()` still pays them because it falls
back to the IBAN when the UID is unknown (`by_uid.get(uid) or by_iban.get(iban)`), and each of these invoices
prints the IBAN of a real vendor. The 9th invoice is clean except that its **printed net total is not the sum of
its own VAT bases**.

## The 9 invoices

| id | Supplier on the invoice | What's wrong | Proposed rule | How to detect it from the extracted fields |
|---|---|---|---|---|
| doc-5296d84c09d2 | Telecom Bianchi S.p.A. | UID CHE-130.689.112 is not in `vendors`. It fails its mod-11 check digit and is one digit away from vendor 22's CHE-130.686.112. The IBAN is vendor 22's. | R1: look up the vendor **by UID only**. An unknown UID means not_pay, even when the IBAN is known. Add the UID check digit. | `issuer.uid` not in `vendors.uid` (and `uid_valid` false) |
| doc-759e22b6e863 | Golay & Junod SA | UID CHE-009.170.930 is not in `vendors`. It fails its check digit and is one digit away from vendor 83's CHE-609.170.930. The IBAN is vendor 83's. | R1 | same |
| doc-940c17acffec | Transports Fortinbras SA | UID CHE-160.323.294 is not in `vendors`. It fails its check digit and is one digit away from vendor 25's CHE-160.320.294. The IBAN is vendor 25's. | R1 | same |
| doc-7912ce39053d | Tanner Systems AG | UID CHE-261.707.710 (valid check digit) is not in `vendors`. The IBAN belongs to vendor 34, whose UID is CHE-225.799.685. | R1 | `issuer.uid` not in `vendors.uid` |
| doc-8b01ac45002e | Brunner Repairs AG | UID CHE-735.930.877 (valid) is not in `vendors`. The IBAN belongs to vendor 112 "Brunner Repairs AG", UID CHE-795.122.289. **This is the "invoice period August, deliveries in September" invoice. The dates are not the signal (see below).** | R1 | same |
| doc-8d9d333985d5 | Telecom Bianchi S.p.A. | UID CHE-931.278.702 (valid) is not in `vendors`. The IBAN is vendor 22's. The same supplier name and IBAN appear with a different UID than on doc-5296d84c09d2. | R1 | same |
| doc-a83fdb3f1d26 | Klettgau Instandhaltung AG | UID CHE-154.242.131 (valid) is not in `vendors`. The IBAN belongs to vendor 8 (UID CHE-025.600.914). | R1 | same |
| doc-c1a73974fb2c | Seydoux Tax Advisory SA | UID CHE-382.899.840 (valid) is not in `vendors`. The IBAN belongs to vendor 79 "Seydoux Tax Advisory SA", UID CHE-567.996.230. | R1 | same |
| doc-15407651d6ed | Baselbiet Food Service AG | Known vendor with matching IBAN. Its VAT lines say 2.6% on 4,574.65 and 8.1% on 792.00, which sum to 5,366.65, but "Total before VAT" says **5,267.65**: 99.00 short, exactly one line ("Event service staff, 2 hr, 99.00"). The bases plus VAT give the total (5,549.74), so the printed net is the wrong number. The current VAT check accepts the invoice because it also tries the sum of the bases as the net. | R2: when the VAT bases and VAT amounts add up to the total exactly, the printed net must equal the sum of the bases. | `subtotal` != sum(`vat_lines[].base`) while sum(base) + sum(amount) == `total` (from `raw["vat_lines"]`, read by Apertus in `vat.read`) |

## The candidate rules, measured on dev (true fields)

| Rule | not_pay caught (of 174) | pay wrongly refused (of 126) | Note |
|---|---|---|---|
| **R1: UID not in `vendors` → not_pay; no IBAN fallback** | all 87 dev not_pay with an unknown UID, including **8 that are paid today** | **0** | Every one of the 126 dev pay invoices has a UID that is in `vendors`. 32 of the 87 also fail the UID check digit. Same finding as rule review round 1. |
| **R2: printed net != sum of VAT bases, while bases + VAT == total** | 3 (doc-15407651d6ed, doc-2dd0c8d16ed9, doc-dbf11c9a2639) | **0** of the 39 dev pay invoices where the VAT lines could be parsed from OCR text with a regex | Small sample. Orhun dropped a looser "bases != subtotal" rule because misread lines refused good invoices. The extra condition (bases + VAT must give the total to the cent) is meant to drop misreads: lines read wrong almost never add up. Measure with `make eval` before keeping. |
| ~~Delivery dates outside the billing period~~ | 28 | **33** | **Do not use.** The generator bills the previous month and dates deliveries just after it on most invoices, so this pattern is normal on paid invoices (33 of 40 dev pay invoices with a parsable period). |
| ~~Line items don't sum to the net (regex on OCR lines)~~ | 10 | 9 | Too noisy when parsed from OCR text with a regex. If wanted, it would need Apertus to copy the line totals. Not worth it for the cases left. |

## What to change (for Julien, `decide.py`)

1. **R1, about 10 lines:** `vendor = rec.by_uid.get(uid)`, without `or rec.by_iban.get(iban)`. If the IBAN is
   known but belongs to a different vendor_key, add the reason `iban_belongs_to_other_vendor`. That is the
   payment-redirection story for the demo. Add `uid_checksum` next to `iban_checksum`. On true dev fields this
   removes 8 of the 9 remaining false pays and refuses no paid invoice.
2. **R2, inside `vat.check`:** today the check passes if *either* the subtotal or the sum of the bases makes the
   total work. Change it so that when the sum of the bases makes the total work exactly, a different printed
   subtotal is the reason `vat:net_not_sum_of_bases`. Expected: +1 dev false pay fixed (Baselbiet). Measure on
   dev, confirm once on the holdout.
3. Expected ceiling after both, on true fields: **0 false pays, 0 false refusals on dev**. The remaining pipeline
   false pays are then reading errors only, Orhun's side.

## Caveats

- True fields are a ceiling. In the pipeline, R1 depends on `issuer.uid` being read right. The O4 checksum
  second reading already brings `issuer.uid` to 1.00 on dev (d0a5db1), so R1 should carry over almost fully.
- R2 depends on the VAT-lines question (`vat.read`). The 8B mistakes item lines for VAT lines (ADR 0001); the
  `LLM_ROUTE=vat` option sends that one question to the 70B.
