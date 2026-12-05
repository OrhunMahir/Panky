# Single-digit OCR repair

The branch adds a final check for a reading-only refusal. The decision policy was frozen at `4e2a89c`, based on `main` at `9d6ff16`, before the holdout and test runs.

## Labelled results

| Cohort | Invoices | Eligible refusals | Apertus digit questions | Wrong refusals, before → after | False pays, before → after | New wrong decisions | New false pays | Competition score, before → after |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Dev | 300 | 63 | 0 | 1 → 1 | 0 → 0 | 0 | 0 | 0.99483140 → 0.99483140 |
| Holdout, one frozen evaluation | 100 | 26 | 0 | 0 → 0 | 0 → 0 | 0 | 0 | 0.99530769 → 0.99530769 |
| Damaged dev, seed 7 | 100 | 28 | 0 | 13 → 13 | 0 → 0 | 0 | 0 | 0.79038462 → 0.79038462 |

The measurements show zero regressions and zero rescues. The recognizer found low-confidence digits somewhere on 26 of 28 eligible damaged invoices. It located a line for the field behind the refusal on only two. Neither line had a low-confidence digit inside that field. On clean dev it located the target on 15 of 63 eligible refusals, again with zero low-confidence digits inside those tokens. The positive path through Apertus was exercised with a mocked model in regression tests. These runs provide no measured score gain.

Clean dev and holdout use hash-bound Apertus readings from the small OCR reader with tilt-aware rows. Replaying those readings with the current rules produced the one existing dev false refusal above. The frozen OCR cache on this base has 0 of 609 medium-reader dev pages. The clean scores therefore describe this labelled reader configuration. The test comparison uses all three production readers. [Clean source readings](../tilt_rows)

The damaged cohort comprises the first 100 sorted dev IDs, degraded at 150 dpi with seed 7. All 100 PDF hashes matched the regional pilot manifest. The compressed fixture contains the historical small-reader Apertus outputs. Its producing baseline CSV reproduced with SHA-256 `5067983e560e9d29fefaccd20e775d8997855feceff32770553f83ba824b1c89`. The table evaluates both sides with the current rules. The damage generator includes 90°, 180° and 270° rotations. [Fixture provenance](https://github.com/OrhunMahir/Panky/tree/09e5ec0/eval/regional_damage) · [Damage generator](../../src/evaluation/degrade.py)

## Test decisions

**0 of 200 decisions changed** against the three-reader baseline rebuilt on `9d6ff16`. The aggregate difference against the previously uploaded C7 file is also **0 of 200 decisions**. The digit candidate is byte-identical to the rebuilt baseline. Its full-file SHA-256 is `68118c0e92e0a322ccafbc6178161c8214d021ab76aa7fda200e05083771ed7b`. The historical C7 file has a different digest. [Historical submission manifest](../../submissions/MANIFEST.md)

## Acceptance conditions

1. Every contributing baseline reader must refuse. The union of its reasons and fraud signals must contain only the supported missing-field or VAT reasons. Blacklist, duplicate, differing recorded IBAN, failed printed IBAN checksum and unresolved invoice-number reasons veto repair.
2. The primary reader runs the pinned PP-OCRv6 small recognizer at 3×. It reads the ONNX predictions before RapidOCR's `CTCLabelDecode`. A nonblank CTC run contributes one character. A blank separates repeated digits. At the strongest frame for that character, a digit below 0.90 keeps digit alternatives among the five highest-scoring vocabulary entries, with their probabilities. The bidirectional 8/3, 1/7, 5/6 and 0/8 confusions extend only those uncertain positions. Each proposal changes one digit. [OCR implementation](../../src/panky/digit_ocr.py)
3. Code requires exactly one distinct valid field/value across all proposals. IBAN uses the country length and mod-97. UID uses its Swiss check digit and excludes the customer UID. For a net or gross amount, labelled counterpart amounts and printed VAT rows must reconcile to the exact gross cents. A printed tax amount itself can be checked on a single-rate summary with both net and gross independently printed. The same field and value must then appear on the same page of the independent 4.5× contrast-adjusted reading. Conflicting values for the role veto the change. [Candidate checks](../../src/panky/digit_repair.py)
4. Apertus v1.5 70B receives the independent invoice text and the marked line. It must copy the literal field value and line and answer `pay`. The output field is parsed from that model string. A confirmed tax amount affects only the decision because the CSV has no tax field. The full payment checks run on the new reading, including the company records, and the checked identity and amounts must agree with the model fields. Missing cache entries fail offline replay. [Decision path](../../src/panky/digit_run.py) · [Regression tests](../../tests/digit_repair_test.py)

## Offline reproduction

Install the dependencies pinned in `uv.lock` and provide the official competition data under `data/`. These commands use committed OCR and Apertus evidence and work without a `.env` file.

```sh
make reproduce
make digit-dev
make digit-holdout
uv run --offline --no-sync python -m evaluation.degrade --split dev --limit 100 --seed 7
make digit-damaged
```

`make reproduce` rebuilds the three baseline readings, combines them, runs the frozen digit check and verifies the full output against the committed SHA-256. The output is `runs/digit_repair_test.csv`. The evidence and fixture are distributed under the competition data licence. [Expected digest](reproduce.sha256) · [Data licence](../../LICENSE-DATA)
