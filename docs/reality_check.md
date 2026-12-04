# Reality check: are we overfitting?

> **Update (Fri 4 Dec, 18:10):** the final file (PR #42) scores **Kaggle public 0.960**, at the top of the range below;
> dev 0.998 / holdout 0.995 with 0 wrong decisions (both tuning sets, so optimistic). The analysis below was done at
> `8abee64` and its numbers are kept as written.
> The second-pick proposal in section 5 (simplest `decide()`) was not built; the recommended second pick is now
> `final_test_526d15f.csv` (`docs/stream_d/B9_risk_report.md`).

> **Update (Fri 4 Dec, 13:35):** Flag 1 is done: decide v11 (PR #26) removed the usual-IBAN batch rule; removing it
> changes 0 of 1,000 real decisions. Final numbers: `main` 9b22ad8, dev 0.975 / holdout 0.977, Kaggle public 0.94656.

Owner: Batu (Stream D). Fri 4 Dec 2026, code at `origin/main` `8abee64`, read-only (no `src/` change).
Data: true fields of the 400 train invoices, the committed OCR text of all 600 invoices (`cache/ocr/`),
`eval/labels.csv` (language, format), `eval/dev_predictions_9a877a0_70b.csv`. No test labels exist, no test invoice was answered by hand.

## Verdict

**The decision rules are not overfit. The risk sits in three other places:**
1. the **holdout is contaminated** (looked at while tuning), so 0.977 is optimistic,
2. **reading-side heuristics** that were written against the dev error list (`checked()`, `printed_vat_wrong()`),
3. **the test set has far more vendors we have never seen** than the holdout had (40% vs 23% of invoices).

The only clean test-like number is **Kaggle public 0.947** (~100 invoices, 1 decision ≈ 0.01). **Realistic
private range: 0.93 to 0.96.** Planning for 0.977 would be planning for a contaminated number.

## 1. Rule specificity: every rule fires broadly

`decide_all()` from `main` on the **true** fields + OCR text:

| Rule | dev not_pay hits | dev pay hits | distinct vendors (dev) | sole reason (dev) | holdout not_pay hits | holdout pay hits |
|---|---|---|---|---|---|---|
| unknown_vendor | 65 | 0 | 52 | 36 | 22 | 0 |
| blacklist (UID, IBAN or name) | 29 | 0 | 26 | 0 | 8 | 0 |
| already_paid | 27 | 0 | 26 | 26 | 4 | 0 |
| missing:uid | 22 | 0 | 22 | 21 | 7 | 0 |
| missing:total | 14 | 0 | 12 | 14 | 0 | 0 |
| vat_implausible:printed_vat | 11 | 0 | 10 | 8 | 6 | 0 |
| missing:iban | 10 | 0 | 10 | 10 | 10 | 0 |
| iban_checksum | 9 | 0 | 8 | 1 | 1 | 0 |
| vat_implausible (band) | 8 | 0 | 7 | 8 | 4 | 0 |
| iban_differs_from_records | 8 | 0 | 7 | 7 | 2 | 0 |
| iban_differs_from_records:usual | 7 | 0 | 6 | **0** | 0 | 0 |
| missing:number | 4 | 0 | 4 | 4 | 4 | 0 |
| **Result** | dev: 0 FP, 0 FR, BA 1.0 | | | | holdout: 0 FP, 0 FR, BA 1.0 | |

- No rule fires on ≤ 2 invoices or a single vendor; no rule contains an invoice id, vendor name, amount or date.
  The constants are domain facts (Swiss VAT 8.1 / 2.6 / 3.8%, Elsinore's own UID) or check digits.
- The DB rules (vendor, blacklist, paid, IBAN on file) catch **107 of 174 dev refusals (61%)** and are structurally general:
  they read the company's records, not patterns of the train set. These transfer to test.
- **Flag 1: `iban_differs_from_records:usual`** (batch vote on the usual IBAN) is **never the sole reason** on dev or
  holdout. It adds false-refusal risk on test and no measured benefit. Candidate to drop (measure on dev predictions first).
- **Flag 2: `printed_vat_wrong()`** has the most hand-written special cases (line-item detection, mixed-rate exception,
  > 60 candidates, 2–3 amount combinations). Clean on holdout true fields (6 hits, 0 pay) and its field-free part fires at a
  similar rate on test (1.0%) as on dev (1.3%), but it interacts with misread subtotals: 3 of the 5 dev decision errors (B7, cause D).
- **Flag 3: `INVOICE_NUMBER` shapes** (`dddd/dddd`, `dddd-dddd`, `ddddd`) were fit on dev (296/296). They hold on the holdout
  (96/96), and on test no new shape appears after an invoice-number label (non-matching tokens are dates and amounts).
  Low risk, but a new shape would null the number → `missing:number` → refusal.

Note: the holdout result of 1.0 is weak evidence, because the holdout was seen during tuning.

## 2. Leave-group-out: are errors concentrated on unfamiliar vendors?

Our rules have no fitted parameters, so a classic leave-vendor-out re-derivation changes nothing. The meaningful
version is on the reading side: dev invoices of the final candidate, grouped by how many *other* train invoices
share the vendor.

| Vendor seen in train | dev invoices | with any field error | decision errors |
|---|---|---|---|
| never (0 others) | 78 | 11 (14%) | 2 |
| 1–2 others | 84 | 4 (5%) | 1 |
| 3+ others | 138 | 18 (13%) | 2 |

No strong concentration on unfamiliar vendors, which is reassuring. But several reading fixes are
template-specific (e.g. the Telecom Bianchi letter-spaced header in B7), and those don't help on new templates.

## 3. Distribution shift: dev vs holdout vs test

| | dev (300) | holdout (100) | test (200) |
|---|---|---|---|
| Photo / scan / digital | 42 / 47 / 11% | 35 / 57 / 8% | 44 / 47 / 9% |
| DE / EN / FR / IT | 22 / 40 / 15 / 22% | 25 / 34 / 19 / 22% | 27 / 39 / 17 / 18% |
| Printed UID is a known vendor | 70% | 70% | 73% |
| Printed UID unknown to `vendors` | 22% | 22% | 20% |
| No UID on the page | 7% | 8% | 8% |
| QR-bill on the page | 62% | 48% | 54% |
| **UID never seen in the reference set** | – | **23%** (not in dev) | **40%** (not in train) |
| of which in `vendors` (new template, must read well) | – | 9 | 50 |

- Format, language and decision-relevant mix are stable: the share of unknown-vendor invoices is ~20% everywhere,
  so the pay/not_pay base rate on test should be close to train (58% not_pay).
- **The real shift is vendor novelty.** 40% of test invoices come from vendors that appear in no train invoice
  (holdout: 23% unseen in dev). 50 of those 75 are in the vendor master, so they must be **paid**, and paying them
  depends only on reading new layouts correctly. This is where false refusals will come from.

## 4. What the numbers mean

- Dev 0.975 and holdout 0.977 are both tuning sets now. Kaggle public 0.947 is the honest number, with noise of about
  ±0.02 on ~100 invoices. Private is the other ~100, with the same vendor novelty: expect **0.93 to 0.96**.
- The 0.03 gap between dev and public is consistent with mild overfitting of the reading heuristics plus noise. It is
  not a sign that the rules are wrong.

## 5. De-risking actions

1. **Freeze tuning on dev and stop reading the public LB as signal.** A change that moves public by ≤ 0.02 is noise.
   Keep a change only if it improves dev *and* is a general rule (no template- or vendor-specific branch).
2. **Final #2 should differ from final #1 on the risky axis**, not be a near copy. Proposal: #1 = the final candidate;
   #2 = the same reading with the simplest `decide()`: the DB rules + missing fields + check digits + VAT band, **without**
   `usual_ibans` and with the field-dependent part of `printed_vat_wrong()` off. If both score within noise on dev, #2 is
   the safer bet on unseen templates. Check that #2's dev decision score is within 0.01 of #1 before picking it.
3. **Prefer general reading fixes over template fixes** for the last hours: B7 Fix 1 (subtotal anchored to its label)
   and the total-label check are layout-independent; the garbled-header re-read is template-driven and should be
   measured on all dev invoices, not only the Telecom Bianchi ones.
4. **In the report and pitch, quote public 0.947 next to dev/holdout and say the holdout was used during tuning.** The
   jury weighs the evaluation procedure; being upfront about contamination reads as rigour, hiding it reads as overfit.
