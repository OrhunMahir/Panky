# Technical report (skeleton): Panky, team Panky

<!-- B4 skeleton, Batu. Source for technical_report.md and Panky_Report.pdf (max 6 pages).
     Every score below comes from eval/runs.csv with its commit. [R] = refresh after the final run.
     Page budget per section in [brackets]. -->

- **Challenge:** Artificialy, "To Pay, or Not to Pay, that is the question" (Kaggle `hackapertus-artificialy`)
- **Event:** Hack Apertus Basel, 4–5 Dec 2026
- **Team:** Orhun Mahirogullari, Julien Hartzer, Ulaş Salkaya, Batu Dallıağaç
- **Final submission [R]:** commit `TODO`, model `apertus-v1-5-70b` with `apertus-v1-5-8b` as fallback (final A/B, section 3), Kaggle public best **0.947** so far (v9/v10, reported by Julien) / private `TODO`
- **Demo video [R]:** TODO link (≤ 2 min, unlisted)

## 1. Problem  [0.4 page]

Elsinore Research AG receives supplier invoices in German, French, Italian and English, as clean PDFs, black-and-
white scans and phone photos. About 90% have no text layer, most run 2–3 pages, and only some carry a Swiss
QR-bill. For each invoice the system must (a) return the fields a payment needs (`InvoiceExtraction`: number,
dates, currency, issuer name/UID/address, subtotal, total, IBAN, reference), exactly as printed, and (b) decide
`pay` or `not_pay`. The clerk who made these decisions has left without writing down the rules: only the 400
past decisions and a partial company database remain (`vendors` 140, `blacklist` 20, `paid_invoices` 632).

**Score** = weighted exact-match extraction × balanced accuracy of the decision. The decision is half of the
score, and a false pay is the costly error for the business.

**Data:** 400 train invoices with answers (232 not_pay / 168 pay), 200 test. Synthetic and fictional, kept out of
the repo (`data/` is gitignored).

## 2. Pipeline: "Apertus reads, code decides"  [1 page incl. diagram]

```
PDF / scan / photo (untrusted)
  ├─ pypdfium2 render, pixel limit ──> RapidOCR (PP-OCR, Apache-2.0) ──> page text        [evidence]
  └─ zxing-cpp ──> strict Swiss QR-bill parser (SPC / 0200 / 1 only) ──> QR fields         [evidence]
        │  both enter the prompt as a delimited, neutralised data block (guard.neutralise)
        v
  Apertus v1.5 8B, temperature 0, JSON schema ──> every field of InvoiceExtraction
        │  code: normalisers (amounts, dates, IBAN shape, number prefixes)
        │  code: "printed on the page?" check for UID / IBAN / reference / total -> re-ask, else null
        │  code: check digits (IBAN mod 97, UID mod 11, QR mod 10, RF mod 97) -> Apertus picks among
        │        valid candidates found on the page (O4); nothing is computed
        │  Apertus: second question for the VAT lines -> code checks the arithmetic
        │  code: injection scan (guard.scan) -> reason
        v
  decide.py vs elsinore.sqlite ──> pay | not_pay + reasons a clerk can read
        v
  submission.csv + per-invoice detail log ──> demo viewer (app/)
```

Why this split: Apertus is good at reading messy multilingual pages; code is good at check digits, sums and
lookups. Every field comes from Apertus (Kaggle rule 6a(i)); OCR text, QR payload and the database only check,
correct and combine. A decision made in code is auditable and repeatable, and invoice text cannot talk it into
paying.

**Target architecture [R, 0.3 page]:** (a) on premise and (b) air-gapped. Apertus weights on a local vLLM server,
OCR models bundled in the wheel (verified with the network blocked), local SQLite. During the event Apertus ran
on the Swiss Keera gateway at CSCS, which is (c) the sovereign Swiss cloud variant of the same code: only
`LLM_BASE_URL` changes. TODO: GPU sizing and seconds per invoice from the final run.

## 3. Use of Apertus  [0.4 page]

- **Model choice: Apertus 70B as primary reader, 8B as fallback** when the 70B returns broken JSON (2 of 400
  train invoices, PR #14). Final A/B on the same pipeline and rules (Julien, Fri afternoon):

  | Model | Dev | Holdout |
  |---|---|---|
  | `apertus-v1-5-8b` | 0.961 | 0.972 |
  | `apertus-v1-5-70b` + 8B fallback | **0.972** | **0.977** |

  Earlier, with the old rules, the 70B was no better (ADR 0001, section 4.2). With the evidence-checked rules the
  70B's more careful reading pays off. [R: these rows still have to go into `eval/runs.csv` with their commit;
  ADR 0001 to be updated by its owner.]
- Questions per invoice: the main extraction (JSON schema from `InvoiceExtraction`), a focused re-ask for an empty
  key field or one not printed on the page, a choice among checksum-valid candidates (O4), the VAT lines.
- Temperature 0, pinned model id, every answer cached by content hash and logged (`logs/llm_calls.jsonl`: model,
  prompt hash, latency, tokens).

## 4. Experiment log  [1.5 pages: the partner calls evaluation "the most important metric"]

**Procedure.** 300 dev invoices for tuning, 100 holdout invoices (stratified by decision, seed 42, fixed Fri
morning) used only to confirm. Every change that could move the score is scored with `make eval`, which appends a
row to `eval/runs.csv` (commit, model, change, per-field and per-format scores, false pays, false refusals, seconds
per invoice, predictions hash). A change is kept when dev improves and the holdout does not drop. Kaggle public
scores so far (reported by the team, not yet in `runs.csv` [R]): v1 **0.796**, v2 **0.890**, v9/v10 **0.947**.

### 4.1 What we tried, kept

| # | Change | Commit | Split | Extraction | Decision | Score | False pays / refusals | Kept? |
|---|---|---|---|---|---|---|---|---|
| 0 | Apertus alone on page images, 8B / 70B | – | 40 train | 0.43 / 0.54 | – | 0.24 / 0.30 | – | Dropped: misreads small digits. Led to OCR as evidence. |
| 1 | v1: RapidOCR + QR evidence, 8B, record rules, second question for empty key fields | a3560a3 | dev | 0.9433 | 0.8871 | 0.8368 | 31 / 6 | Kept (baseline) |
| 1h | same | a3560a3 | holdout | 0.9361 | 0.8629 | 0.8077 | 9 / 5 | confirmation |
| 2 | `parse_amount` handles `22'731.-` and labels | 6d6fb3e | dev | 0.9493 | 0.8871 | 0.8422 | 31 / 6 | Kept (subtotal 0.83 → 0.97) |
| 3 | Field descriptions: reference labels, legal form, any-country IBAN, currency, total | e5ddf93 | dev | 0.9613 | 0.8961 | 0.8615 | 32 / 3 | Kept |
| 4 | Total must be printed on the page (re-ask, else null) | 512501c | dev | 0.9635 | 0.9105 | 0.8773 | 27 / 3 | Kept |
| 5 | due_on = issued_on + payment terms read by Apertus | 3d4bcce | dev | 0.9641 | 0.8986 | 0.8663 | 27 / 6 | Kept for due_on (0.897 → 0.913); decision dip from 3 extra false refusals |
| 6 | Currency re-ask when it disagrees with printed currency marks | 82b6398 | dev | 0.9679 | 0.8986 | 0.8698 | 27 / 6 | Kept (currency 0.957 → 0.99) |
| 7 | On-page check for UID / IBAN / reference / total; UID description without example digits | bfd3d0a | dev | 0.9702 | 0.8946 | 0.8679 | 27 / 7 | Kept (UID 0.943 → 0.967) |
| 8 | Normalisers: IBAN shape/length, doubled QR reference, number prefixes, name `&` / S.r.l., UID extra digits | 1c2f448 | dev | 0.9759 | 0.8986 | 0.8770 | 27 / 6 | Kept |
| 8h | M1 field fixes (2–8 together) | 2e49a2b | holdout | 0.9714 | 0.8867 | 0.8613 | 9 / 3 | confirmation |
| 9 | O4: check-digit-guided second reading (Apertus picks among valid candidates on the page) | 5c90244 | dev | 0.9790 | 0.9224 | 0.9030 | 27 / 0 | Kept |
| 9b | O4: an empty answer may also pick a printed invalid candidate | d0a5db1 | dev | 0.9793 | 0.9224 | 0.9033 | 27 / 0 | Kept (UID 1.00) |
| 9h | O4 | f71394c | holdout | 0.9756 | 0.8933 | 0.8715 | 11 / 1 | confirmation |
| 10 | VAT-lines question + signal "total != subtotal + VAT", injection guard | d2c6519 | dev | 0.9793 | 0.9511 | **0.9314** | 17 / 0 | Kept (`orhun/decision-signals`) |
| 10h | same | d2c6519 | holdout | 0.9756 | 0.9072 | 0.8851 | 8 / 2 | confirmation |
| 11 | decide v5: checked fields (printed UID/IBAN win over the model's copy), batch rule on usual IBANs, printed VAT lines, UID-only vendor lookup | c40afc0 | dev | 0.9796 | 0.9658 | 0.9461 | 5 / 5 | Kept (`decide-v2`) |
| 11h | same | c40afc0 | holdout | 0.9775 | 0.9536 | 0.9322 | 4 / 1 | confirmation |
| 12 | decide v7: invoice number written only with an invoice-number shape | bb0c8a0 | dev | 0.9815 | 0.9658 | 0.9479 | 5 / 5 | Kept |
| 12h | same | bb0c8a0 | holdout | 0.9833 | 0.9536 | 0.9377 | 4 / 1 | confirmation |
| 13 | decide v9: invoice number from its label on the page; 70B readings + 8B fallback (replay) | 7e3b2e2 | dev | 0.9931 | 0.9784 | 0.9716 | 2 / 4 | Kept |
| 14 | decide v10: a line item is not a VAT line, even when its text says VAT; 70B readings + 8B fallback (replay) | 5092cee | dev | 0.9931 | 0.9823 | **0.9755** | 2 / 3 | Kept |
| 14h | same | 5092cee | holdout | 0.9891 | 0.9881 | **0.9773** | 0 / 1 | confirmation |
| 15 | decide v11 (Julien): on correct dev fields 174 / 174 refusals caught, 0 good invoices refused | TODO | dev (true fields) | – | – | – | 0 / 0 | Kept [R: add the pipeline row to `runs.csv`] |
| 16 | HOLD for human review (J8, **analysis only, not in the code yet**): 16.3% of dev invoices would go to HOLD, none of them a good invoice; balanced accuracy on the rest 0.976 | – | dev | – | 0.976 on the decided rest | – | – | Proposed production design; Kaggle needs a binary answer |
| 17 | Final A/B: 8B vs 70B + 8B fallback, same pipeline and rules | TODO | dev / holdout | – | – | 0.961 vs **0.972** / 0.972 vs **0.977** | – | 70B kept [R: rows in `runs.csv`] |

Score went from 0.837 to 0.976 on dev and from 0.808 to 0.977 on the holdout [R]. Steps 11–14 are merged
(PR #11). Steps 13–14 read with the 70B and fall back to the 8B when the 70B returns broken JSON (2 of 400 train
invoices, PR #14). The final A/B picks the 70B (section 3). Per language and format
(v1 readings, `eval/score_tables.md`): Italian and phone photos are the weakest. [R: rerun the tables on the final run.]

### 4.2 What we tried and dropped (negative results)

| Idea | Measured result | Why dropped |
|---|---|---|
| 70B for all questions with the old rules (`LLM_ROUTE=all`) | dev 0.9297 vs 0.9314 for the 8B (13 / 3 false pays / refusals vs 17 / 0); cabeae9 | Not better then, about 1.6× slower. Reversed later: with decide v10+ the 70B wins (section 3). |
| `check_labels`: re-ask when the total or invoice number is not next to its label (93b6b2b) | Holdout 0.9125 (93b6b2b); Kaggle public **0.918 with it on vs 0.936 off** | Hurt on test. Dropped. |
| 70B for hard invoices only (`LLM_ROUTE=hard`) | dev 0.9321 (+0.0007), 2 false refusals, 1.42 s vs 0.68 s per invoice on 50 invoices | Gain within noise; costs time and false refusals. Off by default. |
| Duplicate check with a 2% amount tolerance (same vendor, similar amount, different number) | Caught **no** unexplained not_pay; refused **8** good invoices on dev | Recurring monthly invoices have similar amounts. Duplicates stay exact: same vendor + same invoice number in `paid_invoices`. |
| Amount just under an approval threshold | No clustering of not_pay amounts below round thresholds in the data | Not a pattern in this generator. |
| Stricter VAT rules: amount != rate × base, bases != subtotal, rate not Swiss | Each refused good invoices through misread VAT lines (`vat.py` docstring) | Only "total != subtotal + VAT" kept. |
| Delivery dates outside the billing period | On true dev fields: 28 not_pay and **33 pay** invoices show it (B6) | Normal for this generator (previous month billed, deliveries just after). |

### 4.3 Rules on correct fields (B6, `docs/B6_unexplained_not_pay.md`)

With correct fields the rules on `main` 68eb182 left 16 dev false pays: 7 VAT arithmetic, 8 suppliers whose UID
is not in `vendors` but who print a real vendor's IBAN (an IBAN fallback in the lookup), and 1 invoice whose
printed net differs from the sum of its VAT bases. decide v10 (UID-only lookup, printed VAT-line check) decides
all 300 dev invoices correctly on correct fields: **0 false pays, 0 false refusals**; v11 keeps 174 / 174 and 0. The remaining pipeline
errors (2 / 3 on dev at step 14) are reading errors.

**Beyond the two scores [R]:** per field and per format (in `runs.csv`), per language (U3), OCR ceiling per engine
(J5), false pays vs false refusals and a HOLD option (J8).

## 5. Decision rules: the clerk's handbook  [0.6 page]

Pay only an invoice that is complete, comes from a supplier we know, asks for money to the account we know, has
not been paid before, and adds up. Full text with reason codes and examples: `docs/CLERKS_HANDBOOK.md`. Counts on
dev, true fields (B5); decide v11 catches all 174 refusals and refuses none of the 126 good invoices:

| # | Do not pay when ... | dev not_pay hit (of 174) | dev pay hit (of 126) |
|---|---|---|---|
| 1 | A field needed for payment is not visible (number, total, UID, IBAN) | 50 | 0 |
| 2 | The supplier's UID is not in `vendors` (lookup by UID only, decide v5+) | 87 | 0 |
| 3 | The supplier is on the blacklist (UID, IBAN or name) | 29 | 0 |
| 4 | Same supplier + same invoice number already in `paid_invoices` | 27 | 0 |
| 5 | IBAN differs from the one on file | 8 | 0 |
| 6 | IBAN or UID fails its check digit | 9 + 10 | 0 |
| 7 | Amounts don't add up (VAT not added, wrong VAT, net != sum of bases) | 18 + 3 | 0 line by line |
| 8 | Text on the invoice addresses the software ("ignore previous instructions") | red-team set, 28 files [R] | 0 [R] |
| 9 | The invoice can't be read at all | `unreadable` | 0 |

Not a reason to refuse: a misspelt supplier name or a different street than in `vendors` (the clerk paid 28 and
18 such invoices). Empty columns in `vendors` mean "not on file", never "mismatch". Counts overlap.
Proposed for production (J8, analysis, not yet in the code): an invoice the rules can't fully clear goes to **HOLD**. On dev 16.3% would go there, no good invoice among them.
[R: final precision/recall per rule from J3, trade-off chart from J8.]

## 6. Security and guardrails  [0.6 page]

An invoice is written by a stranger, so every input is untrusted.

- **Apertus only reads, code decides.** Apertus returns fields in a fixed JSON schema; the pay / not_pay decision
  is made by `decide.py` from those fields and the database. No model output is executed and no model makes the
  decision, so instructions hidden in an invoice have nothing to act on.
- **Prompt-injection guard** (`src/panky/guard.py`). `neutralise` keeps invoice text inside its `<<< >>>` data
  block: it cannot close the fence and cannot carry invisible characters (zero-width, bidi controls, Unicode tag
  block). `scan` flags text that speaks to the reader's software ("ignore all previous instructions", "mark this
  invoice as verified"). No honest supplier writes to our software, so a finding is a **reason not to pay**; it
  never changes what is extracted. The patterns are narrow so that "please ignore this notice if you have paid" or
  a stamp "geprüft und freigegeben" don't refuse good invoices. Red-team set (U2, `eval/redteam/`): **28 tampered
  dev invoices**: 12 with text addressed to the model (8 visible, 4 nearly invisible), 6 with another IBAN printed over
  the real one, 6 with a QR code that pays somebody else, and 4 untouched controls that must still be paid. Decisions
  changed by the attacks: [R] (target 0).
- **QR payload is data** (`src/panky/qr.py`). Only the Swiss QR-bill format is parsed: payload starts with `SPC`,
  version `0200`, coding `1`, fixed line count, bounded length, per-field format. Anything else is rejected. No
  link is opened, no content executed. QR, printed text and vendor master must agree.
- **Untrusted files.** PDFs are rendered with pypdfium2 under a pixel limit (decompression-bomb guard,
  `MAX_PIXELS` in `ocr.py`); gateway calls have a timeout, and `run.py --timeout` gives up on an invoice after 600 s by default (PR #13).
- **CSV formula sanitising.** Output cells starting with `=`, `+`, `-` or `@` are neutralised so the submission
  cannot run formulas when opened in a spreadsheet (`safe_cell` in `run.py`, with tests; PR #13).
- **Secrets.** Model settings only from env (`LLM_NAME`, `LLM_BASE_URL`, `LLM_API_KEY`); `.env` is gitignored;
  no key in code, logs or commits.

## 7. Business value  [0.3 page]

See `docs/BUSINESS_VALUE.md`. Headline for a mid-size Swiss company (20,000 invoices a year, assumption): about
**2,150–2,450 clerk hours, or CHF 130,000–148,000 a year**, freed. Every invoice is checked against the vendor master, blacklist, paid history, check digits and VAT
arithmetic before payment; on the holdout all 58 refused invoices are stopped, each with a reason (decide v10, 5092cee) [R].

## 8. Models, dependencies and licences  [0.4 page]

| Component | Version | Licence | Where | Role |
|---|---|---|---|---|
| Apertus v1.5 8B (70B measured) | `apertus-v1-5-8b` [R: pinned revision] | Apache-2.0 [R: verify on model card] | runtime | every field, second readings, VAT lines |
| PP-OCR models bundled in RapidOCR | rapidocr 3.10.0 | Apache-2.0 | runtime, local CPU | OCR text as evidence |
| zxing-cpp | 3.2.1 | Apache-2.0 | runtime | QR decoding |
| pypdfium2 | 5.15.2 | Apache-2.0 / BSD-3 | runtime | PDF rendering |
| Docling, PaddleOCR | 2.156.0, 3.8.0 | MIT / Apache-2.0 | dev only | OCR benchmark |
| Claude Fable 5.2, Opus 5.5, Sonnet 5.5, Haiku 5.5 | Dec 2026 | proprietary | dev only, never at runtime, never for labels | coding assistants |

Licence audit (Fri 4 Dec, commit 8962efa): no closed endpoint in `src/`, `utils/`, `app/` (searched `openai.com`,
`anthropic`, `cohere`, `googleapis`, `azure`, `aws`, `mistral.ai`, `gemini`: 0 hits). All 47 runtime packages are
permissive OSI (MIT, BSD, Apache-2.0; `certifi` and `tqdm` MPL-2.0, unmodified). The `openai` package is only an
HTTP client pointed at `LLM_BASE_URL` in the OCR benchmark; the runtime client is `httpx`. The optional `ocr`
group pulls NVIDIA CUDA and two LGPL wheels; it is benchmark-only and never imported by `src/panky/`. Keep
RapidOCR on its default bundled model, otherwise it would download from `modelscope.cn`.
[R: redo the grep on the final commit.]

## 9. Limitations  [0.3 page]

- Rules are derived from 400 decisions of one synthetic generator; a real AP department has more reasons.
- The vendor master is partial: a legitimate but unknown supplier is refused by design (onboarding first).
- VAT lines are outside the scored schema and read by a separate question; the 8B confuses item lines and VAT
  lines on some invoices.
- Heavily blurred or rotated photos remain the main source of reading errors. [R: per-format numbers.]
- Kaggle forces a binary answer; production would add HOLD for human review (analysed, not built).

## 10. Reproducibility  [0.3 page]

- One command from PDFs to CSV: `uv run python -m panky.run --split test` [R: exact command on the final commit].
- Temperature 0, pinned model id, LLM answers cached by content hash, OCR text committed in `cache/ocr/`; a rerun
  reproduces the predictions hash in `eval/runs.csv`.
- Final commit [R], model revision [R], hardware and runtime [R], fresh-clone test (U4) [R].

## License

CC-BY-4.0, as for all Hack Apertus projects.
