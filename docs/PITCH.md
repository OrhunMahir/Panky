# Pitch skeleton (max 10 slides): the team finishes it together

Draft by Batu, based on `technical_report.md`, `docs/BUSINESS_VALUE.md` and `docs/B6_unexplained_not_pay.md`.
Every number comes from `eval/runs.csv` with its commit.
Current numbers: final `main` (PR #42, OCR second reading + due-date question; PR #44 keeps the same test file): dev 0.998 / holdout 0.995, 0 wrong decisions on both, 70B + 8B fallback, **Kaggle public 0.960** (0.95990; earlier v1 0.796, v2 0.890, v9–v11 0.947). Final A/B: 70B + 8B fallback beats 8B (dev 0.971 vs 0.960, holdout 0.977 vs 0.971; 95c21b8). Do not quote `check_labels` (Kaggle 0.918 on vs 0.936 off).

## Slides

| # | Title | 2–3 bullets | Number / demo on the slide | Who [team decides] |
|---|---|---|---|---|
| 1 | **Panky: to pay, or not to pay** | Every invoice a company pays was read by a person first. · Apertus reads, code decides, and every decision comes with its reason. | Team names, Apertus + Artificialy logos | |
| 2 | **The problem costs money twice** | Reading costs time: about CHF 9 and 9 minutes per invoice by hand. · Fraud gets in at the same step: "our bank details have changed". | **USD 90,000** median loss per billing fraud, found after **12 months** (ACFE 2026); 3 in 4 firms hit by BEC (AFP 2026); Swiss CEO-fraud reports **+35%** (NCSC 2025) | |
| 3 | **The clerk left and took the rulebook** | 600 invoices: DE/FR/IT/EN, clean PDFs, scans, phone photos; 90% have no text layer. · We have 400 past decisions and a partial database. | Three example invoices side by side (clean PDF, B/W scan, blurry photo) | |
| 4 | **How Panky works** | Open-source OCR and the Swiss QR-bill are evidence; Apertus v1.5 fills every field. · Code checks: check digits, sums, the vendor master. · A failed check makes Apertus read again; it never guesses. | Pipeline diagram from REPORT §2 | |
| 5 | **Demo** | One clean invoice → pay. · One fraud → not_pay, "IBAN differs from the one on file". · One hidden instruction → not_pay, flagged as an injection attempt. | **Live demo or video** (U1 app): fields on the right, reason in one line | |
| 6 | **The clerk's handbook, rebuilt from 400 decisions** | Unknown supplier · missing field · blacklist · already paid · IBAN ≠ file · bad check digit · amounts don't add up. · Not a reason: a typo in the supplier's name. | On correct fields the rules explain **174 of 174** dev refusals with **0** wrong refusals (decide v11) | |
| 7 | **How we know it works** | Tuned on 300 invoices, confirmed on 100 we never tuned on. · Every change logged with commit and model. · Kaggle public: 0.796 → 0.890 → 0.947 → **0.960**. | Score chart: **0.24** (Apertus alone) → 0.837 (v1) → 0.931 (VAT signal) → 0.975 (decide v11) → **0.998** dev / **0.995** holdout (final); say the holdout was used while tuning, so Kaggle 0.960 is the honest number. What didn't help: duplicate tolerance, `check_labels` (0.918 vs 0.936), hedge A (0.907) | |
| 8 | **Safe by design** | Apertus only reads; code decides, so invoice text can't order a payment. · QR parsed strictly; injection text is a fraud signal; CSV formulas neutralised. · Runs on premise or air-gapped, no closed API. | Red-team set of **28** tampered invoices: **27 of 28 decided right** on the final code; all 24 attacks refused, one control misread. Damaged copies: fails safe (16 refusals to 1 pay) | |
| 9 | **What it's worth** | 20,000 invoices a year (assumption on the slide). · A human reads 1 invoice in 14. | **CHF 130,000–148,000** and 2,150–2,450 clerk hours a year; **58 of 58** bad holdout invoices stopped with a reason, 0 of 42 good ones held | |
| 10 | **Panky** | Apertus reads, the rules decide, and every decision comes with its reason. · Next: HOLD for a human when unsure (analysed: 16.3% of dev, no good invoice among them). · Next: onboarding flow for new suppliers. | Repo link, QR code to the repo | |

## 7-minute version (all 10 slides)

| Slide | Time | Notes |
|---|---|---|
| 1 Title | 0:15 | One sentence, no numbers |
| 2 Problem | 0:40 | Pause after "ninety thousand dollars" |
| 3 Data | 0:30 | Show the photo, not the clean PDF |
| 4 Pipeline | 0:50 | "Apertus extracts every field" (Kaggle rule 6a(i)) |
| 5 Demo | 1:45 | Three invoices; point at the reason line each time |
| 6 Handbook | 0:40 | Say the rules in clerk language |
| 7 Evaluation | 0:50 | Dev vs holdout gap is small; name one negative result |
| 8 Security | 0:35 | Injection test result |
| 9 Value | 0:25 | Assumptions are written on the slide |
| 10 Close | 0:10 | The one-line close |
| | **7:00** | |

## 5-minute version (8 slides: drop 3, merge 6 into 7)

| Slide | Time | Notes |
|---|---|---|
| 1 Title | 0:10 | |
| 2 Problem | 0:30 | Mention the clerk who left here (replaces slide 3) |
| 4 Pipeline | 0:40 | |
| 5 Demo | 1:30 | Clean pay + fraud caught; injection only if time allows |
| 7 Evaluation (+ one line of handbook) | 0:50 | "Seven rules a finance person recognises; tuned on 300, confirmed on 100" |
| 8 Security | 0:30 | |
| 9 Value | 0:25 | |
| 10 Close | 0:10 | |
| | **4:45** | 15 s buffer |

## Questions the jury will ask (short answers in `pitch/speaker_pack.md`)

- "What do you still get wrong?" 0 wrong decisions on dev and holdout now, but those sets were used while tuning; Kaggle public 0.960 is the
  honest number. 11 dev fields are still misread (mostly dates and subtotals on scans and photos), and damaged copies push the pipeline to refuse rather than pay. A HOLD queue is the next step: our analysis sends 16.3% of dev to a human, none of them a good invoice, and decides the rest at balanced accuracy 0.976.
- "Is that Apertus or regex?" Apertus extracts every field; QR, regex and the database only check.
- "Why not let Apertus decide?" An auditor needs "IBAN differs from file", not a model's feeling, and code can't
  be talked into paying.
- "8B or 70B?" Measured on the same pipeline: 70B with 8B fallback 0.971 dev / 0.977 holdout vs 8B 0.960 / 0.971 (95c21b8). The
  70B is slower, so the 8B steps in only when the 70B's answer is broken.
