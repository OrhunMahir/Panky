# Deployment, latency, cost and pitch: answers to Artificialy's questions

Written Fri 4 Dec 2026, evening, against `main` e0d980d. Answers the organisers' message ("How would your solution
be used in practice? ... Can you sell your solution?") for both judging rounds.

> **Superseded for the submitted pipeline (5 Dec):** the numbers below are for the single-reading pipeline of
> 4 Dec. For C12 (three OCR readings + Qwen3-VL-32B transcription) see `docs/JUDGING_TECHNICAL.md` and
> `docs/JUDGING_STORY.md`.

Every number is tagged:
- **[measured]**: from a saved run or log, with its source.
- **[estimate]**: computed from measured parts or public data; the assumption is written next to it.

Where a number still needs a run, the command that measures it is given.

## Short answers (for the Q&A)

| Question | Answer |
|---|---|
| Used how? | An inbox for supplier invoices: every invoice comes back with its payment fields and pay / not pay **plus the reason in clerk language**. A clerk approves the clean ones in a click and works only the refused ones. |
| VRAM? | 70B: about 144 GB in BF16 (2 × 80 GB GPUs), about 72–78 GB in FP8/INT8 (1 × 80 GB), about 36–39 GB in 4-bit. 8B: about 18 GB in BF16 (1 × 24 GB GPU). OCR needs no GPU. **[estimate, from the public model cards]** |
| Latency, one document? | About **15 s** for a typical 2-page invoice from an empty cache: OCR about 7 s on 4 CPU cores **[measured]** plus about 1.7 Apertus 70B calls at 4.7 s mean **[measured]**. The sum is an **[estimate]**; a one-document run that measures it is given below. |
| 1,000 documents per hour? | **Yes.** The gateway side has been measured at about 1,460 invoices per hour end to end and about 3,200 per hour for the Apertus part, with 8 parallel requests **[measured]**. OCR is the bottleneck and scales with CPU cores: about 490 documents per hour per 4 cores, so 1,000 per hour needs about 8–10 cores **[estimate]**. |
| Cost per document? | Compute: well under 1 Rappen per invoice when a GPU is shared or runs in batches **[estimate]**. The clerk's manual handling costs about CHF 9 per invoice (PostFinance). |
| Can it be sold? | Yes: to Swiss SMEs' accounts-payable teams and fiduciaries (Treuhand), on premise or on Swiss sovereign cloud, priced per invoice well below the CHF 9 manual cost. See section 7. |

## 1. How it would be used in practice

**Who works with it.** The accounts-payable clerk who today opens every PDF, types the IBAN, amount and reference
into the ERP, looks the supplier up and checks whether the invoice was already paid. Also their manager (who signs
the payment run) and the auditor (who asks why something was paid).

**The day with Panky.**
1. Invoices arrive by e-mail, scan or upload into a folder or inbox. Panky reads each one (PDF, scan, phone photo;
   DE/FR/IT/EN).
2. For each invoice the clerk sees the fields a payment needs, next to the page, and a line such as
   "not_pay: IBAN differs from the one on file" or "pay: known supplier, account on file, not paid before, VAT adds
   up".
3. Clean invoices are approved in bulk after a quick look. The clerk spends their time on the refused ones, where a
   reason is already written down: call the supplier about the new IBAN, onboard a new supplier, reject the
   duplicate.
4. The approved fields go out as a payment file (in production: ISO 20022 pain.001 for the bank, or the ERP's
   import).

**What it makes easier.**
- No typing of IBANs and QR references: the error-prone part. Check digits (IBAN mod 97, UID mod 11, QR mod 10,
  RF mod 97) are verified on every invoice.
- Every invoice is checked against the vendor master, the blacklist, the paid history and the VAT arithmetic, every
  time, including at 5 pm on a Friday. The usual fraud ("our bank details have changed") is caught by the
  IBAN-on-file rule.
- Every decision has a reason a person can read and an auditor can check. Apertus reads; code decides. Invoice text
  cannot talk the system into paying (red team: 27 of 28 tampered invoices decided right, all 24 attacks refused
  **[measured, `eval/redteam/`]**).
- It fails safe: a page it cannot read is refused, not paid (damaged copies: 16 false refusals to 1 false pay
  **[measured, report §4.4]**).
- Sensitive data stays in the company: supplier bank details never leave the building in the on-prem setup.

Business case in numbers (20,000 invoices a year, assumptions in `docs/BUSINESS_VALUE.md`): about 2,150–2,450 clerk
hours, CHF 130,000–148,000 a year **[estimate]**.

## 2. Deployment

### 2.1 Three variants, same code

Only `LLM_BASE_URL` changes between them (`src/panky/llm.py`, OpenAI-compatible API).

| Variant | Apertus runs on | OCR / QR / rules run on | Data leaves the company? | Status |
|---|---|---|---|---|
| A. Swiss sovereign cloud | A Swiss-hosted Apertus endpoint (during the event: Keera gateway at CSCS) | Customer's server or laptop, CPU | Only OCR text to a Swiss endpoint | **Used for all our runs** |
| B. On premise | Customer's GPU server with the swiss-ai vLLM image | Same server, CPU | No | `docker/compose.yml` (8B only today, see gap 6) |
| C. Air-gapped | As B, with weights and OCR models copied in once | Same | No, no internet at all | OCR models are bundled in the image (`docker/Dockerfile` loads them at build time) |

Components: RapidOCR with PP-OCRv6 (ONNX, CPU, Apache-2.0), zxing-cpp for QR, pypdfium2 for rendering, SQLite for
the company records, Apertus via vLLM. No closed API anywhere at runtime (report §8).

### 2.2 How much VRAM

Apertus v1.5 is published in BF16 (`swiss-ai/Apertus-v1.5-70B`, `-8B` on Hugging Face). The model pages list
about **72B** parameters for the 70B and about **9B** for the 8B (the 8B page counts the vision and audio parts).
Weights need about 2 bytes per parameter in BF16, 1 in FP8/INT8 and 0.5 in 4-bit, plus room for the KV cache.

| Model | Precision | Weights | GPU setup that fits | Source |
|---|---|---|---|---|
| 70B | BF16 | about 144 GB (about 157 GB with activations and KV at 4k context) | 2 × 80 GB (A100 / H100), or 1 × MI300X 192 GB | **[estimate]** params × 2 bytes; Spheron GPU guide |
| 70B | FP8 / INT8 | about 72–78 GB | 1 × 80 GB (tight) or 1 × H100 NVL 94 GB / H200 141 GB | **[estimate]**, Spheron GPU guide |
| 70B | 4-bit | about 36–39 GB | 1 × 48 GB (L40S, RTX 6000 Ada) or 2 × 24 GB | **[estimate]**, Spheron GPU guide |
| 8B | BF16 | about 16–18 GB | 1 × 24 GB (L4, A10, RTX 4090) | **[estimate]** params × 2 bytes |
| 8B | 4-bit (MLX) | about 5 GB | a 16 GB Mac (text only) | **[measured]** FINDINGS.md §5: about 19 tokens/s on a 16 GB Mac |

Notes:
- **Context is short.** Our prompts are about 1,600–1,900 tokens and answers about 150–175 tokens
  **[measured, `logs/llm_calls.jsonl`, 1,303 70B calls and 3,097 8B calls]**. A `--max-model-len` of 8k–32k is
  plenty (our compose file uses 32,768), so the KV cache is small. The model card's example (TP 4, 262k context) is
  sized for long context, not for us.
- **Quantised 70B is untested by us.** All our scores are from the BF16 model on the gateway. A 4-bit or FP8
  deployment must be re-measured on dev before use (`make eval`).
- **8B-only deployment is the cheap option:** one 24 GB GPU. Measured trade-off on the same pipeline: 8B dev 0.960 /
  holdout 0.971 against 70B + 8B fallback 0.971 / 0.977 (commit 95c21b8, report §3) **[measured]**. The later rule
  improvements were measured with the 70B only.
- **OCR needs no GPU.** RapidOCR runs on CPU (ONNX Runtime).

### 2.3 Hardware for the reference setup

For 1,000 documents per hour on premise **[estimate]**:
- 1 GPU server with 2 × 80 GB (70B BF16), or 1 × 80 GB with FP8 weights after a dev re-measure.
- 8–16 CPU cores for OCR (section 4), on the same server or a separate one.
- No internet needed after setup.

For a company with 20,000 invoices a year (about 80 a day), a dedicated 70B server is oversized: a single 24 GB GPU
with the 8B, a nightly batch on rented GPUs, or a Swiss sovereign API (variant A) are the economical choices
(section 6).

## 3. End-to-end latency for one document

### 3.1 What is measured

| Step | Time | Source |
|---|---|---|
| Render a page (pypdfium2, scale 3) | 0.05 s per page | **[measured]** 12 red-team PDFs (25 pages, re-rendered dev invoices), cloud container with 4 vCPU, Fri 4 Dec 21:50 CET |
| OCR a page (RapidOCR PP-OCRv6 small, every line read twice) | 3.5 s per page | same run |
| OCR a document (render + OCR, all pages) | 7.4 s mean, 12.2 s max, 2.1 pages per document | same run |
| One Apertus 70B call (gateway) | 4.7 s mean, 3.3 s median, 9.4 s p90, 24 s p99 | **[measured]** `panky-reading/logs/llm_calls.jsonl`, 1,303 calls, Fri 4 Dec |
| One Apertus 8B call (gateway) | 1.9 s mean, 2.1 s median, 2.9 s p90 | same log, 3,097 calls |
| Apertus answers per invoice | about 1.7 (1,034 cached answers for 600 invoices) | **[measured]** `cache/llm/` on `main` |
| Read-again step (only when an invoice would be refused for a reading reason) | a second OCR at scale 4.5 plus one Apertus question | not timed separately |

### 3.2 One document, end to end

**About 15 s for a typical invoice from an empty cache [estimate]:** OCR 7.4 s + 1.7 × 4.7 s of Apertus 70B
(calls of one invoice run one after the other) = about 15.5 s. With median call times it is about 13 s; a slow
invoice (3 pages, p90 calls, read-again step) can take 30–40 s. With the 8B only: about 7.4 + 1.7 × 1.9 = **about
11 s [estimate]**.

Where the time goes: about half OCR, half Apertus. The OCR side gets faster with more cores per document, with
pages OCR'd in parallel, or on a GPU (ONNX Runtime GPU). The Apertus side gets faster with a local GPU (no network
round trip, no shared gateway queue).

**To measure it** (on the Mac, after the final is frozen; not run tonight because Julien's final run uses the
machine): one invoice at a time, from empty caches, in a scratch copy of the repo:

```shell
cp -r ~/Developer/hackathon/Panky /tmp/panky-latency && cd /tmp/panky-latency && rm -rf cache/ocr cache/qr cache/llm
time uv run python -m panky.run --split test --limit 20 --workers 1 --out /tmp/latency.csv
# seconds per document = real time / 20; per-call times are appended to logs/llm_calls.jsonl
```

Earlier numbers in our docs ("about 2.5 s per invoice", "about 1 s per invoice") are **throughput with 8 invoices in
parallel**, not the latency of one document (gap 4 below).

## 4. Can it handle 1,000 documents per hour?

1,000 documents per hour is one document every 3.6 s on average. Invoices are independent, so this is a throughput
question: parallel workers (`panky.run --workers N`, default 8).

| Part | Measured capacity | Source | For 1,000 / h |
|---|---|---|---|
| Whole pipeline on the gateway, 8 workers | 2.46 s per invoice, about **1,460 / h** | **[measured]** `eval/runs.csv`, commit 1bf5cc4, 70B route, holdout 100 (OCR cache state not recorded) | Yes |
| Apertus 70B part, 8 parallel requests, empty LLM cache | 1.12 s per invoice, about **3,200 / h** | **[measured]** ADR 0001, 50 dev invoices (older pipeline, about 2.2 calls per invoice) | Yes, 3× headroom |
| OCR on 4 CPU cores | 7.4 s per document, about **490 / h** | **[measured]** section 3.1 | Needs about 8–10 cores **[estimate]**, linear scaling assumed |
| Apertus tokens per hour at 1,000 / h | about 2.7 M prompt + 0.25 M completion tokens (750 + 70 tokens/s) | **[estimate]** 1.7 calls × measured tokens per call | Small load for one vLLM server on 2 × H100 **[estimate]** |

**Answer: yes**, with 8 parallel workers on the gateway today (measured about 1,460 per hour), and on premise with a
GPU server for Apertus and 8–16 CPU cores for OCR **[estimate]**. To scale further: more OCR workers (they share
nothing), several vLLM replicas, the 8B for the easy invoices.

Assumptions: invoices of about 2 pages like the test set; the Apertus server is not shared with other heavy users
(the event gateway was shared by about 150 hackers, so our gateway numbers are conservative); OCR scales about
linearly with cores (not measured beyond 4).

**To measure throughput on the final code** (after the freeze): the same scratch copy as in 3.2, with
`--workers 8` and `--limit 100`, then 100 / real time × 3,600 = documents per hour.

## 5. Extensions and optimisations

Already analysed or measured, ready to build:
- **HOLD for a human** instead of a binary answer: on dev 16.3% of invoices would go to a clerk, none of them a good
  invoice, and the rest are decided at balanced accuracy 0.976 **[measured, analysis J8]**.
- **Quarter-turn guard** for pages scanned sideways: damaged copies 0.9235 → 0.9845, clean dev unchanged
  **[measured, `docs/stream_d/B10_reading_ideas.md`]**.
- **Stronger OCR (PP-OCRv6 medium):** being tested tonight. About 2.5× the OCR time per page **[estimate, public
  benchmarks]**; take it only if dev and holdout both improve.

Product features:
- **E-invoices first:** Swiss QR-bill, eBill, ZUGFeRD / XRechnung and Peppol invoices carry structured data, so OCR
  and most Apertus calls can be skipped for them; Apertus still checks the visible page.
- **Payment file out:** approved invoices as ISO 20022 pain.001 for the bank, or as an ERP import (Abacus, Bexio,
  SAP).
- **Supplier onboarding:** a new supplier is refused today by design; the refusal starts an onboarding task
  (UID check in the public UID register, IBAN confirmation by phone).
- **Learning from the clerk:** each clerk correction becomes a labelled example; a fine-tuned 8B could take over
  more of the 70B's questions.

Speed and cost:
- OCR pages of one document in parallel, or on a GPU: the largest share of single-document latency.
- Batch Apertus requests in vLLM (continuous batching) on premise: the throughput per GPU rises with parallel
  invoices.
- Ask the 70B only when the 8B's reading fails a check (`LLM_ROUTE=hard` exists; measured within noise of `all`
  on dev at the time, ADR 0001).
- Cache by document hash: a re-sent invoice costs nothing.

## 6. Cost per document

| Setup | Compute cost per invoice | Assumption |
|---|---|---|
| 70B BF16 on rented 2 × H100, fully used at 1,000 / h | about USD 0.006 | USD 5.72 per hour for 2 × H100 (Spheron list price, Dec 2026) **[estimate]** |
| Same, at the measured gateway rate of about 3,000 / h for the Apertus part | about USD 0.002 | **[estimate]** |
| 20,000 invoices a year as a nightly batch on rented GPUs | about 20 GPU-server hours a year, about USD 115 a year | 1,000 / h **[estimate]** |
| 8B on one owned 24 GB GPU, on premise | hardware in the low thousands of CHF, once; power | **[estimate]** |
| Clerk, by hand | about CHF 9 per invoice (9 minutes at CHF 60 / h) | PostFinance worked example, see `docs/BUSINESS_VALUE.md` |

Compute is two to three orders of magnitude below the clerk's cost. What costs money in practice is integration,
support and the human review of refused invoices, not the model.

A 70B server running 24/7 for 20,000 invoices a year would be idle most of the time (about USD 50,000 a year at the
list price above for about USD 2.50 per invoice **[estimate]**), so small customers should use the 8B on one GPU,
nightly batches or a shared Swiss endpoint.

## 7. Can it be sold?

**Customers.**
1. Swiss SMEs with an in-house AP team (a few hundred employees, tens of thousands of invoices a year).
2. Fiduciaries / Treuhand offices that book invoices for many small clients: high volume, many suppliers, and they
   carry the liability for paying a fake invoice.
3. ERP and accounting software vendors (OEM): Panky as the "read and check" step behind their invoice inbox.
4. Public bodies and regulated firms (health, finance) that need on-prem or Swiss-only processing: Apertus is open,
   Swiss and can run air-gapped, which a US API cannot offer them.

**Why they buy.** Time (CHF 9 of clerk time per invoice), fraud prevention (median loss per billing fraud USD
90,000, ACFE 2026), and data sovereignty (supplier bank details never leave the company or Switzerland).

**Pricing logic (proposal).**
- Value-based: the saving is about CHF 6.5–7.4 per invoice (CHF 130,000–148,000 for 20,000 invoices). A price of
  **CHF 0.50–1.00 per invoice** leaves the customer more than 85% of the saving and is far above our compute cost
  (section 6), so the margin pays for integration and support.
- Sovereign cloud (variant A): per invoice, monthly volume tiers.
- On premise / air-gapped (variants B and C): yearly licence by volume band (for example CHF 15,000–25,000 for up to
  25,000 invoices a year) plus setup; the customer owns the GPU.
- Fiduciaries: per client-company per month, so their own pricing stays simple.

**Honest limits for a buyer.** Rules were learnt from 400 decisions of one synthetic company; a real customer needs
a calibration phase on their own past invoices (dev / holdout as we did). Dates on blurred photos are the weakest
fields. A new supplier is refused until onboarded.

## 8. Is the documentation up to date? Gaps found

Checked Fri 4 Dec evening on `main` e0d980d.

| # | Where | Gap | Fix |
|---|---|---|---|
| 1 | `README.md` line 3 | Still the template placeholder `` `team name` `` | Replace with "Panky" and a one-paragraph summary with the run command |
| 2 | `technical_report.md` line 10 | Demo link is `TODO link` | Record the ≤ 2 min video, paste the unlisted link (deadline Sat 14:10 buffer) |
| 3 | `technical_report.md` line 9 | Private score `TODO` | Only known after the event; say "published after the event" or leave out |
| 4 | Report §2 and §10, `docs/BUSINESS_VALUE.md` A7, `docs/stream_d/speaker_pack.md` | Speed is given as "about 2.5 s" and "about 1 s per invoice": both are throughput with 8 parallel requests, not the latency of one document. The speaker pack says "one 70B call per invoice"; the committed cache holds about 1.7 answers per invoice | Quote sections 3 and 4 of this document: about 15 s for one document, about 1,460 per hour measured with 8 workers |
| 5 | Report §2 pipeline and §5 | The read-again step (`panky.reread`, second OCR view before refusing for a reading reason) is in `main` but not in the pipeline diagram or the handbook | Add one line to the diagram and one sentence to §5 |
| 6 | `docker/compose.yml` | Serves only the 8B, while the final submission routes every question to the 70B (`LLM_ROUTE=all`) | Add a 70B service (`--tensor-parallel-size 2`, 2 × 80 GB) and `LLM_NAME_STRONG`, or state in the report that the compose file is the 8B-only on-prem variant |
| 7 | Report header, §4 table, §8, §10, `submissions/MANIFEST.md` | Will be stale if tonight's final run changes the commit (PP-OCRv6 medium, PRs 58 / 59): final commit ff35e5a, "845 Apertus answers" (`cache/llm/` holds 1,034 files now), RapidOCR model in §8 | Update in the same commit as the final cache; re-run `make reproduce` |
| 8 | Report §2 sizing | "70B about 140 GB" uses 70B parameters; the model card lists about 72B | Optional: "about 144 GB in BF16" |

## Sources

- Apertus v1.5 70B model card: https://huggingface.co/swiss-ai/Apertus-v1.5-70B (BF16 weights, about 72B params,
  vLLM via the swiss-ai image)
- Apertus v1.5 8B model card: https://huggingface.co/swiss-ai/Apertus-v1.5-8B
- VRAM per precision and GPU prices for the 70B: https://www.spheron.network/tools/gpu-recommender/swiss-ai/Apertus-v1.5-70B/
- Our runs: `eval/runs.csv`, `docs/adr/0001-model-routing.md`, `technical_report.md`, `docs/BUSINESS_VALUE.md`
