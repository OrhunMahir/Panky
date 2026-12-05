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
| Latency, one document? | About **25–35 s** for a typical 2-page invoice from an empty cache, with the four readings run side by side. The slowest part is the medium OCR on CPU. **[estimate from measured parts, section 3]** |
| 1,000 documents per hour? | **Yes**, with about 24–36 CPU cores for OCR, one H200 for the vision model (measured capacity about 3,000 documents per hour) and one Apertus 70B server. **[estimate from measured parts, section 4]** |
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
  invoices), so about **6.9 per invoice** for the four readings **[measured: 1.72 per invoice on train and test for
  the small reading, `cache/llm` counts 4 Dec; 691 calls for 400 train invoices with the medium reading, 5 Dec]**.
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
| Render + small OCR, two readings per line | **3.2 s per page, 6.7 s per document** (12 PDFs, 25 pages, max 11.3 s) | **[measured]** today, cloud container with 4 vCPU, red-team PDFs (`eval/redteam/`), timing script in the PR |
| Tilt reading (same small OCR, other row grouping) | today the OCR runs again: 6.7 s; reusing the small OCR's boxes it costs nothing | **[measured]** same run; reuse is a code change, not done |
| Medium OCR | about 2.5 × small: **about 17 s per document** | **[estimate]** factor from `src/panky/ocr.py` notes; the medium models cannot be downloaded in our cloud container |
| Qwen3-VL-32B, one page | about 12 s single stream (about 400 output tokens at about 35 tokens/s on one H200); pages of a document in one batch, so about 12–15 s per document | **[estimate]** output length measured, decode speed assumed |
| Qwen3-VL-32B, throughput | 1,225 pages in 11.5 min on one H200 = **0.56 s per page** batched | **[measured]** HF Jobs run, 5 Dec |
| One Apertus 70B call | 4.7 s mean, 3.3 s median, 9.4 s p90 | **[measured]** 1,303 gateway calls, 4 Dec |
| Apertus calls of one reading | about 1.7, one after the other: about 8 s | **[measured]** parts |

### One document, end to end

**About 25–35 s for a typical 2-page invoice from an empty cache [estimate]**, with the four readings started side
by side: the longest branch is medium OCR (about 17 s) plus its Apertus calls (about 8 s) = about 25 s; the
combination steps take milliseconds. The vision branch (about 12–15 s + 8 s) is not on the critical path, so the
vision model adds GPU cost, not latency. If the readings run one after the other on one 4-core machine:
about 30 s of OCR + about 32 s of Apertus = about 60 s.

**Our batch scripts** (`make reproduce-c12`) run each reading over the whole set one after the other; that is a
batch layout, not a latency path. For a service the four branches run in parallel per invoice.

**Faster options, measured or ready:**
- Reuse the small OCR's boxes for the tilt reading: one OCR pass less.
- Branch `orhun/ocr-one-detection`: detects once, recognises again only turned lines: 4.0 → 2.1 s per page, text
  identical on 83 dev pages **[measured, 4 Dec]**; not merged.
- Run the 70B's questions of the four readings concurrently (they are independent): Apertus part about 8 s instead
  of about 32 s.
- Three readings without the vision model: same latency, no vision GPU, public 0.99792 instead of 1.00000.

To measure on the final code (after the freeze, on a machine with the models): `make reproduce-c12` with empty
`cache/ocr` and `cache/llm` and `--limit 20 --workers 1` per run, seconds per document = real time / 20.

## 4. 1,000 documents per hour

1,000 per hour is one document every 3.6 s. Invoices are independent, so this is throughput: parallel workers.

| Part | Work per document | Capacity | For 1,000 / h | Source |
|---|---|---|---|---|
| OCR (CPU) | small 6.7 s + tilt 6.7 s + medium about 17 s, each on 4 cores = about 30 s × 4 cores | about 120 documents per hour per 4 cores | about **32 cores** today; about 24 with box reuse; about 16–20 with the one-detection branch | **[estimate]** from measured times, linear scaling assumed |
| Qwen3-VL-32B (GPU) | 2.1 pages | about 6,400 pages, about **3,000 documents per hour** on one H200 | 1 × H200, 3× headroom | **[measured]** throughput of our run |
| Apertus 70B | about 6.9 calls, about 12,000 prompt tokens | measured on the shared event gateway with 8 parallel requests: about 7,000 calls per hour (3,200 invoices per hour at 2.2 calls) | about 6,900 calls per hour: at the limit of 8 parallel requests on the shared gateway; more parallel requests or an own vLLM server give headroom | **[measured]** ADR 0001; **[estimate]** for own server |
| Apertus tokens at 1,000 / h | about 12 M prompt + 1 M completion tokens per hour (about 3,300 + 300 tokens/s) | – | a normal load for vLLM with continuous batching on 2 × H100/H200 | **[estimate]** |

**Answer: yes.** Reference set-up for 1,000 per hour on premise **[estimate]**: one 32–48 vCPU server for OCR,
2 × H200 (Apertus 70B and Qwen3-VL-32B, BF16), no internet after setup. Without the vision model: drop one GPU,
keep the CPU. Assumptions: about 2 pages per invoice as in test; OCR scales linearly with cores (measured only up
to 4); the Apertus server is not shared (the event gateway was shared by about 150 hackers, so our measured
gateway numbers are conservative).

## 5. Cost per document

| Item | Per invoice | Basis |
|---|---|---|
| Vision transcription | about **USD 0.0016** | **[measured run time × list price]** 11.5 min on one H200 at USD 5.00 per hour (HF Jobs) = USD 0.96 for 1,225 pages, 2.1 pages per invoice |
| Apertus 70B, about 6.9 calls | about USD 0.006–0.012 | **[estimate]** 2 × H100 at USD 5.72 per hour serving 500–1,000 invoices per hour |
| OCR on CPU | about USD 0.001–0.003 | **[estimate]** about 32 cores at cloud list prices |
| **Total compute** | **about USD 0.01–0.02** | **[estimate]** |
| Clerk by hand | about CHF 9 | 9 minutes at CHF 60 per hour (`docs/BUSINESS_VALUE.md`) |

Compute is about three orders of magnitude below the clerk's cost. For a customer with 20,000 invoices a year (about
80 a day) a dedicated GPU server is idle most of the day: a nightly batch on rented GPUs (about 20 server-hours a
year) or a shared Swiss endpoint is the economical choice.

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
  That cuts the OCR cores for 1,000 per hour by about a third.
- **Speed:** box reuse and one-detection OCR (section 3), concurrent Apertus calls, cache by document hash.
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
- Our runs: `eval/runs.csv`, `submissions/MANIFEST.md`, `docs/adr/0001-model-routing.md`, `docs/DEPLOYMENT_AND_PITCH.md`
