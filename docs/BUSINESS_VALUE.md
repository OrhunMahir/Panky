# Business value: what Panky is worth to a mid-size Swiss company

Owner: Batu (Stream D, B3). Sources checked Fri 4 Dec 2026. Panky's own rates come from `eval/runs.csv`,
commit d2c6519 (holdout, 100 invoices never tuned on). [R] = refresh with the final run.

## Bottom line

For a Swiss company that receives **20,000 supplier invoices a year**, Panky frees about **2,100–2,400 clerk
hours, or CHF 125,000–145,000 a year**. It also checks every invoice against the vendor master, the blacklist,
the payment history, the IBAN and UID check digits and the VAT arithmetic before it is paid. On our holdout it
stopped **86% of the invoices the clerk refused (50 of 58)**, each with a reason, and wrongly held back **5% of good
invoices (2 of 42)**. A human sees about 1 invoice in 11 instead of all of them.

## Assumptions (state them on the slide)

| # | Assumption | Value | Why this value |
|---|---|---|---|
| A1 | Supplier invoices per year | 20,000 (about 80 per working day) | Typical for a firm with a few hundred employees. No public Swiss B2B volume exists; change it and the result scales linearly. |
| A2 | Manual handling time and cost per invoice | 9 minutes, CHF 9 (CHF 60/h full cost) | PostFinance Swiss full-cost example (2025). It lines up with Ardent's USD 9.84 per invoice. |
| A3 | Share of invoices that should not be paid | 5% | Conservative. In our data it is 58%, because the dataset is built for the challenge. Real AP exception rates are 18.4% on average (Ardent 2025), but most exceptions get paid after clarification. |
| A4 | Panky catch rate on bad invoices | 86% (50 / 58) | Holdout, d2c6519 [R] |
| A5 | Panky false-refusal rate on good invoices | 4.8% (2 / 42) | Holdout, d2c6519 [R] |
| A6 | Every invoice Panky refuses goes to a clerk | 9 minutes each | A refusal needs follow-up with the supplier anyway |
| A7 | Every invoice Panky pays still gets a quick human look | 1–2 minutes each | Approval click and spot check. Panky itself takes about 0.7 s per invoice on the gateway (ADR 0001). |

## Calculation

| | Today (manual) | With Panky |
|---|---|---|
| Invoices a clerk reads in full | 20,000 | about 1,770 (862 bad invoices stopped + 905 good ones held by mistake) |
| Invoices approved after a quick look | 0 | about 18,230 |
| Clerk hours per year | 3,000 h | 570–870 h |
| Cost at CHF 60/h | CHF 180,000 | CHF 34,000–52,000 |
| **Freed per year** | | **2,100–2,400 h, CHF 125,000–145,000** |

Formula: hours = (refused × 9 min + paid × 1–2 min) / 60, with refused = 20,000 × (5% × 86% + 95% × 4.8%).

## Wrong-payment risk

- **Fewer bad invoices reach payment unchecked.** Of the 1,000 bad invoices a year under A3, Panky stops
  about **860 before payment, with a reason** (unknown supplier, IBAN differs from file, already paid, blacklisted,
  check digit wrong, amounts don't add up). The remaining ~140 go through the 1–2 minute spot check. A tired clerk
  who reads 80 invoices a day is the baseline; there is no public figure for how many bad invoices clerks miss, so
  we do not claim a percentage reduction against it.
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
2. **86% of bad invoices stopped before payment, each with a reason**; a human reads 1 invoice in 11.
3. **USD 90,000** median loss per billing fraud: one stop pays for the system. *(ACFE 2026)*
