# Judging session 1 (Artificialy, technical): answers for the C12 pipeline

Written Sat 5 Dec 2026, morning, against `main` f8ee664 (C12 = `make reproduce-c12`). Answers the organisers'
questions of 5 Dec (practical use, daily work, extensions, deployment, VRAM, latency per document, 1,000
documents per hour, documentation, selling) for the pipeline we submit now. The partner-jury version is
`docs/JUDGING_STORY.md`. It replaces the numbers in `docs/DEPLOYMENT_AND_PITCH.md`, which describe the
single-reading pipeline of 4 Dec.

Every number is tagged **[measured]** (saved run, log or timing, source given) or **[estimate]** (computed from
measured parts or public data, assumption given).

## 0. The one-minute answer

| Question | Answer |
|---|---|
| What is it? | An invoice inbox that reads every supplier invoice (PDF, scan, photo; DE/FR/IT/EN), returns the payment fields and says pay or not pay with a reason a clerk can read. Apertus reads, code decides. |
| How good? | Kaggle public **1.00000** (C12). Without any vision model (three OCR readings only): **0.99792**. A single OCR reading, 4 Dec: 0.95990. **[measured, Kaggle submissions 59374624, 59379405, PR 42]** |
| VRAM? | Full C12 in BF16: about **211 GB** of weights (Apertus 70B about 144 GB + Qwen3-VL-32B about 67 GB): 2 × H200 or 4 × 80 GB. FP8 for both: about 110 GB (1 × H200 or 2 × 80 GB), untested by us. Without the vision model: the 70B alone. Cheapest: Apertus 8B on one 24 GB GPU. **[estimate, params × bytes; Qwen on one H200 measured]** |
| Latency, one document? | **Measured** on one laptop with live Apertus on the shared event gateway, empty caches, steps one after the other: **mean 51 s, median 44 s** (28–100 s, 15 invoices). With the two main readings side by side about **27–30 s [estimate]**; an own Apertus server shortens it further. |
| 1,000 documents per hour? | **Yes**, with the OCR on the GPU or 3–5 laptop-class CPU machines (one laptop does about 200–330 per hour with the OCR speed settings), one H200 for the vision model (measured capacity about 3,000 per hour) and one Apertus 70B server. **[estimate from measured parts, section 4]** |
| Cost per document? | Compute about **USD 0.01–0.02** per invoice; the vision model's share about USD 0.002 **[estimate, measured run time × list price]**. A clerk costs about CHF 9 per invoice. |
| Can it be sold? | Yes: to Swiss AP teams, fiduciaries and ERP vendors, on premise or on Swiss sovereign cloud, about CHF 0.50–1.00 per invoice. Section 7. |

## 1. What runs for one invoice (C12)

```
PDF ─ render (pypdfium2) ─┬─ RapidOCR PP-OCRv6 medium, two readings per line (CPU)   ─> text 1 ─ Apertus 70B ─> answer 1
                          ├─ RapidOCR PP-OCRv6 small, two readings per line (CPU)    ─> text 2 ─ Apertus 70B ─> answer 2
                          ├─ same small OCR, rows along the page tilt (CPU)          ─> text 3 ─ Apertus 70B ─> answer 3
                          ├─ Qwen3-VL-32B-Instruct, transcription only (GPU)         ─> text 4 ─ Apertus 70B ─> answer 4
                          └─ zxing-cpp QR + strict Swiss QR-bill parser             ─> QR fields (evidence for all four)
each answer: code checks (check digits, printed-on-page, VAT sums, injection scan), decide.py against elsinore.sqlite
then: second_opinion (answer 1 stands unless only reading reasons refuse it and another reading pays)
      agreement     (a pay needs two readings with the same invoice number)
      vision_codes  (codes and amounts from answer 4 when check digits pass; dates when the base breaks the
                     payment terms and answer 4 keeps them; names, street, city stay from the OCR readings)
```

- **Apertus gives every field and the input to every decision** (Kaggle rule 6a(i)). Qwen3-VL-32B is a reader like
  the OCR: its prompt asks for an exact transcription of the page and nothing else
  (`src/panky/vlm_transcribe_job.py`); Apertus extracts the fields from that text exactly as from OCR text.
  The organisers confirmed on Discord (5 Dec, morning) that Qwen3-VL may be used.
- **Apertus calls per invoice:** about 1.7 per reading (main extraction, plus a re-ask or confirm question on some
  invoices), so **6.8 per invoice** for the four readings **[measured: 1,369 questions for 200 test invoices, `docs/C12_COST.md`]**.
- **Why four readings:** each reader fails on different pages (the medium OCR on accents and legal forms, the small
  one on tilted rows, the vision model never on tilt but sometimes on digits). Code combines them under strict
  rules (check digits, agreement), so a pay needs more evidence, never less.

## 2. Deployment and VRAM

Same code in three set-ups; only `LLM_BASE_URL` (OpenAI-compatible) and where the vision model runs change.

| Variant | Apertus | Vision model | OCR, QR, rules | Data leaves the company? |
|---|---|---|---|---|
| A. Swiss sovereign cloud | Swiss endpoint (event: Keera gateway at CSCS) | Swiss GPU host | customer CPU | Page images and text to Swiss hosts only |
| B. On premise | own vLLM server | same or second GPU server, vLLM | same server, CPU | No |
| C. Air-gapped | as B, weights copied in once | as B | as B; OCR models bundled in the image | No network at all |

During the event the 416 test pages were transcribed once on one rented H200 (Hugging Face Jobs) from
private, since deleted repositories; the data is synthetic (CDLA-Permissive-2.0). A real customer would run the
model in variant B or C.

### VRAM

Weights take about 2 bytes per parameter in BF16, 1 in FP8 and 0.5 in 4-bit, plus room for the KV cache.
Our prompts are short (about 1,600–1,900 tokens, answers about 150 tokens **[measured, `logs/llm_calls.jsonl`]**;
a page transcription is about 1,130 characters, about 400 tokens **[measured, 416 cached transcriptions]**), so
the KV cache is small.

| Model | Parameters | BF16 | FP8 | Fits on | Source |
|---|---|---|---|---|---|
| Apertus v1.5 70B | about 72B | about 144 GB | about 72–78 GB | BF16: 2 × 80 GB; FP8: 1 × 80 GB (tight) or 1 × H200 | **[estimate]** model card params |
| Apertus v1.5 8B | about 9B | about 18 GB | about 9 GB | 1 × 24 GB | **[estimate]** |
| Qwen3-VL-32B-Instruct | 33.4B | about 67 GB | about 34 GB | BF16: 1 × H200 141 GB **[measured: our run, vLLM 0.34, max_model_len 10,240]**; 1 × 80 GB is tight **[estimate]** | model card |
| RapidOCR PP-OCRv6 (small, medium) | – | CPU only | – | any CPU | **[measured]** |

| Set-up | GPU memory (weights) | Example hardware | Kaggle public |
|---|---|---|---|
| C12, BF16 | about 211 GB | 2 × H200 (282 GB), or 4 × 80 GB | **1.00000** |
| C12, FP8 for both models | about 110 GB | 1 × H200, or 2 × 80 GB | not measured |
| Three OCR readings, no vision model, 70B BF16 | about 144 GB | 2 × 80 GB | **0.99792** |
| Apertus 8B only, one OCR reading | about 18 GB | 1 × 24 GB (L4, RTX 4090) | 8B only measured on the 4 Dec pipeline: dev 0.960 vs 0.971 for 70B (report §3) |

Quantised models are untested by us; any FP8 or 4-bit set-up must be re-measured on dev and the damaged copies
before use (`make eval`).

## 3. End-to-end latency for one document

### Measured parts

| Step | Time | Source |
|---|---|---|
| Medium OCR (PP-OCRv6 medium, two readings per line), the base reading | 17.0 s per page (33.2 s per invoice) as first read; **5.1 s per page** with the speed settings (`PANKY_OCR_ONE_DETECTION=1`, `PANKY_OCR_THREADS=8`, off by default), page text identical on 124 of 124 pages | **[measured]** `docs/C12_COST.md` (branch `orhun/c12-cascade`), M3 Pro 12 cores |
| Small OCR | 1.7 s per page, 1.0 s with the speed settings (M3 Pro); 3.3 s per page on a 4-vCPU cloud container | **[measured]** same; cloud: `eval/time_ocr.py` |
| Qwen3-VL-32B transcription | 1,225 pages in 11.5 min on one H200 = **0.56 s per page** batched; one page alone about 12 s (about 400 output tokens at about 35 tokens/s) | **[measured]** HF Jobs run; single page **[estimate]**, not measured live |
| One Apertus 70B call | 4.7 s mean, 3.3 s median, 9.4 s p90 | **[measured]** 1,303 gateway calls, 4 Dec |
| Apertus questions | **6.8 per invoice** for the four readings (1,369 for 200 test invoices; 8B fallback 7 times), about 1.7 per reading | **[measured]** `docs/C12_COST.md` |

### One document, end to end

**Measured** with `panky.one` (`make one FILE=invoice.pdf`: PDF in, JSON with fields, decision, reasons, readings
used and seconds per step out) on one M3 Pro laptop, live Apertus on the shared Keera gateway, empty caches, speed
settings on, 15 test invoices one after the other: **mean 51 s, median 44 s, fastest 28 s, slowest 100 s**.

| Step (mean) | Time |
|---|---|
| First reading: medium OCR + Apertus | 27.0 s |
| Vision reading: Apertus only (transcription from the cache) | 18.9 s |
| Small readings (needed by 4 of 15, cascade) | 5.1 s |

About 19 s of each reading is Apertus on the shared gateway (used by about 150 hackers); with the speed settings the
OCR is no longer the largest part. Fed the 200 test PDFs, `panky.one` rebuilds the C12 file byte for byte.

**Not measured yet:** the vision model live for one page (about 12 s **[estimate]**; `panky.vlm_client` asks a vLLM
server at `VLM_BASE_URL`, tested against a stand-in only) and the readings in parallel. With the first and the
vision reading side by side one invoice takes about **27–30 s** on the laptop **[estimate]**; an own Apertus server
instead of the shared gateway shortens both.

## 4. 1,000 documents per hour

1,000 per hour is one document every 3.6 s. Invoices are independent, so this is throughput: parallel workers.

| Part | Work per invoice | Capacity | For 1,000 / h | Source |
|---|---|---|---|---|
| Medium OCR on CPU | about 11–17 s per invoice with the speed settings (33 s without) | about **200–330 invoices per hour** per 12-core laptop | 3–5 such machines, **or** the OCR on the GPU server | **[measured]** time; **[estimate]** scaling |
| Small OCR (cascade: about 26% of invoices) | about 0.5 s on average | – | small | **[measured]** |
| Qwen3-VL-32B | 2.1 pages | about **3,000 invoices per hour** on one H200 | 1 × H200, 3× headroom | **[measured]** |
| Apertus 70B | 6.8 questions (about 4.6 with the cascade), about 1.2k tokens each | – | about 4,600–6,800 questions per hour, 1.3–1.9 per second: light load for vLLM on 2 × 80 GB (BF16) or 1 × 80 GB (FP8) | **[measured]** counts; **[estimate]** capacity |

**Answer: yes**, with the OCR moved to the GPU (or 3–5 CPU machines), one H200 for Qwen3-VL and one Apertus
server **[estimate]**. Reference set-up on premise: 2 × H200 (Apertus 70B and Qwen3-VL-32B in BF16, OCR on the same
GPUs), no internet after setup. On a single laptop the OCR handles about 200–330 invoices per hour, enough for a
company with 20,000 invoices a year (about 80 a day) as a nightly batch.

## 5. Cost per document

| Item | Per invoice | Basis |
|---|---|---|
| Vision transcription | about **USD 0.0016** | **[measured run time × list price]** 11.5 min on one H200 at USD 5.00 per hour (HF Jobs) = USD 0.96 for 1,225 pages, 2.1 pages per invoice |
| Apertus 70B, 4.6–6.8 questions | about USD 0.006–0.012 | **[estimate]** 2 × H100 at USD 5.72 per hour serving 500–1,000 invoices per hour |
| OCR | about USD 0.001–0.003 | **[estimate]** on the GPU server, or 3–5 CPU machines at cloud list prices |
| **Total compute** | **about USD 0.01–0.02** | **[estimate]** |
| Clerk by hand | about CHF 9 | 9 minutes at CHF 60 per hour (`docs/BUSINESS_VALUE.md`) |

Compute is about three orders of magnitude below the clerk's cost. For a customer with 20,000 invoices a year a
dedicated GPU server is idle most of the day: a nightly batch on rented GPUs (about 20 server-hours a year) or a
shared Swiss endpoint is the economical choice.

## 6. Trade-offs and how we decided (the questions we expect)

**Why a vision model at all, if "Apertus reads"?** Apertus has no reliable vision input for our pages (Apertus on
page images: 0.43–0.54 extraction on 40 train invoices, report §4.1 row 0). OCR is the reader; Qwen3-VL-32B is a
fourth, independent reader of the same page. It is open weights (Apache-2.0), self-hostable, allowed by the
organisers, and never chooses a field or a decision.

**What does each piece buy?** Kaggle public, same test set **[measured]**:

| Pipeline | Public | What changed |
|---|---|---|
| One small-OCR reading (PR 42, 4 Dec) | 0.95990 | baseline of the evening |
| Three OCR readings + second opinion + agreement (no GPU besides Apertus) | 0.99792 | readings that fail differently |
| + Qwen3-VL-32B transcription (C11) | 0.99884 | codes and amounts from a fourth reading |
| + payment-terms dates from the fourth reading (C12) | 1.00000 | one rule, train evidence below |

So the vision model is worth about 0.002 on public: the cheap configuration without it is a real option for a
customer who does not want a second GPU.

**How did we measure without overfitting the test set?** 300 dev invoices for tuning, 100 holdout invoices run once
per final candidate, 93 damaged copies (150 dpi, quarter turns, harsher than test) for false pays; every run is a
row in `eval/runs.csv` with commit and predictions hash. A rule must stand on train evidence alone; its effect on
test is reported only as an aggregate count. Train with the three OCR readings: **0 wrong decisions on 400**,
extraction dev 0.9987, holdout 0.9977; damaged copies 0 false pays, 8 false refusals **[measured, 5 Dec,
`orhun/general-gates`]**.

**Honest gap:** the vision model transcribed the test pages and 200 dev invoices only (paid GPU runs), so the fourth
reading was measured on 100 clean dev invoices and 100 mildly degraded dev copies, not on the full dev, holdout or
the damaged copies. On its own it reads the mild copies better (0.9830 against 0.9553 for the OCR readings combined)
and clean pages slightly worse (0.9941 against 0.9996: it "corrects" printed typos). As used in C10–C12 it may only
swap a code or amount whose check digits pass (mild copies: 5 fields fixed, 0 broken; clean dev: 1 fixed, 1 broken),
or two dates when the base breaks the payment terms (between OCR readings that rule fires 10 times on the damaged
copies and keeps the right dates 9 times, 0 right dates lost), and a pay still needs agreement between readings
**[measured, report section 4.5]**.

**Reproducibility (rule 7d).** `make reproduce-c12` rebuilds the submitted file byte for byte from the committed
caches with the model server unreachable and no GPU (checked on the Mac and in a fresh cloud clone). Making the
transcriptions anew needs the GPU; single characters may differ on other hardware.

**Safety.** Code decides, so invoice text cannot talk the system into paying (red team 27 of 28 tampered invoices
decided right, all 24 attacks refused **[measured, `eval/redteam/`]**). It fails safe: an unreadable page is refused,
not paid.

**Further agreement statistic (test, counts only):** all 108 refusals are refused by all four readings, and 88 of 92
pays are paid by all four. In production the number of agreeing readings is a confidence score (section 8).

## 7. Practical use, daily work, selling

**Who uses it:** the accounts-payable clerk, their manager who signs the payment run, the auditor who asks why
something was paid.

**The day with Panky:** invoices arrive by e-mail or scan; each comes back with its fields next to the page and a
line like "not_pay: IBAN differs from the one on file" or "pay: known supplier, account on file, not paid before,
VAT adds up". Clean invoices are approved in bulk; the clerk works only the refused ones, where the reason is
already written. Approved fields go out as an ISO 20022 pain.001 payment file or an ERP import.

**What gets easier:** no typing of IBANs and QR references; every invoice checked against the vendor master,
blacklist, paid history and VAT arithmetic every time; the "our bank details have changed" fraud caught by the
IBAN-on-file rule; a reason an auditor can check; supplier bank details stay in the company.

**Business case:** 20,000 invoices a year: about 2,150–2,450 clerk hours, CHF 130,000–148,000 a year
**[estimate, `docs/BUSINESS_VALUE.md`]**.

**Customers and price:** Swiss SMEs with AP teams; fiduciaries (Treuhand) booking for many clients; ERP vendors
(Abacus, Bexio, SAP partners) as OEM; public bodies and regulated firms that need on-premise or Swiss-only
processing, which Apertus allows and a US API does not. About CHF 0.50–1.00 per invoice (the customer keeps more
than 85% of the saving), or a yearly on-premise licence by volume band plus setup.

**Limits a buyer should know:** the rules were learnt from 400 decisions of one synthetic company, so a real
customer needs a calibration phase on their own past invoices (dev and holdout, as we did). A new supplier is
refused until onboarded, by design.

## 8. Extensions and optimisations

- **Confidence lane (HOLD):** auto-approve only when all readings agree; send disagreements to a person. On test
  that would be 4 of 200 invoices (count above). On 4 Dec dev, a HOLD lane sent 16.3% to a clerk and none of them was a
  good invoice **[measured, analysis J8]**.
- **Vision model only when needed:** run Qwen3-VL only when the three OCR readings disagree on a field or a
  decision; most invoices then cost no GPU time. Not measured.
- **E-invoices first:** QR-bill, eBill, ZUGFeRD, XRechnung and Peppol carry structured data; OCR and most Apertus
  calls can be skipped, Apertus still checks the visible page.
- **Learning from the clerk:** each correction becomes a labelled example; a fine-tuned 8B could take over most 70B
  questions and the whole stack would fit one GPU.
- **Cascade (branch `orhun/c12-cascade`, in progress):** run the two small-OCR readings only where they could change
  the answer (about 25–27% of invoices); the output stays byte-identical to C12 on train and test by construction.
  Apertus questions drop from 6.8 to about 4.6 per invoice **[estimate, `docs/C12_COST.md`]**; the medium OCR still runs on every invoice.
- **Speed:** readings in parallel, an own Apertus server, OCR on the GPU, cache by document hash. The OCR speed
  settings (one detection, more threads: medium 17.0 → 5.1 s per page, identical text) are on branch
  `orhun/c12-cascade`, off by default.
- **Supplier onboarding:** a refusal for an unknown supplier opens a task (UID register check, IBAN confirmed by
  phone).

## 9. Documentation status (checked 5 Dec morning)

| Where | State |
|---|---|
| `technical_report.md` sections 4.5, 9, 10 | C12 text in PR 77, waiting for Julien's review |
| `technical_report.md` header "Final submissions" | still C11 and C10; to change once C12 is selected on Kaggle (wording in PR 77) |
| `technical_report.md` section 2, sizing and speed | updated in this PR (vision model VRAM, single-document latency, pointer to this document) |
| `technical_report.md` demo link | still `TODO link` |
| `submissions/MANIFEST.md` | hedge row with its public score 0.99792 is on branch `orhun/hedge-manifest`, no PR yet |
| `README.md` | template placeholder replaced in this PR |

## Sources

- Qwen3-VL-32B-Instruct model card (33.4B parameters, Apache-2.0): https://huggingface.co/Qwen/Qwen3-VL-32B-Instruct
- Apertus v1.5 model cards: https://huggingface.co/swiss-ai/Apertus-v1.5-70B, https://huggingface.co/swiss-ai/Apertus-v1.5-8B
- Hugging Face Jobs prices (H200 USD 5.00 per hour): https://huggingface.co/docs/hub/jobs-pricing
- C12 cost runs: `docs/C12_COST.md` and `eval/c12_cascade/RESULTS.txt` on branch `orhun/c12-cascade`
- Our runs: `eval/runs.csv`, `submissions/MANIFEST.md`, `docs/adr/0001-model-routing.md`, `docs/DEPLOYMENT_AND_PITCH.md`
