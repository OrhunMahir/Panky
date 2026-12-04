# Stream D (Batu): reports and updates for the team

Everything Batu's stream produces lives in the repo now. Read it here instead of WhatsApp. New findings go to the
top of the **Updates for the team** log below, with the date, who it is for, and what we ask.

## Index

| File | What it answers | Status |
|---|---|---|
| [`../REPORT.md`](../REPORT.md) | Technical report (source of `Panky_Report.pdf`, 5 pages, repo root) | live, numbers at `8abee64` |
| [`../BUSINESS_VALUE.md`](../BUSINESS_VALUE.md) | What Panky is worth to a Swiss company (B3) | live |
| [`../CLERKS_HANDBOOK.md`](../CLERKS_HANDBOOK.md) | The rules a clerk uses, with reason codes and examples (B2) | live, decide v11 |
| [`../PITCH.md`](../PITCH.md) | 10-slide skeleton, 7- and 5-minute timing | live |
| [`speaker_pack.md`](speaker_pack.md) | Batu's speaking part, ten jury questions with answers, what not to say | refreshed to `8abee64` |
| [`pitch_script_and_business_slides.md`](pitch_script_and_business_slides.md) | 2-minute spoken script and business slides A–C | refreshed to `8abee64` |
| [`batu_next_steps_and_talking_points.md`](batu_next_steps_and_talking_points.md) | Batu's to-do list to Saturday and short Q&A | refreshed |
| [`../reality_check.md`](../reality_check.md) | Are we overfitting? Rule specificity, vendor novelty on test, expected private range | new, Fri 13:17 |
| [`../B7_reading_errors.md`](../B7_reading_errors.md) | Root causes of the 40 remaining dev field errors and the 5 wrong decisions | Fix 1 measured by Julien: lost |
| [`../B6_unexplained_not_pay.md`](../B6_unexplained_not_pay.md) | The not_pay invoices the old rules paid, and why | done, in decide v10 |
| [`../B5_finance_review.md`](../B5_finance_review.md) | Finance review of the refusals, worked VAT arithmetic | done |
| [`rule_review_round1.md`](rule_review_round1.md) | First rule review (16 rule gaps at `5c90244`) | superseded by v10/v11 |
| [`B6_license_audit.md`](B6_license_audit.md) | Licence and sovereignty audit of every dependency and model | done at `8962efa`, redo grep on final commit |
| [`../TEAM_PLAN.md`](../TEAM_PLAN.md) §8 | Our 7 questions to Artificialy on Discord | no answer yet |

## Updates for the team (newest first)

### Fri 4 Dec, 13:30 — reports moved into the repo
- For everyone: this folder replaces the WhatsApp messages. Ping "please review PR #N"; the details are here.

### Fri 4 Dec, 13:25 — reality check: holdout is optimistic, plan for 0.93–0.96 (for Orhun, Julien)
- The decision rules are not overfit: every rule fires on several invoices and vendors, none names an invoice,
  vendor, amount or date, and the database rules alone explain 61% of dev refusals.
- The risk is elsewhere: the holdout was looked at while tuning, some reading heuristics were written against the
  dev error list, and **40% of test invoices come from suppliers in no train invoice** (holdout: 23% unseen in dev).
- Kaggle public 0.947 is the honest number (one decision ≈ 0.01). Expected private: **0.93–0.96**.
- **Ask (Julien):** consider as the 2nd final pick a simpler `decide()` on the same readings: no usual-IBAN batch rule
  (never the sole reason for a refusal on dev or holdout), field-dependent part of `printed_vat_wrong()` off. Pick it
  only if its dev decision score is within 0.01 of the first pick. Proposal, not decided.
- **Ask (all):** freeze tuning on dev; a public-LB move of ≤ 0.02 is noise. Prefer layout-independent reading fixes.
- Full analysis: `docs/reality_check.md`. Report section 9 now says this openly.

### Fri 4 Dec, 13:15 — final numbers (from Julien's review of PR #24)
- Full run of `main` `8abee64` (70B + 8B fallback): dev 0.9743 (2 false pays, 3 false refusals), holdout 0.9750
  (0 / 1). PR #19 costs about 0.002 extraction and changes no decision.
- On test it makes exactly the same 200 decisions as the 0.947 upload. Report, pitch and speaker pack use these.
- **Open (Julien):** add rows 19 / 19h to `eval/runs.csv` with the decide v11 PR.

### Fri 4 Dec, 13:10 — B7: why the last dev errors happen (for Orhun, Julien)
- 4 of the 5 wrong dev decisions have one cause: Apertus takes the base of one VAT line as `subtotal` instead of the
  "total excl. VAT" line. The 5th: a total that is covered on the page, filled in from the net.
- 24 of the 40 field errors are dates; half are on one template whose letter-spaced header RapidOCR can't read.
- Julien measured Fix 1 (subtotal from its label) in two versions; **both lost** (label version fixed 1–2, broke
  7–9; re-ask fixed no false refusal). Do not ship it without measuring on real readings (`make replay`).
- Still untested from B7, both layout-independent: the total-label check (cause G, would fix the last dev false pay)
  and the dates-vs-payment-terms check (cause B/C, up to 13 fields, no decision change).
- Never "correct" the subtotal so the invoice adds up: that hides deliberate inconsistencies (now in REPORT 4.2).

### Fri 4 Dec, afternoon — model choice (for Julien)
- Compare models only on the same pipeline and rules. Measured on 95c21b8: 70B + 8B fallback 0.971 dev / 0.977
  holdout vs 8B 0.960 / 0.971. Final choice: 70B, 8B steps in only when the 70B's answer is broken.
- Don't quote `check_labels`: it hurt on Kaggle (0.918 with it vs 0.936 without). Recorded as dropped.

### Fri 4 Dec, 12:00–13:45 — rule findings (for Julien)
- On correct dev fields the old `decide()` left 16 false pays: 8 suppliers whose UID is not in `vendors` but who
  print a real vendor's IBAN (the IBAN fallback in the lookup), 7 VAT arithmetic, 1 net ≠ sum of VAT bases.
- Fixes: vendor lookup by UID only; printed-VAT-line check; net must equal the sum of the bases when bases + VAT
  give the total. All are in decide v10/v11: 174/174 dev refusals, 0 good invoices refused, on correct fields.
- Not signals: delivery dates outside the billing period (33 paid invoices show it), a 2% duplicate tolerance
  (refused 8 good invoices), approval thresholds.

## Open asks

| For | Ask | Since |
|---|---|---|
| Julien | Rows 19 / 19h (`8abee64`) in `eval/runs.csv` with the decide v11 PR | Fri 13:15 |
| Julien | Measure the simpler `decide()` on dev as a 2nd final pick (reality check) | Fri 13:25 |
| Orhun / Julien | Try the total-label check (B7 cause G) on real readings; keep only if the holdout doesn't drop | Fri 13:10 |
| Ulaş / all | Demo video link for the report header | open |
| Batu | Kaggle private score into REPORT after the deadline; rebuild `Panky_Report.pdf` | after Sat 14:30 |
