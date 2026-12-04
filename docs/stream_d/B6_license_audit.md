# B6: Licence and sovereignty audit

> **Status (Fri 4 Dec, 19:00):** rechecked on `main` b1c1b0d (final code PR #42 + #44). Closed-endpoint grep of
> `src/`, `utils/`, `app/`, `Makefile`, `.env.example` (openai.com, api.anthropic, cohere, googleapis, azure, amazonaws,
> mistral.ai, gemini): 0 hits; the only external host in code is the SVG namespace `www.w3.org`. Since `8962efa` only
> the optional `demo` group changed: `jinja2` 3.1.6, `starlette` 1.10.0, `uvicorn` 0.55.0 (all BSD-3-Clause, already in
> `uv.lock` as dependencies of other packages; no new package locked). Runtime dependencies unchanged.

Owner: Batu (Stream D). Checked Fri 4 Dec 2026 against `main` at commit `8962efa` (`pyproject.toml`, `uv.lock`,
every import and URL in `src/`, `utils/`, `app/`, `Makefile`, `.env.example`). Licences from PyPI metadata of the
exact locked versions. Rules checked: Apertus v1.5 does the core AI task; helper models open weights; no
closed API at runtime; open-source code under an OSI licence with no commercial limits (Kaggle rules).

## Verdict

**No rule violation found.** The runtime path calls one model endpoint, Apertus, configured only through
`LLM_BASE_URL` / `LLM_NAME` / `LLM_API_KEY`. No closed endpoint appears anywhere in the code (searched for
`openai.com`, `anthropic`, `cohere`, `googleapis`, `generativelanguage`, `azure`, `aws`, `mistral.ai`, `gemini`:
0 hits in `src/`, `utils/`, `app/`). The only URLs are the Swiss Keera gateway (`.env.example`) and the uv
installer (`Makefile`, build time). All 47 runtime packages carry permissive OSI licences.

Three points to keep in view (none blocks the submission):

1. **RapidOCR model files must stay bundled.** RapidOCR 3.10.0 ships its default ONNX models (PP-OCRv6 small
   det/rec + mobile cls) inside the wheel, and we confirmed it runs **with the network blocked** (test page read
   correctly, no download). Its config also lists download URLs on `modelscope.cn` for other model variants: if
   anyone changes `RapidOCR()` to a non-default model, the first run would download from a server in China.
   Keep the default, or vendor the model file and set `model_path` explicitly.
2. **The optional `ocr` group (Docling, PaddleOCR, PaddlePaddle) is benchmark-only.** It pulls PyTorch and NVIDIA
   CUDA wheels (NVIDIA proprietary licences) and two LGPL packages (`crc32c` via `bce-python-sdk`,
   `python-bidi`). None is imported by the runtime pipeline (`src/panky/`); they are used only in
   `src/evaluation/ocr_bench.py`. Fine as dev tooling; do not move them into the main dependencies without
   re-checking. If the OCR winner changes to PaddleOCR, redo this audit.
3. **`openai` is the HTTP client, not OpenAI.** It is imported only in `src/evaluation/ocr_bench.py` and points at
   `LLM_BASE_URL`; the runtime client (`src/panky/llm.py`) uses `httpx`. A judge grepping for "openai" will find
   it: the report should say so in one line.

## Models

| Model | Version | Licence | Where | Role | Status |
|---|---|---|---|---|---|
| Apertus v1.5 70B (primary) / 8B (fallback) (`swiss-ai`) | ids `apertus-v1-5-70b` / `apertus-v1-5-8b` (pinned revision: see REPORT section 8) | Apache-2.0 (verify on the model card; HF blocked from my sandbox) | runtime | extracts every field, second focused read | OK, required by the rules |
| PP-OCRv6 small det + rec, PP-OCR mobile v2.0 cls (bundled in `rapidocr` 3.10.0) | 3.10.0 | Apache-2.0 | runtime, local CPU | OCR text as evidence only | OK, open weights |
| Docling layout models, PaddleOCR (optional `ocr` group) | docling 2.156.0, paddleocr 3.8.0 | MIT / Apache-2.0 | dev only (OCR benchmark) | comparison | OK, not shipped at runtime |
| Claude Fable 5.2, Opus 5.5, Sonnet 5.5, Haiku 5.5 (Anthropic) | as used Dec 2026 | proprietary | dev only: coding assistant | writing code, analysis | OK: allowed for coding, never at runtime, never for labelling data |

## Runtime dependencies (main group, `uv.lock`)

| Package | Version | Licence | Status |
|---|---|---|---|
| annotated-types | 0.8.0 | MIT | OK |
| anyio | 4.16.0 | MIT | OK |
| certifi | 2026.11.20 | MPL-2.0 | OK (weak copyleft, file-level; used unmodified) |
| cffi | 2.1.1 | MIT-0 | OK |
| charset-normalizer | 3.5.3 | MIT | OK |
| colorlog | 6.12.0 | MIT License | OK |
| cryptography | 51.0.1 | Apache-2.0 OR BSD-3-Clause | OK |
| flatbuffers | 25.12.19 | Apache 2.0 | OK |
| h11 | 0.16.0 | MIT | OK |
| httpcore | 1.0.9 | BSD-3-Clause | OK |
| httpcore2 | 2.17.2 | BSD-3-Clause | OK |
| httpx | 0.29.0 | BSD-3-Clause | OK |
| httpx2 | 2.17.2 | BSD-3-Clause | OK |
| httpx2-jsfetch | 1.0 | BSD-3-Clause | OK |
| idna | 3.20 | BSD-3-Clause | OK |
| jiter | 0.19.0 | MIT | OK |
| numpy | 2.3.5 | BSD-3-Clause | OK |
| omegaconf | 2.4.0 | BSD-3-Clause | OK |
| onnxruntime | 1.32.0 | MIT License | OK |
| openai | 3.63.0 | Apache-2.0 | OK |
| opencv-python-headless | 5.1.0.95 | Apache 2.0 | OK |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause | OK |
| pandas | 2.3.3 | BSD 3-Clause License | OK |
| pdfminer-six | 20260107 | MIT | OK |
| pdfplumber | 0.11.11 | MIT License | OK |
| pillow | 13.0.0 | MIT-CMU | OK |
| protobuf | 7.36.2 | 3-Clause BSD License | OK |
| pyclipper | 1.4.0 | MIT | OK |
| pycparser | 3.12 | BSD-3-Clause | OK |
| pydantic | 2.14.4 | MIT | OK |
| pydantic-core | 2.50.5 | MIT | OK |
| pypdfium2 | 5.15.2 | Apache-2.0 / BSD-3-Clause (+ PDFium BSD-3) | OK |
| python-dateutil | 4.0.0 | BSD-3-Clause | OK |
| pytz | 2026.6 | MIT | OK |
| pyyaml | 6.0.2 | MIT | OK |
| rapidocr | 3.10.0 | Apache-2.0 | OK |
| requests | 2.34.2 | Apache-2.0 | OK |
| shapely | 2.2.0 | BSD-3-Clause | OK |
| six | 1.17.0 | MIT | OK |
| sniffio | 1.3.1 | MIT OR Apache-2.0 | OK |
| tqdm | 4.70.1 | MPL-2.0 AND MIT | OK (weak copyleft, file-level; used unmodified) |
| truststore | 0.10.5 | MIT | OK |
| typing-extensions | 4.16.0 | PSF-2.0 | OK |
| typing-inspection | 0.4.5 | MIT | OK |
| tzdata | 2026.6 | Apache-2.0 | OK |
| urllib3 | 2.8.0 | MIT | OK |
| zxing-cpp | 3.2.1 | Apache-2.0 | OK |

Dev-only groups: `demo` (streamlit, Apache-2.0), `dev` (kaggle Apache-2.0, pytest MIT, reportlab BSD, ruff MIT),
`ocr` (see point 2). 150 optional/dev packages checked; the only non-permissive ones are the NVIDIA/LGPL
packages pulled by the `ocr` group.

## Data

Kaggle competition data (synthetic, fictional invoices and `elsinore.sqlite`): kept in `data/`, gitignored. The
data is CDLA-Permissive-2.0. Some of it is shared in the repository (six demo PDFs, the red-team PDFs, the OCR
text and the cached Apertus answers), so `LICENSE-DATA` lists those parts and carries the agreement text, as its
section 3 asks. (Corrected Fri 4 Dec: this line used to say the data is never redistributed.)

## Sovereignty (paragraph for the report)

At runtime Panky needs no service outside the premises. Every invoice is rendered, OCR-read and QR-decoded on
the local machine with open-source code (pypdfium2, RapidOCR with its bundled Apache-2.0 PP-OCR models,
zxing-cpp); we verified the OCR step runs with the network blocked. The only model call goes to Apertus v1.5,
whose endpoint is a single setting: during the event the Swiss Keera gateway operated at CSCS, in production a
local vLLM server, with no code change. The decision step reads a local SQLite database. LLM answers and OCR
text are cached on local disk, and logs keep prompt hashes, not invoice content. All runtime dependencies are
under permissive OSI licences (MIT, BSD, Apache-2.0, two MPL-2.0 packages used unmodified). Closed models
(Claude) were used only as coding assistants during development, never at runtime and never to label data.
