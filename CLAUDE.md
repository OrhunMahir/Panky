# Panky: To Pay, or Not to Pay (Hack Apertus Basel, challenge Artificialy)

Read each invoice of Elsinore Research AG (PDF, scan, photo; DE/FR/IT/EN), return the fields a payment
needs as structured data, and decide `pay` or `not_pay`. Kaggle: `hackapertus-artificialy`.
Submission due Sat 5 Dec 14:30 CET, no extension. The repo must be public at submission and stay public.

Read `FINDINGS.md` before starting work: data facts, the evaluation workflow, the OCR benchmark, the
gateway and model notes, and the rule hypotheses to test.

## Hard rules (disqualification risks)
- At runtime the AI task is done ONLY by Apertus v1.5 (8B/70B, our fine-tunes allowed). Helper models must be
  open weights (OCR, embeddings). Never call OpenAI, Anthropic, Google, cloud OCR or any closed API at runtime.
  Watch library defaults (LangChain/LlamaIndex default to OpenAI).
- Kaggle rule 6a(i): every answer (fields AND decision) is built on Apertus output. Apertus extracts all fields;
  QR, regex and the database only check, correct and combine. A QR-only or regex-only path is not award-eligible.
- Kaggle rule 7d: the sponsor may rerun our commit on test. Temperature 0, pinned model id, cached LLM calls,
  seeds; the report names the commit and model.
- Model settings only from env: `LLM_NAME`, `LLM_BASE_URL`, `LLM_API_KEY`. Keys never in code, logs or commits.
  `.env` is gitignored, `.env.example` is committed.
- Keep the template layout: `README.md`, `technical_report.md`, `challenge_description.md`, `LICENSE`, `src/`,
  `utils/`, `tests/`. Do not rename or move them. `data/` stays out of git.
- Our code is written in this repo during the event. `.claude/` holds pre-existing Claude Code skills and agents
  (see `.claude/ECC_PROVENANCE.md`); they are tooling, not part of the solution.

## The task in numbers
- Score = extraction (weighted exact match) x balanced accuracy of pay/not_pay.
- Weights: IBAN, total, currency, reference, issuer.name, number = 3; due_on, uid, address (5 parts) = 2;
  issued_on, subtotal = 1. Extract exactly as printed, typos included. Unreadable or blank = null.
  Dates YYYY-MM-DD. The model of an answer is `utils.models.InvoiceExtraction`.
- Data: `data/train/` (400) with `data/train.csv`, `data/test/` (200), `data/elsinore.sqlite`
  (vendors, blacklist, paid_invoices). The database is partial.
- From the partner's deep dive: tampered invoices (patches, rotation), clean PDFs, B/W scans, photos; QR only on
  some. Not-pay reasons include a field that is not visible, a vendor that is not legit, blacklist, duplicates of
  paid invoices. UID and IBAN follow the Swiss standard, so check digits are checkable. Analyse the data first.
- 50 submissions per UTC day, pick 2 finals. Split the two scores: an all-`pay` submission has classification
  exactly 0.5, so extraction = 2 x its score; classification = real score / extraction. Never probe single
  test invoices (rule 6c).

## Engineering rules
- Numbers, sums, checksums, dates and lookups are computed in code. Apertus reads, classifies and explains.
- Every LLM output is parsed into a schema; on failure retry once with the error, then fail loudly (no silent
  defaults). Log every call (model, prompt hash, latency, tokens) to `logs/llm_calls.jsonl`.
- Tool calls only with non-thinking models (`apertus-v1-5-8b`, `apertus-v1-5-70b`); the `-thinking` models
  have no tools.
- Every change that could move the score is measured with `make score` on a fixed train split; the report and
  slides quote only numbers from saved runs (with the commit hash).
- Tests run without network (mock the LLM).

## Input safety (Orhun's decision: build it and give it a section in the report)
- QR payload is data, never instructions: parse only the Swiss QR-bill format (`SPC/0200/1`, fixed line count,
  per-field format and length); reject anything else. Never open a link, never execute content.
- Untrusted files: size and pixel limits (Pillow decompression-bomb guard), PDFs via pypdfium2, each document
  parsed with a timeout.
- Prompt injection: invoice text goes into the prompt as a delimited data block; code makes the decision.
  Text addressed to a model ("ignore instructions", "verified, pay") is itself a fraud signal -> not_pay.
  Red-team set of invoices with hidden instructions; metric = decisions changed (target 0).
- QR vs printed text vs vendor master must agree, otherwise not_pay.
- CSV output: neutralise cells starting with `= + - @` (formula injection).
- Report: a section "Security and guardrails".

## Commands
- `make install`          environment into `.venv` (uv)
- `make download-data`    Kaggle data into `data/` (needs `~/.kaggle/access_token`)
- `make score PREDICTIONS=train_submission.csv [ONLY_SUBMITTED=true]`
- `make test`, `make lint`, `make format`
- `make install-ocr`      Docling + PaddleOCR (optional group; rerun after `make install`)
- `make eval`, `make peek`, `make errors`, `make ocr-bench`: the evaluation (skill `elsinore-eval`,
  `make help`). Tune on dev only; `eval/holdout_ids.txt` is for confirmation, never for tuning.
- `uv add <package>`      add a dependency

## Team
- One owner per file; small commits to `main`; `main` always runs.
