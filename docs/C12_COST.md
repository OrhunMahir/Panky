# What one invoice costs in C12, and the cascade that cuts it

Measured on 5 Dec 2026, branch `orhun/c12-cascade` (commits f59309b and 1d39205). All runs were offline
replays of the committed caches. Raw output is in `eval/c12_cascade/RESULTS.txt`. Lines marked
**[estimate]** are calculated, not measured.

## C12 as submitted: four readings per invoice

| Reading | OCR / transcription | Apertus questions (200 test invoices) | Prompt chars per question |
|---|---|---|---|
| first: PP-OCRv6 medium (`m2`) | 17.0 s/page, 33.2 s/invoice on CPU (M3 Pro, 12 cores) | 347 | 4,895 |
| second: PP-OCRv6 small | 1.72 s/page, 3.35 s/invoice | 350 | 4,795 |
| third: small, rows along the tilt | 1.61 s/page, 3.13 s/invoice | 338 | 4,820 |
| vision: Qwen3-VL-32B transcription | 1,225 pages in 11.5 min on one H200, batched (about 0.56 s/page) | 334 | 4,939 |
| **total** | about 40 s CPU + 1.2 s GPU per invoice | **1,369 = 6.8 per invoice** | about 33k chars (about 8k tokens) per invoice |

OCR times come from 20 train invoices (39 pages), each reader starting from an empty OCR cache, with
models loaded before the clock starts. Almost every question goes to the 70B model; the 8B is only the
fallback (7 of 1,369).

## The cascade (`panky.cascade`, `make reproduce-c12-cascade`)

The second and third readings are only used by `second_opinion` and `agreement`, and only in five cases. All
five can be seen from the first reading and the vision reading:

- the first reading refuses the invoice for reading reasons only;
- its payment reference fails the check digit;
- its two dates break the payment terms, or one date is missing;
- it left the invoice date, due date, currency or a part of the address empty;
- it pays, but the vision reading has a different invoice number.

Everywhere else the two small readings cannot change any field or decision, so they are skipped.

- **Same output as C12, by construction.** `make reproduce-c12-cascade` gives a file identical to
  `submissions/candidate_c12_test.csv` byte for byte. It was also identical on train 400 and on the older
  c7c test runs. The Kaggle file and its private half do not change.
- **How often the small readings are needed:** on test, 52 of 200 invoices (26%): 50 reading-only
  refusals, 2 date pairs, 1 empty field (one invoice can have several reasons). On train 400 it was 100 (25%; no vision transcriptions exist for train, so an OCR reading stood in for it).
- **Apertus questions:** 681 for the first and vision readings, plus about 245 for the small readings
  of the 52 invoices that need them (these are refusals, which also get the second look). That is about
  **4.6 questions per invoice instead of 6.8, about a third fewer** **[estimate]**.
- **OCR:** the small-model OCR is needed on 26% of invoices, which saves about 4.8 s of CPU per invoice. The
  medium OCR (33 s per invoice on CPU) still runs on every invoice, because its answer is the base of C12.

## What this means for deployment

- **The bottleneck is the medium OCR on CPU**: 33 s per invoice on a laptop, at most about 110 invoices
  per hour. Reaching 1,000 per hour needs about 10 times that: run the OCR on the GPU server that already
  hosts the vision model and Apertus (PP-OCR models run on GPU through onnxruntime/Paddle), or spread
  it over about 10 CPU machines **[estimate]**.
- **Vision model:** about 3,000 invoices per hour on one H200 in batch (measured: 1,225 pages in 11.5 min,
  2.1 pages per invoice). It needs about 67 GB in bf16, so one 80 GB GPU.
- **Apertus 70B:** 1,000 invoices per hour with the cascade is about 4,600 questions per hour, or 1.3 per
  second at about 1.2k prompt tokens each. That is light load for vLLM on 2×80 GB (bf16) or 1×80 GB (FP8)
  **[estimate]**.
- **Latency for one invoice** **[estimate]**: run the medium OCR and the vision transcription in parallel,
  then Apertus on both texts in parallel (about 1.7 questions in sequence, 4.7 s mean each, so about 8 s).
  An invoice that needs the small readings adds about 3 s of OCR and about 8 s of Apertus. On a laptop CPU
  that is about 40–50 s, dominated by the medium OCR. With the OCR on a GPU it is about 15–25 s.
