# Stream D (Batu): reports and updates for the team

Everything Batu's stream produces lives in the repo now. Read it here instead of WhatsApp. New findings go to the
top of the **Updates for the team** log below, with the date, who it is for, and what we ask.

## Index

| File | What it answers | Status |
|---|---|---|
| [`../../technical_report.md`](../../technical_report.md) | Technical report (source of `Panky_Report.pdf`, repo root); `docs/REPORT.md` points there | live, final `main` (PR #42) |
| [`../BUSINESS_VALUE.md`](../BUSINESS_VALUE.md) | What Panky is worth to a Swiss company (B3) | live |
| [`../CLERKS_HANDBOOK.md`](../CLERKS_HANDBOOK.md) | The rules a clerk uses, with reason codes and examples (B2) | live, decide v11 + #31 / #40 / #44 |
| [`../PITCH.md`](../PITCH.md) | 10-slide skeleton, 7- and 5-minute timing | live |
| [`speaker_pack.md`](speaker_pack.md) | Batu's speaking part, ten jury questions with answers, what not to say | refreshed to PR #42 |
| [`pitch_script_and_business_slides.md`](pitch_script_and_business_slides.md) | 2-minute spoken script and business slides A–C | refreshed to PR #42 |
| [`batu_next_steps_and_talking_points.md`](batu_next_steps_and_talking_points.md) | Batu's to-do list to Saturday and short Q&A | refreshed |
| [`../reality_check.md`](../reality_check.md) | Are we overfitting? Rule specificity, vendor novelty on test, expected private range | new, Fri 13:17 |
| [`../B7_reading_errors.md`](../B7_reading_errors.md) | Root causes of the 40 remaining dev field errors and the 5 wrong decisions | Fix 1 measured by Julien: lost |
| [`../B6_unexplained_not_pay.md`](../B6_unexplained_not_pay.md) | The not_pay invoices the old rules paid, and why | done, in decide v10 |
| [`../B5_finance_review.md`](../B5_finance_review.md) | Finance review of the refusals, worked VAT arithmetic | done |
| [`rd_reading_ideas.md`](rd_reading_ideas.md) | R&D: new reading ideas for unseen invoices (line-cited answers, layout coordinates, retrieved few-shot, vendor number shape), B7 case by case, measurement plan | new, Fri 20:00, nothing measured yet |
| [`B10_reading_ideas.md`](B10_reading_ideas.md) | How to read better in a way that holds on the private half: ranked ideas, OCR ceiling on damaged copies, the 16 false refusals | new, Fri 20:05 |
| [`web_research_reading.md`](web_research_reading.md) | Web research: ranked ideas to cut reading errors on unseen invoices (OCR model, disagreement re-read, QR fallback) | new, Fri 19:30, nothing measured yet |
| [`B11_vendor_shape_and_labels.md`](B11_vendor_shape_and_labels.md) | Tonight's plan, Batu: vendor number shape + forbidden labels in `decide.py`, measured offline | merged (PR #53), narrowed by #56/#61; re-measured Fri 23:10 |
| [`B9_risk_report.md`](B9_risk_report.md) | Risk report on the final: number-shape rule measured, the two final picks, risk register | new, Fri 19:00 |
| [`B8_round3.md`](B8_round3.md) | Loop round 3 on the final: freeze, number-shape risk, proposed second pick | Fri 18:15; second pick superseded by B9 |
| [`rule_review_round1.md`](rule_review_round1.md) | First rule review (16 rule gaps at `5c90244`) | superseded by v10/v11 |
| [`B6_license_audit.md`](B6_license_audit.md) | Licence and sovereignty audit of every dependency and model | done at `8962efa`, rechecked on b1c1b0d (Fri 19:00) |
| [`../TEAM_PLAN.md`](../TEAM_PLAN.md) §8 | Our 7 questions to Artificialy on Discord | answered Fri 14:51: Q2 "printed fields", rest "infer from data" |

## Updates for the team (newest first)

### Fri 4 Dec, 23:35 — the 10 clean-dev field errors fixed (for Julien, Orhun)
- Orhun's task 2. Three checks on the written answer only (`decide.corrected`), so no decision can move:
  dates must fit Apertus' payment terms (taken from the printed pair that does: delivery date read as invoice
  date, invented due date, tilted row), the net is the sum of the bases the "VAT x% on ..." lines name when that
  sum is printed and gives the total, and the city is written as printed after its postcode (canton, planted typo).
- Offline replay of `main` f3c6ffc's cached readings: **dev 0.9986 -> 1.0000** (10/10 fields), holdout 0.9950 ->
  0.9953, **0 decision changes on dev, holdout and test** (test: 6 fields change, aggregate only). Correct fields
  never changed (dev 300/300, holdout 100/100). Logged in `eval/runs.csv` (294961c).
- Honest note: the first holdout run broke one net (a tampered net printed at its label); the label guard follows
  the existing rule that a printed net is the answer even when it does not fit. Holdout seen twice.

### Fri 4 Dec, 23:10 — B11 after the merge (for Julien, Orhun; no action needed)
- PR #53 is in `main`, narrowed by #56 (vendor shape only at an invoice-number label) and #61 (rule 6a(i): an empty
  reading is never filled in). Re-measured on `main` e0e3809: the confused-number repairs (dev 362 -> 393 decisions)
  and the date rule still hold, no new wrong decision on correct fields. A missed number now refuses unless the
  second look (#54) reads it. Details: [`B11_vendor_shape_and_labels.md`](B11_vendor_shape_and_labels.md).

### Fri 4 Dec, 21:15 — B11, tonight's plan tasks in `decide.py` (for Julien, Orhun)
- **Vendor number shape:** a missed or wrong-shaped invoice number is replaced by the one number printed in the
  vendor's shape (from `paid_invoices`; 117/117 vendors have one shape). Postcodes never count; no new refusals.
- **Forbidden labels:** a number only after a customer/order/delivery-note label is not the invoice number; a date
  only after a delivery/order label is not the invoice date. A merged header row (two labels side by side) is
  skipped: without that guard 2 correct dev dates broke.
- Offline: no new wrong decision on dev or holdout; missed number dev 293 -> 300 decisions right, confused number
  362 -> 393 (hidden duplicates found). **Test file byte-identical** to the 0.95990 file (0 cache misses).
- **Julien:** review and merge into the combined run. **Whoever has the final dev detail log:** `make replay` it
  (commands in the doc). Details: [`B11_vendor_shape_and_labels.md`](B11_vendor_shape_and_labels.md).

### Fri 4 Dec, 20:05 — B10, reading ideas that hold on the private half (for Orhun and Julien)
- Dev is saturated: the final replays dev offline at 0.9986 with 0 wrong decisions. More dev tuning only widens the
  dev-to-public gap. Judge reading changes on clean dev (must not drop) plus damaged copies (must rise).
- Make the damaged copies look like test: real train and test pages are all portrait (0 quarter turns), so drop
  the 90°/270° turns from `degrade`. With them in, a quarter-turn guard lifts the OCR ceiling 0.924 → 0.985, but
  straightening alone is +0.004: most of that gain would not show on the private half.
- Of 16 false refusals on the copies, 8 had every needed value in the OCR text already (Apertus chose the wrong
  line), 5 are fixed by a straightened page, 3 need a better OCR. So the top lever is **re-read before refusing**,
  then two readings that must agree, then straightening.
- Asks: Orhun, run #1 and #2 of section 4 on your machine (the gateway is not reachable from Batu's side). Julien,
  the re-read hook sits next to `decide_all` in `run.py`.
- Full text and commands: [`B10_reading_ideas.md`](B10_reading_ideas.md).

### Fri 4 Dec, 20:00 — R&D on reading for unseen invoices (for Orhun, Julien)
- Dev is saturated; the gap to the top is unseen invoices (40% of test UIDs not in train). The common failure is
  Apertus taking the wrong line, not OCR missing the value.
- Top 3 (Apertus-only, not fit to dev cases): line-cited answers with a value-in-line and label check (LMDX),
  x/y coordinates in the OCR text, retrieved few-shot from train (SAIL). Cheapest: per-vendor number shape from
  `paid_invoices` (265/265 train numbers fit), replayable offline.
- Freeze and picks in B9 stand. Ideas 1–3 need gateway runs (Orhun's machine); plan in `rd_reading_ideas.md` §5.

### Fri 4 Dec, 19:30 — web research on reading (for Orhun, Julien)
- We run RapidOCR's default PP-OCRv6 *small*. PP-OCRv6 *medium* is a one-line change: +1.9 pt recognition and
  +2.1 pt detection on the vendor benchmark, more diacritics, about 2.5x CPU time. It is the most general candidate.
- Second: two different Apertus readings, re-read only where they disagree (arXiv 2606.24420). Skip logprob gating.
- Nothing measured yet. The picks in B9 stand; try these only if there is time for a dev run plus one holdout run
  before 14:30. Details: `web_research_reading.md`.

### Fri 4 Dec, 19:00 — B9, risk report on the final (for everyone; asks for Julien and Orhun)
- **The number-shape rule holds.** All 392 true invoice numbers in train have one of the three shapes (dev 296/296,
  holdout 96/96, and the shapes were learnt on dev only). All 8 train invoices with no number are not_pay. Test's
  4.5% empty numbers is close to the holdout's 4.0% (probability 0.41 at that rate), so it is not a signal.
- **B8's proposed second pick is withdrawn.** "Refuse a missing number only when Apertus read none" is hedge A
  (3da2728), already measured: dev 0.982, holdout 0.951 (4 false pays each), **Kaggle public 0.907 vs 0.947**.
- **Recommended final picks (team decides): #1 PR #42 (0.95990), #2 `final_test_526d15f.csv` (0.94729).** #2 hedges the OCR second reading,
  not the number rule (its 11 empty numbers include all 9 of #42's).
- One wrong decision on test costs about 0.005 of the final score (false refusal 0.0055, false pay 0.0045).
- Report §9 now gives the shape evidence; `Panky_Report.pdf` rebuilt.
- **Julien:** the comment above `INVOICE_NUMBER` in `decide.py` says an unshaped reading "never refuses an invoice on
  its own"; the no-label branch does refuse (`missing:number`). Comment only. Please also mark the two picks in
  `submissions/MANIFEST.md`.
- Full text and risk register (R1–R8): [`B9_risk_report.md`](B9_risk_report.md).

### Fri 4 Dec, 18:15 — B8, loop round 3 on the final (for everyone)
- Dev: 300/300 decisions right, 11 field errors left (already root-caused by Ulaş in `docs/FAILING_INVOICES.md`).
- **Freeze PR #42 as final #1.** Another dev round is more likely to cost than gain: dev rose +0.023, Kaggle public +0.013.
- **Main new risk: the invoice-number shape filter.** On our own test CSV (aggregate only) `number` is empty on
  4.5% of invoices, against 1.3% (dev truth) and 1.7% (dev predictions). An empty number refuses the invoice
  (`missing:number`). Not proven: the not_pay share (55% vs 58%) shows no surge.
- **Proposed #2:** #42 with that refusal relaxed (refuse on a missing number only when Apertus read none at all),
  if it can be produced and scored in time; fallback the previous final `final_test_526d15f.csv` (public 0.94729).
- Skip the date/terms and city patches (fit on the last dev cases, about +0.001). Tilt straightening and the
  subtotal sum are the only fixes worth merging, and only with a full `make score` before the freeze.
- Full text: [`B8_round3.md`](B8_round3.md).

### Fri 4 Dec, 18:10 — docs synced to the final (PR #42) and PR #44
- Final file (PR #42): **Kaggle public 0.95990**; dev 0.998, holdout 0.995, 0 wrong decisions on both. PR #44
  (kept number needs an invoice-number shape): dev 0.9986, holdout 0.995, test file byte-identical. Row 27 added
  to `technical_report.md`; `Panky_Report.pdf` rebuilt.
- PITCH, BUSINESS_VALUE, speaker pack, pitch script, next steps and the reality-check note now quote these numbers.
  Kaggle public 0.960 is the number to lead with; dev and holdout were used while tuning.
- Business value keeps the conservative 2.4% false-refusal planning rate (measured 0 of 42 on the final holdout,
  a small sample; damaged copies give 16 false refusals per 100). The savings range is unchanged.
- In the pitch, never say which test invoices count for the public or the private score (rule 6c(iii)).

### Fri 4 Dec, 15:15 — final report (from Julien, for Batu and everyone)
- The report now lives in `technical_report.md` (the template's file); `docs/REPORT.md` points there.
  `Panky_Report.pdf` rebuilt from it: 4 pages.
- Every [R] is filled: final commit `main` 132d120 (code 526d15f), dev 0.991 / holdout 0.990 (read once), rule 7d
  verified on a fresh clone, model ids and published weight revisions, red team 27/28 on the final code, closed-
  endpoint grep redone, negative results of Fri afternoon.
- Still open: the demo link (Ulaş) and the Kaggle public score of the final file and the private score (after the
  deadline). Rebuild the PDF after editing: markdown -> HTML -> headless Chrome print, as before.

### Fri 4 Dec, 14:51 — Artificialy answered on Discord (for everyone)
- Q2 (patched field): **report the printed fields**, i.e. what is visible, not the original underneath. This is our
  rule already: extract as printed; covered or unreadable → null (which refuses the invoice).
- Q1, Q3–Q7: "figure out the cases from data analysis". Our data-driven answers stand; they are in TEAM_PLAN §8
  and match decide v11. Nothing in the rules changes.
- **Ask (Orhun), check only:** `QR_NOTE` in `extract.py` tells Apertus to prefer the QR digits for IBAN, reference
  and amount unless the printed text clearly differs, and `on_page` counts the QR payload as page text. On a patched
  invoice that could return the QR value instead of the printed one. Look at the 3 train invoices whose QR amount
  differs from the answer; if their answer is the printed value and we return the QR value, the note should say
  "printed text wins". Do not change it without `make eval`.

### Fri 4 Dec, 13:35 — final numbers for the report (from Julien)
- Final = `main` 9b22ad8 = decide v11, 70B + 8B fallback: **dev 0.975, holdout 0.977**. Kaggle public **0.94656**, the
  same as v9/v10. v11's one test difference came from a branch written from a test page; #31 removes it.
- Red team re-checked on final `main`: 27/28, all 24 attacks caught, control rt-26 still misread.
- v11 removed the usual-IBAN batch rule (0 of 1,000 decisions change): reason code `iban_differs_from_records:usual`
  no longer exists. Handbook and report updated; the reality-check "Flag 1" is closed.
- v11's new number labels (Faktura, Beleg-Nr., Re.-Nr.) and the table-layout rule were fit on dev and are neutral on
  dev and holdout; the template-specific "number alone under a label" rule was dropped.
- Report and `Panky_Report.pdf` refreshed.
- **Open (Orhun), rule 7d:** the v11 file was built from Julien's LLM cache (3,580 answers, 14 MB); the 70B is not
  bit-deterministic. (a) commit that cache so `main` + cache reproduces the file, or (b) rerun on Orhun's machine,
  commit that cache and pick that file. Julien proposes (a).
- ~~**Open (team):** final picks proposed by Julien: #1 v11 (`submission_v11_70b.csv`), #2 v10; select both explicitly.~~
  Outdated: these picks predate #29 and #31.
- ~~**Open (Ulaş):** drop `iban_differs_from_records:usual` from the demo; no other reason code changed.~~ Done (56569aa).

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
| Orhun | Check `QR_NOTE` / `on_page` against Artificialy's Q2 answer (printed fields win) on the 3 QR-amount mismatches; `QR_NOTE` is unchanged on main | Fri 14:51 |
| Ulaş / all | Demo video link for the report header | open |
| Julien | Fix the `INVOICE_NUMBER` comment in `decide.py` (B9 R8); mark the two final picks in `submissions/MANIFEST.md` | Fri 19:00 |
| Batu | Kaggle private score into `technical_report.md` after the deadline; rebuild `Panky_Report.pdf` | after Sat 14:30 |

Closed since 13:35: rule 7d cache (committed, PR #34), final-run rows in `eval/runs.csv`, the total check (gross-total
question, PR #40), the demo reason code (56569aa). Final picks: see `submissions/MANIFEST.md`.
