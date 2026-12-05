# Forum research: practitioner tricks for the remaining errors (Sat 5 Dec, 02:00)

Owner: Batu (Stream D). For: Orhun (`extract.py`, `ocr.py`), Julien (`decide.py`, eval).
Question: what do practitioners (forums, engineering blogs, competition write-ups, GitHub, HN) do about the error
patterns we still have? Only ideas that are **not** already in `web_research_reading.md`, `rd_reading_ideas.md`,
`B10_reading_ideas.md`, `B11_vendor_shape_and_labels.md` or tried by the team.

Already covered or tried, so not repeated here: PP-OCRv6 medium, dual reading / re-read before refusing
(`reread.py`), logprob confidence, PaddleOCR-VL, deskew, tilt rows, vendor number shape, forbidden labels,
date from payment terms, IBAN/UID/reference look-alike repair (`checks._repair`), QR message number check
(`extract.py`, `bill.message`), gross-total question, line-cited answers, coordinates, retrieved few-shot.

Filters: Apertus gives every field value (rule 6a(i)); no tuning on test or leaderboard and no guessing which half
a test invoice is in (6c(iii)); reproducible from the commit (7d).

## Where we looked, and what was reachable

| Source | Result |
|---|---|
| Reddit (r/LocalLLaMA, r/MachineLearning, r/computervision, r/dataengineering) | **Blocked** from every tool we have (web fetch and both browsers). Not covered |
| Hacker News (Algolia comment search: invoice extraction, "bill to") | Reachable. Mostly generic advice (validate, retry on schema error, show source snippet). Nothing specific to our patterns |
| Engineering blogs: bill.com, Uber, Northeastern (real invoice noise), dev.to production write-ups | Reachable. Two useful items: anchor the buyer block and ignore other addresses (bill.com); vendor-held-out evaluation shows a 15-point gap (dev.to) |
| Competition write-ups: DocILE 2023 KILE winner (invoices), SROIE | Multi-scale OCR union and field-type rules. Close to ideas we already have |
| Swiss domain: Rappen rounding threads, Swiss letter standard (SN 010130), Swico S1 QR billing info | Three Swiss-specific checks, one ruled out by our own data (below) |
| Patents on OCR repair by arithmetic (US5872730, expired) | One new idea for the VAT refusals |
| Kaggle discussion of `hackapertus-artificialy` | Empty when checked earlier (PR #50); not rechecked |

## Bottom line

- **Most practitioner advice is already in our pipeline**: grounding every value in the OCR text, schema + retry,
  re-read on doubt, QR cross-check. The forums have no silver bullet we missed.
- **One idea targets the biggest open pattern, the VAT refusals on damaged copies (7 of 13)**: before
  `vat_implausible:*` refuses, let the arithmetic itself repair one OCR look-alike digit, but only when a second,
  independent source shows the repaired amount. It is code only, replayable offline on the damaged copies.
- **Two cheap Swiss-specific guards**: the customer's own block (Elsinore, Austrasse 39, 4052 Basel) must never come
  back as the issuer, and the "place, date" line of a Swiss letter is the invoice date.
- **Ruled out by our data**: the Swico S1 structured billing info in the QR (invoice number, date, UID, VAT) is in
  **0 of 395** QR payloads on train + test. Don't build it.
- The freeze and the final picks stand. Run an idea only if it can be scored on dev and the damaged copies
  before the deadline; drop it otherwise.

## Ranked shortlist

| # | Idea | Source | Pattern | Effort | Rule risk | New? |
|---|---|---|---|---|---|---|
| 1 | **Arithmetic repair before a VAT refusal.** When `printed_vat_wrong` or the VAT band fires, try changing one digit of one amount on the VAT lines (or the read net/total) to its OCR look-alike (3↔8, 5↔6, 1↔7, 0↔8, 6↔8). If exactly one such change makes net + VAT = total, and the repaired amount is also shown by an independent source (the second OCR reading, or the QR amount for the total), do not refuse for VAT. Otherwise refuse as today | [US5872730](https://patents.google.com/patent/US5872730) (expired 2003): OCR digits corrected by the most likely arithmetic-consistent path, weighted by confusion probabilities | VAT refusals on damaged copies (7 of 13) | 2–3 h, `decide.py` only. Offline replay on `make degrade` copies + dev | Low for 6a(i): changes only the decision, never a field value. **Fraud risk**: a forger who changes one VAT digit would pass if the second reading agrees, so require the independent source and never repair on digital PDFs (text layer = no OCR error) | **New.** Our repair today covers IBAN/UID/reference check digits, not amounts |
| 2 | **Customer block is never the issuer.** If the issuer reading is Elsinore's own block (name contains "Elsinore", or street Austrasse **and** number 39 **and** zip 4052 together), reject it and re-ask once: "that block is the customer; the issuer is in the letterhead, the footer or after 'Zahlbar an / Payable to'" | [bill.com engineering](https://www.bill.com/engineering/hyper-accurate-invoice-extraction-for-supplier-payments-plus) (anchor on the buyer block, tell the model to ignore other addresses); [Swiss letter standard, KV Schweiz](https://kfmv.ch/fileadmin/global/doc/Sortieren-Publication/20210825_briefdarstellung_verlagskv_2021.pdf) (recipient address left, sender in letterhead or footer) | Own buyer address taken as vendor | 1–2 h, `extract.py` | None: Apertus re-reads, code only rejects | **New** (today only the customer UID is guarded) |
| 3 | **"Place, date" line = invoice date.** Swiss letters put "PLZ Ort, Datum" in the header ("3012 Bern, 2018-02-05", "Basel, 3. März 2025"). When `issued_on` comes from a line with a delivery/order label and the page has a city-comma-date line, re-ask with that line as the candidate | [KV Schweiz letter guide](https://kfmv.ch/fileadmin/global/doc/Sortieren-Publication/20210825_briefdarstellung_verlagskv_2021.pdf) (field "PLZ, Ort und Tag") | Wrong date (order/delivery vs invoice date) | 1 h; first count how many train invoices have such a line | None (re-ask; code proposes, Apertus answers) | **New** as an anchor; complements forbidden labels |
| 4 | **Rappen rounding line in the VAT sum.** Swiss totals are rounded to 0.05; some invoices print a "Rundung / Arrondi / Arrotondamento" line, and the QR may carry the rounded amount while the printed total does not | [Invoice Ninja forum](https://forum.invoiceninja.com/t/tax-rounding-for-switzerland-not-correct/13110), [Vertec KB](https://www.vertec.com/en-de/kb/rundungsdifferenzen/) | VAT refusals; total vs QR mismatch | 30 min to count; fix only if the count > 0 | None | **Check first.** `decide.py` already tolerates 0.05 in places and mentions a merged rounding cell; no explicit rounding label is handled |
| 5 | **Vendor-held-out score for the report.** Score dev split by "vendor seen in train pool / unseen"; quote the unseen score as the honest private estimate | [dev.to production write-up](https://dev.to/vrathi_8/how-we-built-a-99-accurate-invoice-processing-system-using-ocr-and-llms-4png) (random split hid a 15-point gap on unseen vendors) | Report honesty, not a fix | 30 min, offline replay | None (eval only, train data) | **New for the report.** `rd_reading_ideas.md` uses seen/unseen only for few-shot |
| 6 | Evidence before value in the schema (`<field>_label`, then the value), because constrained decoding generates fields in schema order | [dev.to: JSON field order](https://dev.to/ji_ai/why-json-schema-field-order-breaks-structured-output-accuracy-2985) (no numbers) | Wrong date, wrong net row, number left empty | Part of line-cited answers | None | Covered: a cheap variant of `rd_reading_ideas.md` idea 1. Only matters if the gateway enforces the schema |
| 7 | Multi-scale OCR union (1.25x, 1.5x, 1.75x, merge boxes) | [DocILE 2023 KILE winner](https://ceur-ws.org/Vol-3497/paper-049.pdf) | Garbled IBAN / reference / UID on damaged copies | 2 h + re-OCR | None | Covered: variant of TTA on weak lines (web research #3) |
| 8 | Representative 3-shot examples (8B: SROIE value-F1 0.55 → 0.85) | [Pixels to Pairs, arXiv 2609.17538](https://arxiv.org/pdf/2609.17538) | All reading errors, mainly for the 8B fallback | 3–4 h | Low (train only) | Covered: retrieved few-shot (rd idea 3). New evidence that it helps an 8B model a lot |

## Ruled out

| Idea | Why not |
|---|---|
| Read invoice number, date, UID and VAT from the Swico S1 billing info in the QR (`//S1/10/.../11/...`) | Measured on our QR cache: **0 of 395** payloads carry it (the billing-info line is always empty) |
| Use the QR message ("Rechnung 0001/2025") to fill an empty invoice number | The message holds the number on most QR invoices, and `extract.py` already uses it to correct a wrong number. Filling an empty reading from it would break rule 6a(i) (team decision, PR #61) |
| Match the issuer on street or zip alone for the customer guard (#2) | Real vendors share them: Tanner Systems AG is at Austrasse 11, 4051 Basel; Hofer Repairs AG is at zip 4052 Basel (dev predictions). Only the full tuple, or the name, is safe |
| HMM over all digits of the page (full US5872730) | Too broad for the time left; the one-digit, one-amount version in #1 covers the damaged-copy case |

## Facts checked for this note

- Elsinore's block in the OCR cache is always "Elsinore Research AG, Austrasse 39, (CH-)4052 Basel", often with a
  department line ("Finance Department", "Service comptabilité").
- Issuer = Elsinore appears in **0** committed Apertus answers (`cache/llm`, dev + holdout + test, clean pages), so
  pattern #2 comes from damaged copies only. Expected gain is small on the private set; it is a safety guard.
- QR cache (Batu's machine, 395 payloads): billing-info line empty in all; message line usually "Rechnung / Facture /
  Fattura / Invoice <number>".
- Nothing here was measured on our pipeline. The order to try: #4 count (30 min), #1 offline on the copies, #2, #3.
