# Findings: what we know so far

The context behind `CLAUDE.md`, for teammates and their coding agents. `CLAUDE.md` holds the hard rules,
the score weights and the input-safety rules; they are not repeated here. Sources: the Kaggle pages and
rules (read Fri 4 Dec), the partner's opening briefing, the template repo, and the team plan.
Anything marked **hypothesis** is unchecked against the data.

## 1. Setup for a teammate (once)

```shell
git pull && make install                 # environment into .venv
cp .env.example .env                     # then paste the team's gateway key into LLM_API_KEY
make download-data                       # needs your own Kaggle token in ~/.kaggle and the competition joined
make install-ocr                         # Docling + PaddleOCR, only if you run the OCR benchmark or OCR code
make test && make test-eval && make lint # all should pass
```

- Every `make` command loads `.env` (through `UV_ENV_FILE` in the Makefile). Outside make, run
  `uv run --env-file .env python ...`.
- `make install` removes the OCR group again (uv syncs exactly), so rerun `make install-ocr` after it.
- **Mac, `No module named 'evaluation'` (or `'utils'`)** from `make eval`, `make peek` or a script: macOS
  marked the environment's `.pth` files as hidden, and Python 3.13 skips hidden `.pth` files, so `src/`
  and the repo root drop off the import path. Seen Fri 4 Dec on a repo inside `~/Documents`, which
  syncs to iCloud. Check with `ls -lO .venv/lib/python3.13/site-packages/*.pth` ("hidden" in the flags
  column is the problem), fix with `chflags nohidden .venv/lib/python3.13/site-packages/*.pth`. If it
  comes back after `make install`, clone the repo outside iCloud-synced folders (e.g. `~/code/`).
- Codex, Cursor and other agents don't read `CLAUDE.md` on their own: point them at it and at this file.

## 2. The data (checked on the downloaded files)

- `data/train/`: 400 PDFs. `data/train.csv` holds `id, extraction, disposition`: **232 not_pay, 168 pay**
  (58% / 42%). `extraction` is the `InvoiceExtraction` JSON.
- `data/test/`: 200 PDFs. `data/submission.csv` is the format (same three columns).
- **About 90% have no text layer** (page 1 has under 20 characters of text): train 358 image / 42 digital,
  test 182 / 18. So OCR is the main path, not a fallback. **Most invoices run over several pages**:
  train 55 × 1 page, 289 × 2, 54 × 3, 2 × 4; test 24 / 140 / 32 / 4. Read every page.
- `data/extraction.schema.json`: top-level fields `number, issued_on, due_on, currency, issuer, subtotal,
  total, payment`. The nested parts are in `utils/models.py`.
- `data/elsinore.sqlite`, three tables:
  - `vendors` (140 rows): `vendor_key, uid (unique), name, iban, street, house_number, zip, city, country`
  - `blacklist` (20 rows): `name, uid, iban, reason`
  - `paid_invoices` (632 rows): `vendor_key, invoice_number, issued_on, total, currency (CHF|EUR), paid_on`
- From the briefing: the database is partial ("vendors that provide services, not all of them"). The
  generator is template-based, with no model involved. Formats are clean PDFs (few), black-and-white scans,
  and poor-quality photos. Some invoices are tampered (patches, rotation). Only some carry a QR code.
  Names are fictitious, but UIDs and IBANs follow the Swiss standard, so check digits work.
- The rulebook is "gone": the training labels show which invoices were refused, never why. Examples the
  partner gave: a field that isn't visible, a vendor that isn't legit. Their advice, repeated: analyse
  the data first, explain every not_pay, and don't hope the model figures it out.

## 3. How we measure: the `elsinore-eval` skill

Every teammate's Claude loads `.claude/skills/elsinore-eval/` on its own when asked "did it help?", to
score something, to compare OCR engines, or before a Kaggle upload. To call it directly, type
`/elsinore-eval`. The code is in `src/evaluation/`; `make help` lists the targets.

- **Splits:** `eval/holdout_ids.txt` holds 100 training invoices (stratified by disposition, seed 42),
  committed Fri 4 Dec. **Never tune on them, never look at them during error analysis.** The other 300
  (dev) are for tuning. `make split-ids SPLIT=dev` prints the ids to run on.
- **Score and log:** `make eval PREDICTIONS=out/dev.csv SPLIT=dev CHANGE="what changed" RUN_SECONDS=60`.
  It uses Kaggle's own scorer (`utils/`), appends a row to `eval/runs.csv` (commit, model, change,
  extraction, decision, product, false pays, false refusals, per field and per format) and prints the
  table against the previous best. `eval/runs.csv` merges by union, so everyone can append without conflicts.
- **Work in progress:** `make peek` scores without logging. `make errors PREDICTIONS=... [FIELD=total]`
  lists each wrong field and decision on dev, truth next to prediction.
- **Keep a change** when dev improves and the holdout doesn't drop. Run the holdout only to confirm.
- **For the report:** `make history SPLIT=holdout` prints the run log as a markdown table. The brief
  calls the evaluation procedure "the most important metric", so this log is the report's evaluation section.

## 4. Checking the PDFs: the OCR benchmark (part of `elsinore-eval`, see its `ocr-bench.md`)

The question it answers: for each training invoice and field, does the correct value appear anywhere in
an engine's text? That is the ceiling any extraction on top of that engine can reach. It also splits every
extraction error into "OCR missed it" and "Apertus copied it wrong".

```shell
make install-ocr                                              # once
make ocr-bench ENGINES=pdftext,docling,paddle LIMIT=50        # on dev originals
make degrade SPLIT=dev LIMIT=50                               # rotated, stained, struck-out copies
make ocr-bench ENGINES=pdftext,docling,paddle LIMIT=50 DEGRADED=1
```

- **Engines:** `pdftext` (the PDF's text layer, pdfplumber), `docling` (Docling + RapidOCR, MIT),
  `paddle` (PaddleOCR, Apache), `apertus` (Apertus vision through the gateway: needs `.env`, untested).
  An engine that is missing stops with its install command.
- **Output:** `eval/ocr_bench/results.md`, with tables of engine × field and engine × format plus seconds
  per page. OCR text is cached in `eval/cache/` (gitignored).
- **First results (fake invoices, Mac CPU, degraded pages):** Docling found 83% of the values at about
  0.7 s/page. PaddleOCR found 100% at about 12.5 s/page, rotated pages included. Docling missed the
  rotated pages, so the pipeline needs an orientation fix before OCR. Docling's first run downloads its
  models (about 8 minutes).
- **First look at the real data (only 5 dev invoices, Fri 4 Dec):** all 5 are images, so `pdftext` found
  nothing. Docling's weighted ceiling is 85.8% at about 9.5 s per page. It found every number, total,
  IBAN and address part, but **`issuer.uid` in none of the 5**: find out why (how the UID is printed, or
  normalisation) before blaming the model. Five invoices decide nothing: run `LIMIT=50` with `paddle` too.
- Python is pinned to 3.13 (`.python-version`) because PaddleOCR has no 3.14 build.
- Once an engine wins, move it from the `ocr` group to the main dependencies so `make install` gives the
  judges a working pipeline.

## 5. Model and gateway

- Gateway: `https://gateway.keera.ch/api/v1`, OpenAI-compatible, runs at CSCS in Switzerland. Model ids:
  `apertus-v1-5-8b`, `apertus-v1-5-70b`, `apertus-v1-5-70b-thinking`. We need the team key from the
  organisers. The Kaggle rules allow "self-hosted or through the inference API that Hack Apertus provides".
- **8B vs 70B, decision pending:** run both on the same 50 dev invoices with the same prompt, then compare
  extraction score, per-field scores and seconds per invoice. Use the 70B if it is clearly better and can
  finish all 600 invoices comfortably, otherwise the 8B. `.env.example` defaults to the 8B for fast
  development runs. Thinking models have no tool calls; use them only as an optional second opinion on
  invoices that fail every check. Record the decision as an ADR (`ecc-architecture-decision-records`).
- **Shared gateway** (about 150 hackers): cache every answer by file hash plus prompt version
  (`ecc-content-hash-cache-pattern`), read the `X-RateLimit-Remaining-Requests` and
  `X-Keera-Budget-Remaining` headers, and run the full 600-invoice pipeline early, not on Saturday morning.
- **Smoke test, once the key works:** a plain chat call on both models; `response_format` with a JSON
  schema (fallback: prompt-only JSON plus Pydantic validation with one retry); `logprobs: true,
  top_logprobs: 20` (fallback: run 3 times, re-read the fields that disagree); one invoice page as a base64
  image (fallback: OCR does all the reading); 10 parallel requests without 429/402.
- **Offline:** the 8B 4-bit MLX build runs text-only on a 16 GB Mac at about 19 tokens/s. Images need a
  Mac with 24 GB or more (8-bit build). The 70B doesn't fit on our laptops.

## 6. The design: "Apertus reads, code decides"

`PDF → orientation fix → open OCR text → Apertus fills InvoiceExtraction (prompt with
model_json_schema()) → code checks → rules + database → pay / not_pay with a reason`

- Apertus extracts every field (Kaggle rule 6a(i), see `CLAUDE.md`). Code validates: IBAN mod-97, UID
  check digit, total = subtotal + VAT, dates as YYYY-MM-DD. A failed check triggers a second read (the 70B
  or the thinking variant, or Apertus vision on a crop). Copy values exactly as printed, typos included:
  a wrong total is still the right extraction, and whether to pay it is the other question.
- **Find the refusal rules first, with code only (hours 1–3).** Compare every not_pay in dev with the
  database. Each rule becomes a function that returns a reason, measured for precision and recall on dev.
  **Hypotheses to test**, none confirmed yet:
  - vendor unknown (UID not in `vendors`); vendor or UID or IBAN in `blacklist`
  - IBAN differs from the vendor's IBAN on file ("new IBAN for a known supplier" is the classic fraud)
  - duplicate of a row in `paid_invoices` (same vendor and number, or same amount and date)
  - total ≠ subtotal + VAT; VAT rate not 8.1 / 2.6 / 3.8% (7.7% is a flag only for service dates in 2024
    or later); invalid UID or IBAN check digit; due date before issue date
  - a required field not visible (null) — named in the briefing
  - QR-code IBAN ≠ printed IBAN; QR-IBAN (IID 30000–31999) without a QR reference
  - the database is partial, so test invoice-only signals too: wording ("urgent, CFO approved"), text
    addressed to a model, totals that don't add up
- Apertus judges only what rules can't (does the wording read like a scam?). The LLM never holds the
  payment decision on its own.
- **Reproducible:** one command from PDFs to CSV, temperature 0, pinned model id, cached answers, model
  name and prompt version logged. Artificialy may rerun our commit; a score the rerun doesn't closely
  reproduce can be disqualified.
- Libraries: `python-stdnum` (IBAN, CH UID, ISO 11649), `zxing-cpp` (QR reading), `pdfplumber`, Docling.

## 7. Stack and licences

| Layer | Use | Avoid |
|---|---|---|
| PDF and OCR | pdfplumber (MIT), Docling (MIT), PaddleOCR (Apache) | Marker, Surya, Chandra (OpenRAIL weights), MinerU (AGPL), PyMuPDF in shipped code (AGPL) |
| OCR's role | transcribe text only; Apertus extracts the fields | a VLM-OCR model doing the extraction (the jury would say Apertus isn't doing the task) |
| Structured output | Pydantic `InvoiceExtraction`, JSON schema in the prompt | |
| Demo UI | Streamlit: invoice image on the left, fields, checks and decision with its reason on the right | |
| Serving (target) | vLLM with `--tool-call-parser apertus`; MLX or llama.cpp for the laptop demo | text-generation-inference (archived) |

- Kaggle requires open-source code in the pipeline to use an OSI licence with no commercial limits.
- LangChain and LlamaIndex default to OpenAI: set Apertus explicitly or don't use them. A sovereignty
  check should search for closed endpoints (`api.openai.com`, `anthropic`, `cohere`, ...), not for the
  `openai` package, which is just the client for the gateway.

## 8. Kaggle rules that bite

- 50 submissions per UTC day (the count resets at 01:00 Swiss time); the partner said they can raise it.
  Each upload is scored on a secret public half (about 100 invoices). Pick **2 final submissions**; the
  better private score counts. Mark the best holdout run plus a safer one.
- Upload only at milestones; measure locally. The all-`pay` trick for splitting the two scores is in
  `CLAUDE.md`.
- Never label or answer test invoices by hand. Never use submissions to find single test answers. Share
  no code outside the team. Closed models may help with coding, never with annotating data.
- Up to 5 members, each registered individually, then joined to the Kaggle team.

## 9. Deliverables (Sat 5 Dec, 14:30, no extension; aim to click Submit by 14:10)

- Public repo in the template layout that runs end-to-end from a fresh clone.
- `technical_report.md` plus `<TeamName>_Report.pdf` in the repo root, 6 pages at most: architecture and
  data flow showing no data leaves the premises, guardrails and context restriction, every model used
  with its version **including the Claude models we coded with**, the commit and model revision of the
  final submission, and the evaluation log.
- A demo video of 2 minutes at most (link in the Demo field of `technical_report.md`) and a deck of 10
  slides at most, as a PDF (`ecc-frontend-slides`, `ecc-ui-demo`).
- What the partner judges beyond the leaderboard: Apertus gives the answers, reproducibility, automation
  (PDF to CSV, no manual step), code quality ("a pipeline, not a notebook"), evaluation beyond the two
  scores (per field, language and format), and trade-offs.

## 10. Ideas for the creative part (only once the core score stands)

- **The clerk's handbook:** rebuild the departed employee's rules from the 400 decisions; Apertus writes
  them up in DE/FR/IT/EN, each with an example invoice and how often it holds.
- **Straight-through rate at zero errors:** "x% processed automatically with no mistakes on the holdout;
  the rest go to a human with the reason", with a slider trading automation against errors.
- **Live fraud red-team:** a judge picks a fraud type, Apertus generates that invoice, and the pipeline
  catches it with the reason highlighted.
- Cheap extras: a determinism meter (rerun gives an identical CSV hash), counterfactual reasons ("would
  be pay if the IBAN matched"), an error browser over the holdout, a score table per language and format.

## Open questions

- The team's gateway key and the smoke-test results.
- What the database is missing, in the partner's words (ask in Discord).
- The OCR engine and the model, decided by numbers on the real data (sections 4 and 5).
