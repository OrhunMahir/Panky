# Tonight's plan (Fri 4 Dec, written 20:16 CET)

Goal: beat the public leader (0.99707). Today: **0.95990** (PR #42, `submissions/final_test_ocr2.csv`, reproducible byte for byte).
Public split: extraction ~0.991, decisions ~0.969, i.e. ~3 wrong pay/not_pay decisions. One decision ~ 0.01.
Realistic target if all lands: ~0.97–0.99. This plan will be updated when the Fable deep review arrives (~21:00).

## Rules for everyone
- Answers only from Apertus (6a(i)). Open-weights / OSI helpers only, listed in the report.
- No looking at single test invoices, no tuning on test (6c(ii)). Never infer or write which half a test invoice is scored in (6c(iii)).
- Every change on **its own branch**, PR into main. **Julien merges** (decide.py is his).
- Acceptance gate: measured on dev 300, damaged copies, and holdout once. **Zero new wrong decisions** on dev/holdout, no new false pay on damaged copies. Aggregate test firing rate in line with dev.
- **No Kaggle upload without Orhun's written OK.** Don't upload two files that differ by only 1–2 decisions.
- Commits: our own names, no assistant trailers.
- PR #42 file stays pick 1 until something beats it on all gates. PR #48 is **not** a pick as written (can pay a tampered-net invoice).

## Who does what

| Who | Task | Files | Time | Done when |
|---|---|---|---|---|
| **Ulaş** (first!) | 1. Damaged replay must use the damaged PDF/OCR, not the original (`replay.py` resolver, assert source fingerprint, recompute signals). 2. Submission mode fails loudly: missing IDs, empty/invalid extraction, exhausted retries, OCR failure → non-zero exit, CSV written only after validation. | `src/evaluation/replay.py`, `src/panky/run.py`, tests | ~1–1.5 h | Re-measured damaged-copy baseline posted; tests for 429/timeout/empty answer |
| **Batu** | 1. Per-vendor invoice-number format from the vendor table (PR #52 idea 4): a number that fits the known vendor's format is accepted. 2. Forbidden labels in code (delivery date, customer no.) so they're never taken as invoice date/number. Offline, no gateway. | `src/panky/decide.py` (PR for Julien) | ~2 h | Dev/holdout/damaged replay numbers in PR; test `missing:number` count vs dev |
| **Orhun** (+ Claude) | Re-read before refusing: when the only refusal reasons are reading-related (`missing:number`, `vat_implausible*`, `missing:uid/iban/total`), re-OCR that region (deskew/crop/higher DPI) and ask Apertus for just that field; refuse only if the second read confirms. Keep true-blank and tampered dev invoices as controls. | `src/panky/extract.py`, `ocr.py` | ~2–3 h + runs | Zero new false pays on controls; gain on damaged copies |
| **Julien** | Medium OCR runs (two readings, already running). Then merge passing PRs, one combined run (dev, holdout once, test) with 70B, commit cache, `make reproduce`, manifest entry. | `ocr.py`, caches, `submissions/` | ~3 h + 2–3 h | New final candidate reproducible; Orhun OKs upload |
| Optional | Deskew tilted pages before OCR (if time/limit left) | `ocr.py` | ~1.5–2.5 h | Same gates |

Orhun's medium-OCR single-reading run (from Julien's note) is optional if machine time allows.

## Timeline
- 20:30 start. Ulaş's replay fix first: others measure damaged copies with it.
- ~23:00–23:30 individual PRs ready.
- ~23:30–02:00 Julien merges, combined run, cache commit, reproduce check.
- Sat 10:00 freeze. Sat 14:10 delivery buffer: repo public, demo link in report (still `TODO link`), picks marked on Kaggle.
- Final picks: pick 1 = best reproducible candidate that passed all gates (else PR #42), pick 2 = PR #42 or the 0.947 file (`526d15f`).
