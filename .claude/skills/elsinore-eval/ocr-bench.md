# OCR ceiling benchmark

Answers one question per OCR engine: **of the values the employee extracted, how many does this engine's text contain at all?** That share is the extraction *ceiling*: Apertus cannot copy a value the OCR never produced. Comparing the ceiling with the per-field scores in `eval/runs.csv` splits every error into "the OCR missed it" and "Apertus copied it wrong".

## Running it

- `make ocr-bench ENGINES=pdftext,docling SPLIT=dev LIMIT=50`: reads the original training PDFs.
- `make degrade SPLIT=dev LIMIT=50`, then `make ocr-bench ENGINES=... LIMIT=50 DEGRADED=1`: the same on degraded copies (rotated, stained, struck through, blurred, JPEG), which is what the test invoices look like.
- Engines (a missing one stops with its install command):
  - `pdftext`: the PDF's own text layer. Free and exact, but digital PDFs only.
  - `docling`: IBM's document converter (MIT). Layout, reading order and tables; scanned pages go through RapidOCR (PaddleOCR's models on ONNX), never macOS Vision, which is closed. Fast (~0.7 s/page on a Mac CPU) but it does not turn rotated pages upright.
  - `paddle`: Baidu's PaddleOCR (Apache-2.0). Detects text-line orientation, so rotated scans and photos survive; ~12 s/page on a Mac CPU.
  - `apertus`: Apertus vision via the gateway, asked to transcribe verbatim. Use `LIMIT=50`: each page is a gateway call.
- OCR text is cached per engine and file hash in `eval/cache/ocr/` (git-ignored), so reruns are free. Results merge into `eval/ocr_bench/results.csv` and `results.md` (commit both).

## What is tested

One pass/fail test per (invoice, field) whose answer is not null, comparing as the scorer compares: names, number and address parts ignore case and extra spaces; IBAN and reference ignore all spaces; the UID ignores a trailing MWST/TVA/IVA/VAT; amounts also match printed forms like `1'234.50`, `1.234,50`, `189.–`; dates also match `03.12.2025`, `3. Dezember 2025` and the FR/IT/EN month names. Currency and country are not tested: invoices often imply them rather than print them.

## Reading the result

`results.md` holds two tables: engine × field with a **weighted ceiling** (the scorer's field weights), and engine × format with seconds per page.

- Pick the engine with the highest weighted ceiling on **degraded** pages that fits the time budget; route digital PDFs to `pdftext` if it ties.
- A field with a low ceiling across all engines is an OCR problem: crop and re-read that region, or let Apertus vision try that field.
- A field with a high ceiling but a low score in `eval/runs.csv` is an Apertus problem: fix the prompt or the code that normalises its output.
- Paste the weighted-ceiling line and the decision into the chat; the report cites `results.md`.
