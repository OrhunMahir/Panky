# B8: Loop round 3, final candidate PR #42 (main f992b70)

> **Update (Fri 4 Dec, 19:00):** recommendation 3 is superseded by [`B9_risk_report.md`](B9_risk_report.md). The relaxed
> number rule proposed here as final #2 is Julien's hedge A (3da2728), already measured: Kaggle public 0.907 vs 0.947.
> The 4.5% empty numbers on test are close to the holdout's own 4.0%. Recommended final #2: `final_test_526d15f.csv`.

Dev only. No holdout tuning, no single test invoice looked at (rule 6c(iii)). The test numbers below are
aggregates over the whole submitted CSV, used only to spot distribution shifts.

## 1. Verdict

- **Decisions on dev: 300/300 right** (commit 8a03719, 70B route: 0 FP, 0 FR, dev score 0.9982 in eval/runs.csv).
  There are no wrong decisions left to analyse.
- **Field errors on dev: 11** (eval/dev_errors_8a03719_70b.txt), against 29 for the previous final (fd9a625).
- Ulaş has already root-caused all 11 in docs/FAILING_INVOICES.md, so this round does not repeat that work.
  It rates his fixes for risk instead (section 2).
- **Recommendation: freeze extraction and rules.** The dev-to-public gap is growing (section 3). Another dev
  tuning round is more likely to cost points on unseen invoices than to gain them.

## 2. The remaining 11 field errors, by cause

| Cause (Ulaş) | Fields | Invoices | Proposed fix | Generality | Risk on unseen invoices |
|---|---|---|---|---|---|
| Tilted page, OCR lines mixed | 7 (dates, number) | 78c1, 7abad, c435, 1a67, 36eb | Straighten boxes by median slope in `lines_from_boxes` | General geometry, no data-specific constant | Low |
| Dates confused with payment terms | 5 (overlaps with tilt) | 1a67, 78c1, 7abad, c435 | Post-check: due_on = issued_on + printed terms | Fit on the same dev cases | Medium |
| Subtotal on mixed-rate "VAT x% on N" lines | 3 | 3c79, 9dda, c73c | Subtotal = sum of the printed VAT bases | General accounting identity | Low |
| City as printed after the postcode | 2 | 50cf (Ecublens VD), aa17 (Urdofr) | Take the city token as printed, keep canton suffix and typos | Narrow, 2 cases | Low to medium |

Estimated dev flips: 10 of 11 fields per eval/try_fixes.py, with 0 broken. Caveat: measured on the same dev
invoices the fixes were designed on, so the real gain on unseen invoices is smaller. Upper bound on score: the fields
are weight 1–2 out of a total per-invoice weight of about 30, so 10 fields over 300 invoices is about +0.002
extraction on dev. **Decisions do not change.**

Judgment: only the tilt straightening and the subtotal sum are worth merging, and only if they land before the
freeze with a full `make score` on dev. Skip the dates/terms and city patches. They buy about 0.001 and are the
pattern of fitting the last dev cases.

## 3. Reality check against #42 (compared with round 2 / reality_check.md)

| Item | Status at f992b70 | Judgment |
|---|---|---|
| Hardcoded doc ids or vendor names in src/ | None found (grep of decide.py, extract.py, ocr.py) | OK |
| `usual_ibans` rule (flagged as hand-fit last round) | Removed | Fixed |
| New constants: CUSTOMER_UID, VAT_BAND 1.0811, VAT_RATES (0.081, 0.026, 0.038) | The customer UID is ours, and the rates are the legal Swiss VAT rates | OK, not fit to data |
| New invoice-label vocabulary (Re.-Nr., Faktura, Beleg-Nr.) and column lookup | General DE/FR/IT vocabulary | OK |
| Invoice number written only if its shape is dddd/dddd, dddd-dddd or ddddd | Shape set learnt from the dataset's generator | **Main new risk, see below** |
| OCR second reading (MARGIN = 0.05) | One threshold, general | OK |
| Dev-to-public gap | Dev 0.975 → 0.998 (+0.023), public 0.947 → 0.960 (+0.013). Gap 0.028 → 0.038 | Mild dev-overfit signal |

### The number-shape risk

On test (final_test_ocr2.csv, all 200 rows, aggregate only) `number` is null on 4.5% of invoices. On dev it is
1.3% in the truth and 1.7% in our predictions. The other fields match dev closely:

| Aggregate | Test prediction | Dev truth | Dev prediction |
|---|---|---|---|
| not_pay share | 55% | 58% | about 58% |
| number null | **4.5%** | 1.3% | 1.7% |
| uid null | 7.5% | 7.3% | n/a |
| iban null | 3.5% | 3.3% | n/a |
| total null | 2.0% | 4.7% | n/a |

A null number triggers `missing:number` → not_pay. If test has number formats outside the three shapes, the
gate drops them and refuses a payable invoice. That is up to about 6 extra false refusals on test, roughly
0.02–0.03 on balanced accuracy in the worst case. It is not proven: test may simply have more invoices with a
truly missing number. The not_pay share (55% vs 58%) does not show a refusal surge, which argues against a
big effect.

Safer variant: keep the shape gate for writing the number, but do not refuse on `missing:number` when Apertus
did read a non-empty number that only failed the shape check. That costs the extraction match on those rows
(they are wrong either way) and removes the refusal risk.

## 4. Recommendations

1. **Freeze now.** No more dev-driven rule or prompt changes.
2. **Final #1 = PR #42** (final_test_ocr2.csv, public 0.95990).
3. **Final #2 should differ on the risky axis, not be a near copy.** Best option: #42 with the number-shape
   refusal relaxed (section 3), if it can be produced and scored in time. Fallback: the previous final
   final_test_526d15f.csv (public 0.94729). It differs from #42 in 2 decisions and 6 extractions, so it is a
   genuine hedge.
4. **Report:** state that the holdout was seen during tuning, so dev 0.998 and holdout 0.995 are optimistic,
   and the Kaggle public score (0.960) is the honest estimate. Expect private around 0.93–0.96.

Sources: eval/runs.csv, eval/dev_errors_8a03719_70b.txt, eval/dev_errors_fd9a625_70b.txt,
docs/FAILING_INVOICES.md, eval/try_fixes.py, submissions/MANIFEST.md, src/panky/decide.py at f992b70.
