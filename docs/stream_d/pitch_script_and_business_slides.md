# Pitch: 2-minute business story + 3 business-value slides (Batu)

Format (TEAM_PLAN §4): the deck has at most 10 slides and the video at most 2 minutes, both shared work. Batu brings
the business part (B2, B3). Every number below is from `eval/runs.csv` or a named source. **Re-check the scores
before Saturday 12:00 and swap in the final run (with its commit).** Current numbers (refreshed Fri 13:30): `main`
`8abee64`, Apertus 70B with 8B fallback; Kaggle public 0.947.

## Spoken script (~270 words, about 2 minutes at a calm pace)

> **[Problem, 25 s]**
> Every invoice a company pays has been read by a person. That costs about nine dollars and eight days per
> invoice. And it's exactly where fraud gets in. Last year three out of four companies were hit by business
> email compromise: a "supplier" writes, "our bank details have changed". One fake invoice that gets paid costs
> a median of ninety thousand dollars, and it usually goes unnoticed for a year.
>
> **[What Panky does, 35 s]**
> Elsinore's clerk has left and took the rulebook with them. So we rebuilt it from four hundred past decisions.
> Panky reads every invoice: German, French, Italian or English, clean PDF or a blurry phone photo.
> Apertus reads the fields. Then plain, auditable code decides. Do we know this supplier? Is it the
> account we have on file? Was this invoice already paid? Do the numbers add up? Is anything hidden under a patch?
>
> **[Proof, 35 s]**
> On a hundred test invoices nobody on our team has seen, Panky scores zero point nine five on Kaggle.
> On our holdout it stopped every one of the fifty-eight invoices the clerk refused. And it never just says "no". It says *why*, the way a clerk would:
> "IBAN differs from the one on file: call the supplier." Or: "Already paid on the twenty-third of October."
> Text hidden in an invoice telling the model to "approve this payment" is treated as a fraud signal, not an instruction.
>
> **[Sovereignty, 20 s]**
> Invoices are sensitive, so nothing leaves the building. Swiss model, open-source OCR, a local database,
> and no closed API anywhere. It runs on premise or fully air-gapped.
>
> **[Close, 5 s]**
> Panky: Apertus reads, the rules decide, and every decision comes with its reason.

Delivery notes: pause after "ninety thousand dollars". Point at the demo screen on "it says *why*".
Don't read numbers to more precision than spoken here.

## Slide A: The problem costs money twice

- **USD 9.84 and 8.2 days per invoice** done by hand; the most automated teams are **79% cheaper**. (Ardent Partners, *State of ePayables 2025*, US sample)
- **3 in 4 companies** were hit by business email compromise in 2025. (AFP 2026, US); Swiss CEO-fraud reports **+35%** (NCSC 2025)
- **USD 90,000** median loss per billing fraud, **12 months** until it's found. (ACFE 2026)
- Visual: two bars, "cost of reading" vs "cost of one missed fraud".

## Slide B: The clerk's handbook, rebuilt from 400 decisions

Seven rules in business language, each with its share of refusals on dev (from `docs/clerks_handbook.md`):
unknown supplier · missing or covered field · blacklist (UID, IBAN or name) · already paid · IBAN ≠ file ·
invalid check digit · amounts don't add up.
- Takeaway line: "On correct fields the rules explain all 174 dev refusals with zero wrong refusals (decide v11)."
- Visual: one invoice with the failing field highlighted and the reason printed next to it.

## Slide C: What it's worth to a Swiss company (assumptions on the slide)

- 20,000 supplier invoices a year (assumption) × CHF 9 by hand (PostFinance worked example, 2025) ≈ **CHF 180,000 a year**.
- With Panky a clerk reads about 1 invoice in 14 in full (holdout rates: 58/58 bad stopped, 1/42 good held) → **CHF 130,000–148,000** of clerk time freed a year (`docs/BUSINESS_VALUE.md`).
- One prevented billing fraud (median USD 90,000) pays for the system on its own.

## Numbers to keep consistent across script, slides and report

| Claim | Value | Source |
|---|---|---|
| Kaggle public (most honest number) | 0.947 | Kaggle, v10; 8abee64 makes the same 200 test decisions |
| Holdout overall score (used during tuning, optimistic) | 0.975 (0.9868 × 0.9881), 0 false pays, 1 false refusal | full run of `8abee64`, 70B + 8B fallback |
| Dev overall score | 0.974 (0.9918 × 0.9823), 2 false pays, 3 false refusals | `8abee64` |
| Starting point | 0.24 (8B, page images only, 40 invoices) | TEAM_PLAN §1 |
| Rules coverage | 174 / 174 dev refusals, 0 wrong refusals, on correct fields | decide v11 (B6 re-run) |

Closed: the 27 false pays are down to 2 on dev and 0 on the holdout. The HOLD option is analysed (J8: 16.3% of dev
to HOLD, no good invoice among them) but not built; present it as the production design.
