# ADR 0001: Apertus 70B reads every invoice, the 8B is its fallback

- Status: revised Fri 4 Dec after decide v10 (see "Revision" at the end); the first decision (8B by default,
  routing off) is kept below as measured at the time
- Context: FINDINGS.md section 5 left "8B vs 70B" open. Every number below comes from the pipeline of
  `orhun/decision-signals` (OCR text + QR + Apertus extraction, on-page checks, checksum-guided second
  reading, VAT signal), temperature 0, measured on dev (the holdout was not used for this decision).

## Options

`LLM_ROUTE` (with `LLM_NAME_STRONG=apertus-v1-5-70b`) selects which questions go to the 70B:

- `none`: every question to `LLM_NAME` (8B).
- `vat`: only the VAT-lines question to the 70B (the 8B mistakes item lines for VAT lines).
- `hard`: the 8B reads everything; invoices with no QR bill, an empty key field (number, total, UID, IBAN),
  a failed UID/IBAN check digit or a decision signal are read again in full by the 70B.
- `all`: every question to the 70B.

## Measurements

50 fixed dev invoices (`eval/o3_ids.txt`, `random.sample(dev, 50)` with seed 42), each run with an empty
cache, 8 parallel requests:

| Route | Extraction | Decision | Product | False pays | False refusals | Calls | Tokens (prompt + completion) | Wall s / invoice | Sum of call seconds |
|---|---|---|---|---|---|---|---|---|---|
| none (8B) | 0.9840 | 0.9565 | 0.9412 | 2 | 0 | 118 | 188k + 17k | 0.68 | 231 |
| vat | 0.9840 | 1.0000 | 0.9840 | 0 | 0 | 118 | 188k + 16k | 0.54 | 191 |
| hard (28 of 50 routed) | 0.9943 | 0.9783 | 0.9727 | 1 | 0 | 186 | 296k + 26k | 1.42 | 491 |
| all (70B) | 0.9943 | 0.9783 | 0.9727 | 1 | 0 | 112 | 180k + 16k | 1.12 | 415 |

All 300 dev invoices (rows in `eval/runs.csv`, commit cabeae9; the 8B row is d2c6519):

| Route | Extraction | Decision | Product | False pays | False refusals |
|---|---|---|---|---|---|
| none (8B) | 0.9793 | 0.9511 | 0.9314 | 17 | 0 |
| vat | 0.9793 | 0.9501 | 0.9303 | 16 | 1 |
| hard | 0.9852 | 0.9461 | 0.9321 | 16 | 2 |
| all (70B) | 0.9778 | 0.9507 | 0.9297 | 13 | 3 |

Per field on all dev, `hard` vs 8B: total 0.973 -> 0.993, due_on 0.913 -> 0.933, issued_on 0.937 -> 0.950,
currency 0.99 -> 1.0, reference 0.997 -> 1.0, IBAN 0.997 -> 0.990. The 70B alone is not better than the
8B with our checks (extraction 0.9778 vs 0.9793): the on-page checks, re-asks and checksum candidates
already repair most 8B misreadings.

The 50-invoice sample overstated the 70B (product +0.03); on all 300 the four routes lie within 0.0024
product of each other, which is within the run-to-run reshuffle we see from any prompt change.

## Decision

- Default `LLM_ROUTE=none`: the 8B for every question. It is as good as any route on dev, about half the
  time and gateway load of the 70B, and needs one model id to reproduce.
- Keep the routing code: `hard` raises extraction by 0.006 on dev and is the candidate if extraction on the
  test set turns out weaker (the test invoices are rotated and stained). Its 2 extra false refusals are the
  price; decide with one holdout run if we switch.
- Gateway: no `X-Keera-Budget-Remaining` header is returned, so cost is reported as calls and tokens.

## Consequences

- `.env.example` documents `LLM_NAME_STRONG` and `LLM_ROUTE`; with `LLM_NAME_STRONG` unset nothing is routed.
- The raw detail of a routed invoice holds `_routed` with the reasons.

## Revision: with decide v10 the 70B wins (Fri 4 Dec, afternoon)

The measurements above were made with the first `decide.py`. PR 11 replaced it with decide v10, which checks
the reading against the printed page before deciding and writes the checked fields. On that pipeline
(main 1cfee21 + PR 11 + PR 14, merge commit 1bf5cc4, rows in `eval/runs.csv`) the comparison was repeated on all
300 dev invoices and confirmed once on the 100 holdout invoices:

| Route | Split | Extraction | Decision | Product | False pays | False refusals |
|---|---|---|---|---|---|---|
| none (8B) | dev | 0.9827 | 0.9762 | 0.9593 | 0 | 6 |
| all (70B, 8B fallback) | dev | 0.9928 | 0.9813 | 0.9742 | 1 | 4 |
| none (8B) | holdout | 0.9810 | 0.9881 | 0.9693 | 0 | 1 |
| all (70B, 8B fallback) | holdout | 0.9856 | 0.9881 | 0.9739 | 0 | 1 |

- The 70B is ahead on both splits: +0.015 product on dev, +0.005 on the holdout. The dev interval of one run is
  about ±0.025 and the holdout's ±0.05 (bootstrap, `make eval`), so the holdout alone would not decide it; the
  gain is in extraction (+0.010 on dev over 4800 scored fields), where the interval is narrower.
- Julien's replay of 70B readings with decide v10 gave 0.9755 on dev and 0.9773 on the holdout, an independent
  run of the same comparison with the same result.
- The 70B fails on some invoices: 4 of 300 on dev (0 of 100 on the holdout) end in a `JSONDecodeError`, the
  answer breaks off at about character 1200, and a retry repeats it. `extract.extract` then lets the 8B read
  that invoice and records the failure in `raw["_fallback"]` (PR 14).
- Cost: 246 s for the 100 holdout invoices with an empty cache and 8 parallel requests, about 2.5 s per
  invoice against about 0.7 s with the 8B. For 200 test invoices that is under 10 minutes.

### Decision

- `LLM_ROUTE=all` with `LLM_NAME_STRONG=apertus-v1-5-70b` and `LLM_NAME=apertus-v1-5-8b`: the 70B answers every
  question, the 8B reads an invoice the 70B fails on. `.env.example` carries these values.
- Both model ids are pinned in the environment and named in the report; the answer cache (`cache/llm`) is
  committed with the final submission, because the gateway is not bit-deterministic at temperature 0
  (7 of 300 dev invoices changed one field on a rerun with an empty cache).
- `none` and `hard` stay in the code; `hard` was not measured again with decide v10. The `vat` route went
  with the separate VAT question, which added no correct refusal under decide v10.
