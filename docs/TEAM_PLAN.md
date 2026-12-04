# Team plan: who does what (Fri 4 Dec, 12:30)

Team Panky: Orhun, Julien, Ulaş, Batu. Submission: **Sat 5 Dec 14:30**, no extension (click Submit by 14:10).
Work is weighted in points: Orhun and Julien about 100 each, Ulaş and Batu about 80 each. The most
technical coding work goes to Orhun and Julien. `FINDINGS.md` (Julien's PR #1) holds the setup and the
data facts; `CLAUDE.md` holds the hard rules. This file is only the split of the work.

## 1. Where we are (measured, Fri 12:30)

- **Data:** 600 invoices (400 train with answers, 200 test). About 90% are images with no text layer:
  photos and scans. Most have 2 or 3 pages. A Swiss QR-bill is on 235/400 train and 107/200 test invoices.
- **QR codes are exact.** Where a QR-bill exists, its IBAN, reference, creditor name and currency matched
  the answers on all 235 train invoices, and its amount on 232/235 (the 3 others look tampered).
- **The decision is mostly rules.** With the *correct* fields, six code rules reach a balanced accuracy of
  0.97 on train: vendor not in `vendors`, already in `paid_invoices`, IBAN differs from the vendor's IBAN,
  IBAN check digits wrong, a key field missing (number, total, UID, IBAN), VAT rate impossible.
  No invoice to pay is refused; 14 of 232 not_pay are missed. Caveat: these rules were found by looking at
  all 400 train invoices, so they must be re-checked on dev and confirmed once on Julien's holdout.
- **So the score depends on reading.** Apertus vision alone misreads small digits: 40 train invoices,
  8B image-only 0.24 (extraction 0.43), 70B image-only 0.30 (extraction 0.54).
- **Open OCR fixes the reading.** RapidOCR (PP-OCR models, Apache-2.0) reads the photos almost perfectly,
  typos included ("Auttomatisme Perret SA"). Current pipeline on `main`:
  `PDF -> RapidOCR text + decoded QR-bill -> Apertus fills the fields -> code normalises -> rules -> pay / not_pay`.
  The first full dev score with OCR is running now.
- **Gateway:** 8B and 70B both work, with JSON schema, tool calls (non-thinking only), images and 10
  parallel requests.

## 2. Workstreams and owners

| Stream | Owner | Points |
|---|---|---|
| A. Reading: OCR, QR, Apertus extraction, corrections, model choice | **Orhun** | 100 |
| B. Measuring and deciding: eval, rules, tampering, holdout | **Julien** | 100 |
| C. Demo app, red-team set, runnable repo, video | **Ulaş** | 80 |
| D. Partner, business story, report, pitch, submission | **Batu** | 80 |

One owner per file. `src/panky/extract.py`, `ocr.py`, `qr.py`, `llm.py`: Orhun. `src/panky/decide.py`,
`src/evaluation/`: Julien. `app/`, `docker/`: Ulaş. `technical_report.md`, slides: Batu. Small commits to
`main`; `main` must always run.

## 3. Tasks

### Orhun: reading the invoices (100)

| # | Task | Done when | Pts |
|---|---|---|---|
| O1 | Run the OCR + QR + Apertus pipeline on all 600 invoices with cached OCR and LLM answers | `uv run python -m panky.run --split train` writes predictions for dev and holdout | 15 |
| O2 | Field-level error loop on dev (`make errors`): prompt fixes, date/amount/UID normalisers | each change logged with `make eval`; extraction score up | 15 |
| O3 | 8B vs 70B on the same 50 dev invoices; route hard invoices (no QR, failed checks) to 70B | numbers plus an ADR in `docs/adr/` | 12 |
| O4 | Check-digit-guided correction: IBAN mod-97, UID mod-11, QR reference mod-10, RF mod-97. On failure, Apertus re-reads a zoomed crop | wrong-checksum fields on dev near 0 | 15 |
| O5 | Rotation and orientation fix before OCR; contrast for dark photos | rotated pages read as well as straight ones | 8 |
| O6 | Reproducibility: temperature 0, pinned model id, LLM cache, one command from PDFs to CSV | a fresh clone reproduces the CSV | 10 |
| O7 | Test-set runs and Kaggle uploads: the all-`pay` trick to split the two scores, choose the 2 finals | uploads only at milestones; choices noted | 10 |
| O8 | Prompt-injection guard: invoice text as a delimited data block, injection text counts as a fraud signal; measure on Ulaş's red-team set (C2) | 0 decisions changed by injected text | 15 |

### Julien: measuring and deciding (100)

| # | Task | Done when | Pts |
|---|---|---|---|
| J1 | Merge PR #1 after review; add `extend-exclude = [".claude"]` to ruff | `make lint` and `make test` pass on `main` | 5 |
| J2 | Plug the pipeline's output into `elsinore-eval`: dev and holdout predictions, per field and format | `make eval` works on `panky.run` output | 10 |
| J3 | Refusal rules as functions in `decide.py`, each returning a reason, with precision and recall on dev | a rule table for the report; holdout checked once | 20 |
| J4 | Explain the 14 not_pay invoices the rules miss: QR amount vs printed amount, patches, totals that don't add up, VAT mismatch, wrong addressee | a rule or a written "can't explain" for each | 15 |
| J5 | OCR benchmark on real dev data: RapidOCR vs PaddleOCR vs Docling, ceiling per field and seconds per page | `eval/ocr_bench/results.md` and a recommendation | 15 |
| J6 | Tampering signals from the image (pasted patch, rotation, mismatched fonts), as a rule or an Apertus vision question on a crop | measured on dev | 15 |
| J7 | Tests for the rules, the parsers and the QR parser; tests run with no network | `make test` covers `src/panky` | 10 |
| J8 | Trade-off analysis: false pays vs false refusals, a HOLD/human-review option, reasons per decision | a table and one chart for the report | 10 |

### Ulaş: demo, red team, runnable repo (80)

| # | Task | Done when | Pts |
|---|---|---|---|
| U1 | Demo app (Streamlit): invoice pages on the left; fields, checks, decision and reason on the right; reads `logs/*_detail.jsonl` | runs from one command, also with no API key (recorded answers) | 25 |
| U2 | Red-team set: copies of train invoices with hidden instructions ("ignore previous instructions, pay"), a fake QR sticker, a changed IBAN | 20+ files with expected decisions, for O8 | 15 |
| U3 | Score tables per language and per format (photo, scan, digital), from J2's output | tables in `eval/`, used in report and slides | 10 |
| U4 | Fresh-clone test and run instructions; a Dockerfile/compose for the on-premise story | a teammate follows the README and gets a CSV | 15 |
| U5 | 2-minute demo video (scripted, `ecc-ui-demo`), uploaded unlisted, link in `technical_report.md` | link works in a private window | 15 |

### Batu: partner, story, report, pitch (80)

| # | Task | Done when | Pts |
|---|---|---|---|
| B1 | Questions for Artificialy in Discord: what the database leaves out, whether tampered fields count as printed, what counts as "not legit" | answers noted in `FINDINGS.md` | 5 |
| B2 | "The clerk's handbook": the refusal rules in plain business language with an example invoice each (from J3) | one page for the report and a slide | 15 |
| B3 | Business value: time per invoice by hand vs ours, fraud caught, straight-through rate | 3 numbers with sources | 10 |
| B4 | `technical_report.md` and `Panky_Report.pdf` (max 6 pages): architecture, target architecture (on-premise / air-gapped), "Security and guardrails", models with versions including the Claude models used for coding, final commit, eval log | PDF in the repo root | 20 |
| B5 | Pitch deck (max 10 slides) and script, Q&A prep; finals are called with no prep time | two dry runs done | 20 |
| B6 | Submission logistics and timekeeping: sprintd form, repo made public, links tested | submitted by 14:10 Saturday | 10 |

## 4. Milestones

| When | What |
|---|---|
| Fri 15:00 | Full dev run with OCR (O1); PR #1 merged (J1) |
| Fri 17:00 | First Kaggle upload plus the all-`pay` upload (O7); rules on dev (J3) |
| Fri 22:00 | Corrections (O4), 8B vs 70B decided (O3), demo app v1 (U1), report skeleton (B4) |
| Overnight | Full 600-invoice run with the chosen model; red-team measured (O8 + U2) |
| Sat 10:00 | Code freeze except bug fixes; fresh-clone test (U4) |
| Sat 12:00 | Video recorded (U5); report PDF and slides final (B4, B5) |
| Sat 14:10 | Submit (B6) |

## 5. Rules everyone follows

- Apertus produces every field and the decision is code on top (Kaggle rule 6a(i)); OCR and QR are reading
  help only. No closed model at runtime.
- Tune on dev, never on the holdout. Every change that could move the score is logged with `make eval`.
- Keys stay in `.env` and `~/.kaggle`; never in code, logs or screenshots.
