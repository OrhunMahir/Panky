# PaddleOCR-VL pilot (offline, dev only): stopped at step 2

**Result: no clear gain, so we stopped (stop rule).** On the 13 false refusals of the damaged copies, PaddleOCR-VL
reads a missing key field that RapidOCR misses on 3 invoices. Only 1 of them (doc-3932ad008ce0, UID) would
plausibly flip to `pay`; the other 2 still miss a field neither OCR reads, or are refused by the VAT rule. On all
100 damaged copies and on the clean invoices, RapidOCR finds the labelled value more often than PaddleOCR-VL.
VL was not put into the pipeline, so step 3 (Apertus replay) was not run.

## Setup
- Model: `PaddlePaddle/PaddleOCR-VL-1.6`, revision `132c45f52c0a26ed5a6b2f6bd8e3985794cc27dd`,
  `model.safetensors` sha256 `85a479d506a11e724e7285d395c551be69f41dbc16b6342d3cacfb189aed71db`. Licence: Apache-2.0
  (model card and LICENSE file of that revision).
- Use: plain transcriber only. The only prompt is the card's `OCR:` (page image in, text out). No field prompts, no
  structured output. Greedy decoding, seed 0, vLLM, 1x L4 on Hugging Face Jobs (`vl_vllm.py`), 22 min, about 0.30 USD.
  Not in the scored pipeline, not in any CSV.
- Rotation: the damaged pages are turned by 0/90/180/270 degrees. Per page the job tries the four turns with a
  48-token probe and keeps the one with the highest mean log-probability.
- Inputs: the first 100 dev invoices, (a) the damaged copies (`make degrade SPLIT=dev LIMIT=100`, seed 7), (b) the clean
  originals. Never test invoices, no Kaggle upload.
- Baseline: RapidOCR as in `src/panky/ocr.py` at main `1f8a6b5`, both views (`document_text` + `view_text`). The clean
  invoices come from the committed `cache/ocr`; the damaged copies were read locally (`base_ocr.py`), since
  `cache/ocr` has no damaged copies.
- Match (`compare.py`): the labelled value appears in the text, ignoring case, spaces, `. - ' / , :`. Amounts are also
  tried with a decimal comma, dates as DD.MM.YYYY, DD.MM.YY and YYYY-MM-DD.

## Field found in the text, per OCR (count of labelled fields)

Damaged copies (100 invoices):

| field | both | base only | VL only | neither |
|---|---|---|---|---|
| number | 92 | 5 | 3 | 0 |
| iban | 79 | 13 | 2 | 2 |
| uid | 68 | 14 | 2 | 5 |
| total | 82 | 13 | 1 | 0 |
| subtotal (net) | 84 | 16 | 0 | 0 |
| reference | 48 | 7 | 6 | 2 |
| issued_on | 67 | 8 | 4 | 21 |
| due_on | 64 | 5 | 10 | 21 |
| **all** | **584** | **81** | **28** | **51** |

Clean invoices (100):

| field | both | base only | VL only | neither |
|---|---|---|---|---|
| all fields | 656 | 45 | 0 | 43 |

On clean invoices VL never finds a value that RapidOCR misses. 62 of the 100 clean invoices had at least one page
where the rotation probe picked a wrong turn or the output hit the 4096-token cap (repetition). On the other 38 the
count is still 200 both / 4 base only / 0 VL only. About 21 dates per set are "neither" in both OCRs: they are
printed in a form the matcher does not try (for example spelled-out months). That affects both sides equally.

## The 13 false refusals on the damaged copies

Refusal reasons from Ulaş's detail file (`ulas/degraded-detail`, `runs/degraded_dev100_main_detail.jsonl`, main
`e0d980d`). "Missing" means the pipeline refused for a field it did not read.

| invoice | refused for | the field in base / VL text | could VL flip it? |
|---|---|---|---|
| doc-012a8d7faaf8 | vat_implausible | n/a | no (VAT rule) |
| doc-01923a4d70d5 | missing number | number in both | no (not an OCR miss) |
| doc-04916c5389a0 | missing uid, VAT | uid in neither | no |
| doc-16d52538f5be | vat_implausible | n/a | no |
| doc-2176af276782 | missing iban | iban in both | no (not an OCR miss) |
| doc-26929a84e62e | vat_implausible | n/a | no |
| doc-29cc9b7acf52 | vat_implausible | n/a | no |
| doc-31a9e4663d56 | vat_implausible | n/a | no |
| doc-36ebc6c52d7c | missing uid, number | number VL only, uid in neither | no (uid still missing) |
| doc-3930c9d3cd8b | missing iban, VAT | iban in neither | no |
| doc-3932ad008ce0 | missing uid | uid VL only | maybe |
| doc-463d725f31d5 | vat_implausible | n/a | no |
| doc-556c87eec7cd | missing uid, iban, VAT | uid and iban VL only | no (VAT rule) |

Across the 13 invoices and all fields: both 70, base only 9, VL only 9, neither 11.

## Caveats
- 3 of the 13 damaged copies (doc-012a8d7faaf8, doc-26929a84e62e, doc-463d725f31d5) and 4 other copies are not
  byte-identical to Ulaş's run (7 of 100 in all; probably a different JPEG library on this Mac). The pages look the
  same, but those copies may read slightly differently.
- The rotation probe is a simple heuristic. The official PaddleOCR-VL pipeline uses a separate orientation and layout
  model, which we did not use, so that VL stays a pure page transcriber. A better rotation step would help VL on the
  clean set, but even on correctly turned clean pages VL found nothing RapidOCR missed.
- Data: the 200 dev PDFs went to a private Hugging Face dataset of Batu's account for the GPU job. The invoices are
  synthetic and CDLA-Permissive-2.0 (see LICENSE-DATA), so this is allowed. It was paid from the hackathon's
  Hugging Face credit.

## Files
- `vl_vllm.py`: the GPU job (HF Jobs, `hf jobs uv run --flavor l4x1 vl_vllm.py <private dataset>`).
- `base_ocr.py`: RapidOCR baseline for the damaged copies (run from the repo root with `PYTHONPATH=src`).
- `compare.py`: the presence table (`python compare.py data/train.csv <base.json> <vl.json>`).
