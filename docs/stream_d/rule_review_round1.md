# Rule review, round 1: why the pipeline pays invoices it should refuse

> **Status (Fri 4 Dec, 13:30): superseded.** Every fix here is in `decide.py` v10/v11: UID-only vendor lookup (A1),
> printed-VAT-line check (B, C). On correct dev fields v11 catches 174/174 refusals and refuses none of the 126 good
> invoices. The numbers below are from commit `5c90244` and kept as the record of how we got there. Follow-up:
> `docs/B6_unexplained_not_pay.md`; current numbers: `docs/REPORT.md`.

Owner: Batu (Stream D). For: Julien (`decide.py`, J3/J4) and Orhun. Fri 4 Dec 2026, code at `origin/main` `68eb182`.
Dev split only (300 invoices). The holdout was not used.

## What I could and could not measure

- Latest logged dev run (`eval/runs.csv`, commit `5c90244`): extraction 0.979, decision 0.922, score 0.903,
  **27 false pays, 0 false refusals**.
- Neither my sandbox nor Batu's machine reaches the Keera gateway, and the dev predictions are not in the repo,
  so I could not open the 27 pipeline false pays themselves. Instead I ran the current `decide()` from `main` on
  the **correct** fields of all 300 dev invoices. That separates rule errors from reading errors:

| | False pays | False refusals | Decision (balanced acc.) |
|---|---|---|---|
| Current `decide()` on correct fields (rule ceiling) | **16** | 0 | 0.954 |
| Pipeline, commit `5c90244` | 27 | 0 | 0.922 |
| ⇒ caused by reading errors | ~11 | | |

So **16 of the 27 false pays are rule gaps** that no reading improvement fixes. All 16 are listed below with
their root cause.

## The 16 rule gaps, grouped by cause

### Cause A: the IBAN fallback finds a "vendor" for an unknown UID (8 invoices)

`decide()` does `vendor = rec.by_uid.get(uid) or rec.by_iban.get(iban)`. When the printed UID is unknown
(or fails its check digit) but the IBAN belongs to a known vendor, the invoice is treated as that vendor's and paid.
In train these are impostors or tampered UIDs, e.g. `doc-5296d84c09d2` "Telecom Bianchi S.p.A." prints UID
CHE-130.**689**.112 (check digit fails, real one is CHE-130.686.112) with Telecom Bianchi's real IBAN.

| id | Printed vendor | Printed UID | Note |
|---|---|---|---|
| doc-5296d84c09d2 | Telecom Bianchi S.p.A. | CHE-130.689.112 | UID check digit fails |
| doc-759e22b6e863 | Golay & Junod SA | CHE-009.170.930 | UID check digit fails |
| doc-940c17acffec | Transports Fortinbras SA | CHE-160.323.294 | UID check digit fails |
| doc-8d9d333985d5 | Telecom Bianchi S.p.A. | CHE-931.278.702 | other UID, same IBAN |
| doc-7912ce39053d | Tanner Systems AG | CHE-261.707.710 | UID not in vendors |
| doc-8b01ac45002e | Brunner Repairs AG | CHE-735.930.877 | UID not in vendors |
| doc-a83fdb3f1d26 | Klettgau Instandhaltung AG | CHE-154.242.131 | UID not in vendors |
| doc-c1a73974fb2c | Seydoux Tax Advisory SA | CHE-382.899.840 | UID not in vendors |

**Fix A1 (`decide.py`, `decide()`):** look the vendor up by UID only: `vendor = rec.by_uid.get(uid)`. Keep the IBAN
lookup only to explain the reason ("IBAN belongs to vendor X but UID doesn't").
**Fix A2:** add `uid_checksum` as a refusal (mod 11; the validator already exists in `checks.py`).
**Expected dev gain:** −8 false pays on correct fields, **0 new false refusals** (no paid dev invoice has a UID
outside `vendors`). Risk: if Apertus misreads a UID digit on a real vendor's invoice, it becomes a false refusal;
O4's check-digit second reading covers most of that.

### Cause B: VAT arithmetic the ratio check can't see (7 invoices)

`doc-387fadd09cf4`, `doc-e40ab4ecb462` (Hofer Repairs), `doc-46574c60d6aa` (Moretti): a VAT line is printed but
total = net. `doc-97292bd6e4d1`, `doc-c812d07eb6b8`, `doc-d85af6080de4`, `doc-ea09f87329a1`: printed VAT amount ≠
rate × base, while total = net × (1 + rate). Worked arithmetic for each in `docs/B5_finance_review.md`.

**Fix B (`extract.py` + `decide.py`):** Apertus also reads the VAT summary (list of rate, base, VAT amount) into a
side field that is **not** written to the submission. Code checks, with a 0.05 tolerance: `VAT_i = rate_i × base_i`,
`Σ base_i = subtotal`, `subtotal + Σ VAT_i = total`. Any failure → `vat_arithmetic`.
**Expected dev gain:** −7 false pays on correct fields. Risk: a misread VAT amount turns a good invoice into a false
refusal, so measure false refusals on dev before keeping it. A cheaper first step that needs no new field: refuse
when `total == subtotal` and the OCR text contains a VAT rate > 0 (catches the 3 "VAT not added" cases).

### Cause C: mixed-rate total inflated by less than 20% (1 invoice)

`doc-15407651d6ed` Baselbiet Food Service: 2.6% and 8.1% lines, net 5,267.65, correct total 5,448.17, printed
5,549.74. `vat_implausible` only fires above 20%. **Fix B covers it.**

## Expected effect

On correct fields, A1 + A2 + B take the rule ceiling from **16 false pays to 0, with 0 false refusals** on dev
(decision 0.954 → 1.0). On the pipeline, A1 + A2 alone should remove up to 8 of the 27 false pays (decision
0.922 → about 0.945) if the UIDs are read correctly. A1 is a one-line change: do it first and log it with `make eval`.

## The other ~11 false pays (reading errors)

Not measurable from here. Ask: `make errors PREDICTIONS=<dev run> SPLIT=dev` and send the list of false pays with
the fields that differ from the truth. My guess, to be checked: a key field the truth has as null (covered or
missing) that Apertus filled in anyway (UID from the QR or footer, total from net + VAT). The rule there is
"if the page doesn't show it, the answer is null", in the prompt and in a code check (for example, a total that
equals net + VAT exactly while the OCR text has no such number).

## HOLD (send to a human)

- On Kaggle there is no third answer: a HOLD is scored as `not_pay`. With 27 false pays and 0 false refusals, the
  pipeline currently leans to "pay", so moving uncertain invoices to HOLD → not_pay costs little and helps.
- Proposed HOLD triggers, all deterministic: a key field still failing its check digit after the second reading;
  QR and printed text disagree on IBAN or amount; Apertus returns a field that does not appear in the OCR text;
  an injection-scan hit. Each one sends the invoice to not_pay with the reason "needs human review".
- To report for the pitch (J8): the share of dev invoices that go to HOLD, and the balanced accuracy on the rest.
  It needs per-invoice reasons from the dev detail log, which I don't have; Julien can compute it in a few lines
  from `logs/*_detail.jsonl`.
