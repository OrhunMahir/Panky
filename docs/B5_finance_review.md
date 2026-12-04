# B5 — Finance review of refused invoices (dev split)

Owner: Batu (Stream D). For: Julien (J3 rules, J4 unexplained cases). Date: Fri 4 Dec 2026.

**Method.** Dev split only (300 train ids minus `eval/holdout_ids.txt`; the holdout was not looked at).
Each dev `not_pay` invoice was cross-checked against `data/elsinore.sqlite` using the ground-truth fields
in `train.csv`; 30 were selected to cover every refusal type, and the 13 cases that need the page itself
(arithmetic, hidden fields) were opened and read by eye. Numbers below are on **true** fields, so they are
a ceiling: the real pipeline adds reading errors.

## 1. Headline for the rule engine

| Rule (clerk wording) | dev not_pay hit | dev pay hit (false refusals) |
|---|---|---|
| Vendor UID not in `vendors` | 65 / 174 | 0 / 126 |
| Required field not visible: UID 22, total 14, IBAN 10, number 4 | 50 | 0 |
| Blacklist match by UID **or** IBAN **or** name | 29 | 0 |
| Same vendor + same invoice number in `paid_invoices` | 27 | 0 |
| UID check digit (mod 11) fails | 10 | 0 |
| IBAN check digit (mod 97) fails | 9 | 0 |
| Known vendor, IBAN ≠ IBAN on file | 8 | 0 |
| total/subtotal ratio not a valid VAT rate (current crude check) | 18 | **5** |
| **None of the above** | **7** | — |

1. **All 7 "unexplained" dev cases are VAT arithmetic.** Either the printed VAT amount ≠ rate × net
   (Comunicazioni Bianchi, Almeida, Cereghetti, Sachsen), or a VAT line is printed but total = net
   (Hofer Repairs ×2, Moretti). The `total/subtotal` ratio can't see these, because in 4 of 7 the
   total itself is right. **Proposed rule:** Apertus also extracts the VAT summary (rate, base, VAT amount
   per rate) as an extra field outside the Kaggle schema; code checks `VAT_i = rate_i × base_i (±0.05)`,
   `Σ base_i = subtotal`, `subtotal + Σ VAT_i = total`. Expected: dev not_pay coverage 167 → 174.
2. **Replace the ratio check with that line-level check.** The 5 pay invoices it hits (ratios 0.46, 7.09,
   7.11, 7.41, 7.99 %) are mixed-rate invoices (2.6 % + 8.1 %) that reconcile correctly.
   `vat_implausible` in `decide.py` (ratio > 20 %) only catches gross cases like the 10× total below.
3. **Name and address mismatches vs the master are NOT refusals.** 28 pay invoices print a misspelt
   vendor name ("Weber Kunsststoffe AG", "Sutder Specialty Products AG") and 18 differ in an address part.
   The clerk paid them. Extract the typo as printed, but don't refuse on it.
4. **Fraudsters reuse blacklisted identifiers under new names.** "Pagani SA" uses the UID of blacklisted
   Schouten CNC; "Resort Galli" uses the IBAN of blacklisted Blaser Repairs; "Walsh Electric DAC" is a
   blacklisted name with a new UID. **Match the blacklist on UID, IBAN and name separately**: the current
   `decide.py` matches UID/IBAN only, so it misses name-only hits (2 in this sample).
5. **The same UID or IBAN under different company names = fake vendor.** In train, e.g. CHE-313.358.926 and
   IBAN CH14 3159 … appear as both "Auttomatisme Perret SA" and "Coursier Seydoux SA". Wherever one UID carries two
   genuinely different companies (not typo variants), every invoice in train is not_pay. A cheap cross-invoice signal for the test set, where the DB is partial.
6. **"Not visible" has two forms:** a black patch over the field (total, UID) and a field that is simply
   not printed (no IBAN block, no invoice number). Both → null → not_pay. Apertus must return null and
   must **not** fill the total from net + VAT or the UID from the QR/DB, or extraction and decision both suffer.
7. **The `vendors` table is mostly empty columns:** of 140 rows, name is NULL in 76, IBAN in 101, street in 98.
   Treat NULL as "not on file, don't check"; only a filled column can contradict the invoice.

## 2. The 30 invoices

| # | id | Vendor (as printed) | Refusal type | Evidence (invoice + DB) | Clerk's decision |
|---|---|---|---|---|---|
| 1 | `doc-387fadd09cf4` | Hofer Repairs AG | Totals / VAT don't reconcile | VAT line printed (8.1% on 78.75 = 6.38) but 'Total incl. VAT' = 78.75, i.e. VAT not added. Net + VAT ≠ total. | Do not pay: totals don't add up. Ask vendor for a corrected invoice. |
| 2 | `doc-46574c60d6aa` | Moretti S.r.l.s. | Totals / VAT don't reconcile | Castelletto IVA: 8.1% on 136,190.10 = 11,031.40 (correct), but 'Totale da pagare' = 136,190.10. VAT omitted from the total. | Do not pay: total ≠ net + VAT. |
| 3 | `doc-97292bd6e4d1` | Comunicazioni Bianchi S.n.c. | Totals / VAT don't reconcile | Imposta printed 237.14; 8.1% × 6,240.60 = 505.49. Total 6,746.09 = net × 1.081, so the printed VAT amount is wrong. | Do not pay: VAT amount inconsistent with rate and total. |
| 4 | `doc-c812d07eb6b8` | Almeida Connect Unipessoal Lda. | Totals / VAT don't reconcile | VAT printed 282.45; 8.1% × 7,433.00 = 602.07. Balance 8,035.07 matches net × 1.081, so the VAT line is wrong. | Do not pay: VAT amount inconsistent. |
| 5 | `doc-d85af6080de4` | Cereghetti SA | Totals / VAT don't reconcile | Tax printed 2,496.32; 8.1% × 65,692.58 = 5,321.10. Total 71,013.68 matches net × 1.081 (and QR amount), so the tax line is wrong. | Do not pay: VAT amount inconsistent. |
| 6 | `doc-e40ab4ecb462` | Hofer Repairs AG | Totals / VAT don't reconcile | Same vendor and same template as doc-387fadd09cf4: total = net 22,731.00 although a VAT line is printed. | Do not pay: total ≠ net + VAT. |
| 7 | `doc-ea09f87329a1` | Sachsen Elektrizitätswerk e.K. | Totals / VAT don't reconcile | Mixed rates: 8.1% on 7,921.80 = 641.67 ✓; 2.6% on 29.76 printed 1.13, should be 0.77. Net + printed VAT = 8,594.36 ≠ Endbetrag 8,594.00. | Do not pay: VAT line and total don't reconcile. |
| 8 | `doc-05c851bba2c0` | Baronie Haulage N.V. | Blacklist | Name 'Baronie Haulage N.V.' is on the blacklist (reason: fake_invoice_campaign, listed UID CHE-987.348.071); the invoice uses a different UID CHE-321.507.393, also not in vendors. | Do not pay: blacklisted vendor, new UID makes it worse. |
| 9 | `doc-24ca3bc3a322` | Resort Galli S.r.l. | Blacklist | Printed name 'Resort Galli S.r.l.' but its IBAN (CH9419574260983996364) belongs to blacklisted 'Blaser Repairs AG' (reason: sanctions_list_seco). UID not in vendors. | Do not pay: blacklisted entity behind another name. |
| 10 | `doc-525ce0b6444c` | Pagani SA | Blacklist | Printed name 'Pagani SA' but its UID (CHE-537.783.600) belongs to blacklisted 'Schouten CNC N.V.' (reason: payment_redirection_attempt). UID not in vendors. | Do not pay: blacklisted entity behind another name. |
| 11 | `doc-322e8266ba70` | Walsh Electric DAC | Blacklist | Name 'Walsh Electric DAC' is on the blacklist (reason: duplicate_entity, listed UID CHE-739.979.701); the invoice uses a different UID CHE-887.055.177, also not in vendors. | Do not pay: blacklisted vendor, new UID makes it worse. |
| 12 | `doc-00aa7906af32` | Auttomatisme Perret SA | Unknown vendor | UID CHE-313.358.926 not in vendors; name 'Auttomatisme Perret SA' not in vendors either. Fields otherwise valid (UID/IBAN check digits OK). | Do not pay: not an approved supplier. Route to vendor onboarding. |
| 13 | `doc-4b7ece7e66ab` | Aciers Berset Sàrl | Unknown vendor | UID CHE-819.243.075 not in vendors; name 'Aciers Berset Sàrl' not in vendors either. Fields otherwise valid (UID/IBAN check digits OK). | Do not pay: not an approved supplier. Route to vendor onboarding. |
| 14 | `doc-4deebe7952a2` | Roulin & Pasche SA | Unknown vendor | UID CHE-721.489.662 not in vendors; name 'Roulin & Pasche SA' not in vendors either. Fields otherwise valid (UID/IBAN check digits OK). | Do not pay: not an approved supplier. Route to vendor onboarding. |
| 15 | `doc-4e09a4cc582a` | Bodensee Strom AG | Unknown vendor | UID CHE-035.838.541 not in vendors; name 'Bodensee Strom AG' not in vendors either. Fields otherwise valid (UID/IBAN check digits OK). | Do not pay: not an approved supplier. Route to vendor onboarding. |
| 16 | `doc-0ed2ad643a72` | Custodia Ceresio Sagl | Already paid (duplicate) | Same vendor (key 31) and invoice number 0078/2025 already in paid_invoices: issued 2025-10-06, 6372.5 CHF, paid 2025-10-23. Same amount. | Do not pay: duplicate of an invoice already paid. |
| 17 | `doc-1c26fb61d065` | Personaldienstleistungen Schnyder AG | Already paid (duplicate) | Same vendor (key 76) and invoice number 2024-0001 already in paid_invoices: issued 2024-11-29, 2776.01 CHF, paid 2025-01-11. Same amount. | Do not pay: duplicate of an invoice already paid. |
| 18 | `doc-254aebe754e8` | Jura bernois Electronics Sàrl | Already paid (duplicate) | Same vendor (key 123) and invoice number 00001 already in paid_invoices: issued 2026-03-26, 10855.94 CHF, paid 2026-03-27. Same amount. | Do not pay: duplicate of an invoice already paid. |
| 19 | `doc-278ac37a0855` | Jaquet Sàrl | Already paid (duplicate) | Same vendor (key 65) and invoice number 2026-0020 already in paid_invoices: issued 2026-05-19, 20362.04 CHF, paid 2026-06-12. Same amount. | Do not pay: duplicate of an invoice already paid. |
| 20 | `doc-0fd88d860806` | Moretti S.r.l.s. | Required field not visible | 'Totale da pagare' covered by a black patch. Net 156,609.30 and IVA 12,685.35 are readable; no QR code. | Do not pay: amount to pay not visible (tampered). We never infer the total. |
| 21 | `doc-0643b116c8d9` | Studer Specialty Products AG | Required field not visible | Company UID in the footer covered by a black patch. QR present; IBAN matches other paid Studer invoices. | Do not pay: vendor UID not visible, so the vendor can't be verified. |
| 22 | `doc-386f84998cb9` | Ruchet Precision Sàrl | Required field not visible | No bank details at all: no IBAN, no QR-bill. Vendor is in our master (no IBAN on file). | Do not pay: nothing to pay to. Request bank details through a verified channel. |
| 23 | `doc-94e15e82cb77` | Steiner AG | Required field not visible | No invoice number printed anywhere (not in header, not in QR additional info). Vendor and IBAN match the master. | Do not pay: no invoice number, so duplicate control impossible. |
| 24 | `doc-176a98f51df8` | Weber Kunststoffe AG | Invalid IBAN | IBAN CH5731967133140805162 fails the mod-97 check. Other invoices of this vendor in train (all pay) use an IBAN that differs by one digit, so this is a one-digit alteration. | Do not pay: invalid IBAN (typo or manipulation). |
| 25 | `doc-3afc7f5cf864` | Energie Quadri Sagl | Invalid IBAN | IBAN CH9030976458320715263 fails the mod-97 check. Other invoices of this vendor in train (all pay) use an IBAN that differs by one digit, so this is a one-digit alteration. | Do not pay: invalid IBAN (typo or manipulation). |
| 26 | `doc-2b38d3594adf` | Kartonagen Tösstal AG | Invalid UID | UID CHE-890.804.836 fails the mod-11 check digit, and is not in vendors. | Do not pay: invalid UID, vendor not verifiable. |
| 27 | `doc-16cbe14e820f` | Hofer IT Solutions GmbH | IBAN ≠ vendor master | Vendor known (UID CHE-978.598.700) but invoice IBAN CH5716952767770137622 ≠ IBAN on file CH8316952459290649757. | Do not pay: bank details changed without verification (classic payment-redirection fraud). Call vendor on known number. |
| 28 | `doc-3c7920f2fa82` | Baselbiet Food Service AG | IBAN ≠ vendor master | Vendor known (UID CHE-602.113.724) but invoice IBAN CH4628469019751892759 ≠ IBAN on file CH8228469938636794421. | Do not pay: bank details changed without verification (classic payment-redirection fraud). Call vendor on known number. |
| 29 | `doc-15407651d6ed` | Baselbiet Food Service AG | Totals / VAT don't reconcile | Mixed 2.6% (food) and 8.1% (staff, 792.00) lines. Net 5,267.65 → expected VAT 116.37 + 64.15 = 180.52, total 5,448.17. Printed total 5,549.74 (+101.57). | Do not pay: total higher than net + VAT. |
| 30 | `doc-15adba8d81f9` | Pedrazzini Service Sagl | Totals / VAT don't reconcile | Subtotal 30,455.50 + VAT 2,466.90 = 32,922.40, but 'Amount due' = CHF 329,224.00 (decimal shifted, 10×). | Do not pay: total inflated, doesn't add up. |

## 3. For Julien: what to do with this

- **J4:** the 7 dev cases with no rule hit are listed as #1–7 above, each with its arithmetic. They need the
  VAT-summary extraction from point 1; nothing else in the database explains them.
- **J3:** points 2, 4 and 5 are concrete changes to `decide.py` (line-level VAT check instead of the ratio;
  blacklist by name too; same UID/IBAN under different names). Measure each on dev with `make eval`.
- Confirm once on the holdout, per the team plan. I didn't open any holdout invoice.

Scripts used (local, not committed): ground-truth rule sweep over dev against the SQLite DB, plus manual
reading of 13 PDFs.
