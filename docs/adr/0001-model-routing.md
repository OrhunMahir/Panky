# ADR 0001: Apertus 8B by default, 70B routing available but off

- Status: accepted (Fri 4 Dec, Orhun)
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
