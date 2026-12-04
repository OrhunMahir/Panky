# Business value: what Panky is worth to a mid-size Swiss company

Owner: Batu (Stream D, B3). Sources checked Fri 4 Dec 2026. Panky's own rates come from `eval/runs.csv`,
final `main` (PR #42, 8a03719; holdout, 100 invoices), Kaggle public 0.95990.

## Bottom line

For a Swiss company that receives **20,000 supplier invoices a year**, Panky frees about **2,150–2,450 clerk
hours, or CHF 130,000–148,000 a year**. It also checks every invoice against the vendor master, the blacklist,
the payment history, the IBAN and UID check digits and the VAT arithmetic before it is paid. On our holdout it
stopped **all 58 invoices the clerk refused**, each with a reason, and held back **none of the 42 good invoices**
(final `main`, PR #42). We still plan with a 2.4% false-refusal rate (an earlier candidate's), because 42 good
invoices are a small sample and damaged copies raise false refusals (16 of 100, report §4.4). A human sees about
1 invoice in 14 instead of all of them.

## Assumptions (state them on the slide)

| # | Assumption | Value | Why this value |
|---|---|---|---|
| A1 | Supplier invoices per year | 20,000 (about 80 per working day) | Typical for a firm with a few hundred employees. No public Swiss B2B volume exists; change it and the result scales linearly. |
| A2 | Manual handling time and cost per invoice | 9 minutes, CHF 9 (CHF 60/h full cost) | PostFinance Swiss full-cost example (2025). It lines up with Ardent's USD 9.84 per invoice. |
| A3 | Share of invoices that should not be paid | 5% | Conservative. In our data it is 58%, because the dataset is built for the challenge. Real AP exception rates are 18.4% on average (Ardent 2025), but most exceptions get paid after clarification. |
| A4 | Panky catch rate on bad invoices | 100% (58 / 58); we plan with it but expect less on real data | Holdout, final `main` (8a03719) |
| A5 | Panky false-refusal rate on good invoices | 2.4% planned; measured 0 / 42 on the final holdout | Conservative: 1 / 42 at candidate 9a877a0; 42 invoices are a small sample |
| A6 | Every invoice Panky refuses goes to a clerk | 9 minutes each | A refusal needs follow-up with the supplier anyway |
| A7 | Every invoice Panky pays still gets a quick human look | 1–2 minutes each | Approval click and spot check. Panky itself takes about 1 s per invoice on the gateway with the 70B (1.12 s in ADR 0001; 0.68 s with the 8B). |

## Calculation

| | Today (manual) | With Panky |
|---|---|---|
| Invoices a clerk reads in full | 20,000 | about 1,450 (1,000 bad invoices stopped + 450 good ones held by mistake) |
| Invoices approved after a quick look | 0 | about 18,550 |
| Clerk hours per year | 3,000 h | 530–840 h |
| Cost at CHF 60/h | CHF 180,000 | CHF 32,000–50,000 |
| **Freed per year** | | **2,150–2,450 h, CHF 130,000–148,000** |

Formula: hours = (refused × 9 min + paid × 1–2 min) / 60, with refused = 20,000 × (5% × 100% + 95% × 2.4%).

## With HOLD for human review (J8, analysis, not yet built)

Kaggle needs a binary answer; production does not. With a HOLD state, which we have analysed but not built yet, Panky would send the invoices it can't fully
clear to a clerk: on dev, **16.3%** would go to HOLD, **none of them a good invoice**, and the invoices it decides on its
own would reach a balanced accuracy of **0.976** (Julien, J8). The HOLD share on dev is high
because 58% of the dev invoices are refusals; on a real invoice mix with few bad invoices it would be much lower.
HOLD costs clerk minutes, not wrong payments, so it does not change the savings range above by much.

## Wrong-payment risk

- **Fewer bad invoices reach payment unchecked.** On the holdout Panky stopped all 58 invoices the clerk refused,
  **before payment and with a reason** (unknown supplier, IBAN differs from file, already paid, blacklisted, check
  digit wrong, amounts don't add up). 58 of 58 will not hold on real data, so every invoice Panky pays still gets
  the 1–2 minute spot check. The baseline is a tired clerk reading 80 invoices a day. No public figure says how many
  bad invoices clerks miss, so we do not claim a percentage reduction against it.
- **The checks target the patterns behind real losses.** "Our bank details have changed" is the usual fraud:
  fraudsters "primarily impersonate vendors or executives to request changes to payment instructions" (AFP 2026).
  Panky refuses an IBAN that differs from the vendor master and an invoice whose UID is not in it.
- **What one miss costs.** Billing schemes make up 21% of occupational fraud cases, with a median loss of
  **USD 90,000**, and a typical fraud runs **12 months** before detection (ACFE 2026). One prevented case is worth
  more than half a year of the time savings above.
- **The trend in Switzerland.** CEO-fraud reports to the federal cyber security office rose from **719 to 970** in
  2025 (+35%) (NCSC/BACS 2025). These are voluntary reports, so a floor, not a rate.
- **No new data risk.** Panky runs on premise with Apertus and open-source OCR. Invoices, with supplier bank
  details, never leave the company.

## Sources

| Number | Source |
|---|---|
| USD 9.84 per invoice, 8.2 days; Best-in-Class 79% cheaper; exception rate 18.4% | Ardent Partners, *State of ePayables 2025* (n = 204, US-centric): https://payablesplace.ardentpartners.com/2026/01/state-of-epayables-part-nine-ap-benchmarks-and-best-in-class-performance/ |
| CHF 9 and 9 minutes per received paper invoice (CHF 60/h) | PostFinance, worked example, 7 May 2025 (a vendor's example, not a survey): https://www.postfinance.ch/en/blog/business-blog/optimize-invoice-processes.html |
| 74% of organisations hit by BEC in 2025; vendor impersonation to change payment details | AFP, *2026 Payments Fraud and Control Survey* (n = 465, US): https://www.financialprofessionals.org/about/learn-more/press-releases/Details/over-75-percent-of-us-firms-experienced-payments-fraud-in-2025-while-ai-adoption-for-fraud-mitigation-lags |
| Billing schemes 21% of cases, median USD 90,000, 12 months to detection | ACFE, *Occupational Fraud 2026: A Report to the Nations* (2,402 cases): https://mn.gov/mmb-stat/documents/internal-control/fraud-awareness-week/2026-ACFE-report-to-the-nations.pdf |
| Swiss CEO-fraud reports 719 → 970 (2025) | NCSC/BACS annual review 2025: https://www.bacs.admin.ch/en/25w52-en |

Caveats: USD figures are not converted to CHF. Ardent's 79% is a benchmark for the best AP teams, not a Panky
measurement; we use our own holdout rates instead. Panky's rates come from 100 synthetic invoices, so treat them
as a direction, not a guarantee.

## Slide version (three lines)

1. **CHF 180,000 → about CHF 40,000 a year** in clerk time for 20,000 invoices (assumptions on the slide).
2. **58 of 58 bad holdout invoices stopped before payment, each with a reason**; a human reads 1 invoice in 14.
3. **USD 90,000** median loss per billing fraud: one stop pays for the system. *(ACFE 2026)*
