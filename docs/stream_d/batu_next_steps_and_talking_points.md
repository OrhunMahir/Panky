# Batu: next steps and what you say in the presentation

> **Status (Fri 4 Dec, 13:30):** round-1 rule fixes are in decide v10/v11; B5, report skeleton and report PDF are done
> (`Panky_Report.pdf`, 5 pages). Updates now go in `docs/stream_d/README.md`, not WhatsApp. Numbers below refreshed
> to final `main` (PR #42, Kaggle public 0.960); the full Q&A is in `speaker_pack.md`.

## Next steps (in order, with the team plan's deadlines)

| When | What | Done when |
|---|---|---|
| now | Send the English message to Orhun/Julien (round-1 rule fixes, below in chat). Ask Orhun for the dev false-pay list (`make errors`) | they confirm A1 is in |
| now | Check Discord for Artificialy's answers (B1); paste them into `FINDINGS.md` "Open questions" | answers noted |
| Fri 17:00 | B5 to Julien (done, `docs/B5_finance_review.md`) | Julien has it |
| Fri 20:00 | Team call on the demo story: pick 3 invoices (one clean pay, one fraud with its reason, one injection blocked) | invoice ids chosen |
| Fri 22:00 | Deck v1: your 3 business slides (A, B, C in `docs/pitch_script_and_business_slides.md`); report skeleton in place (done) | slides in the shared deck |
| Sat 10:00 | Copy final numbers from `eval/runs.csv` into the report and the slides (commit hash next to each) | no TODO left except demo link |
| Sat 12:00 | `technical_report.md` final + `Panky_Report.pdf` (≤ 6 pages) in the repo root; you own this | PDF committed by you or Orhun |
| Sat 12:00–14:00 | Two timed rehearsals; learn the Q&A below | everyone can present every part |

## Your part of the pitch (about 40 seconds, if four of you split 2–3 minutes)

You open and close. The technical people do the middle (pipeline, demo).

**Opening (25 s):** "Every invoice a company pays has been read by a person. That costs about nine dollars and
eight days each, and it's where fraud gets in: three in four companies were hit by business email compromise last
year, and one fake invoice that gets paid costs a median of ninety thousand dollars. Elsinore's clerk left and
took the rulebook with them. We rebuilt it."

**Close (15 s):** "Nothing leaves the building: a Swiss model, open-source OCR, a local database, no closed API.
For a mid-size Swiss company that's well over a hundred thousand francs a year of clerk time, and one stopped fraud
pays for the system. Panky: Apertus reads, the rules decide, and every decision comes with its reason."

## Q&A: the questions you answer

| Likely question | Your answer (short) |
|---|---|
| How do you know the rules are right if the rulebook is gone? | We rebuilt them from 400 past decisions and the database. On correct fields they explain all 174 dev refusals with no wrong refusal. The clean check is Kaggle public, 0.960 on unseen invoices. |
| Does the LLM decide whether to pay? | No. Apertus reads every field; deterministic code makes the decision, so it is repeatable, auditable and can't be talked into paying by text on the invoice. |
| What about the false pays? | 0 on dev and holdout with the final code, but we tuned on them. On damaged copies it fails safe: 16 wrong refusals to 1 wrong payment. In production an uncertain invoice goes to a human. |
| Is it really on premise? | Yes. The only model call is Apertus behind one URL setting; OCR runs locally with bundled open models (tested with the network off); the database is a local file. No closed API in the code: we grepped for it. |
| Which models did you use? | Runtime: Apertus v1.5 and open OCR models only. Development: Claude models as coding assistants, never at runtime and never to label data. |
| What's the business value? | Manual AP is about USD 9.84 per invoice (Ardent 2025), the best automated teams are 79% cheaper, and billing fraud has a median loss of USD 90,000 (ACFE 2026). Say clearly that Ardent and AFP are US data and the 79% is a benchmark, not our measurement. |
| Why not just use the QR code? | Only some invoices carry one (235 of 400), and Kaggle requires Apertus to produce every answer. The QR is evidence Apertus reads and code cross-checks; a QR that disagrees with the printed page is itself a reason not to pay. |
| What would you do with another week? | Build the HOLD queue (analysed: 16% of dev to a human, no good invoice among them), better reading on unseen layouts, a fine-tuned 8B on the 400 train invoices, and tampering detection from the image. |

Don't claim: a number not in `eval/runs.csv`; that the rules are "complete"; that it's production-ready.
