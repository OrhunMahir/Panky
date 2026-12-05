<img src="docs/deliverables/assets/panky_paw.png" alt="Panky logo: a bear's paw" height="84" align="right">

# Panky: To pay, or not to pay

**Team Panky** · Hack Apertus Basel, 4–5 Dec 2026 · challenge by Artificialy · Kaggle `hackapertus-artificialy`
Orhun Mahirogullari · Julien Hartzer · Ulaş Salkaya · Batu Dallıağaç

Panky reads every invoice of Elsinore Research AG (PDF, scan or phone photo; German, French, Italian or English),
returns the fields a payment needs exactly as printed, and decides `pay` or `not_pay`, with reasons a clerk can read.

> **Apertus reads. Code decides. A person has the last word.**

## Deliverables

| What | Where |
| --- | --- |
| Technical report, PDF (4 pages, LaTeX source in [docs/report/](docs/report/)) | [Panky_Report.pdf](Panky_Report.pdf) |
| Technical report, full write-up | [technical_report.md](technical_report.md) |
| Pitch deck: the invoice on the clerk's desk (7 min, 10 beats; finals 5 min with `#finals`) | [panky_invoice_pitch.html](docs/deliverables/invoice_deck/panky_invoice_pitch.html) (download, open in Chrome), [Panky_Pitch_Invoice.pdf](docs/deliverables/invoice_deck/Panky_Pitch_Invoice.pdf), [speaker notes](docs/deliverables/invoice_deck/speaker_notes.md) |
| Demo video (1 min 58 s) | [YouTube](https://youtu.be/bZZ_1aXL6hY), file [docs/demo/panky-demo.mp4](docs/demo/panky-demo.mp4) |
| Final Kaggle submissions | **C12** (commit `27909dd`, public **1.00000**) and **C11-OCR**, the same pipeline without any vision model (public 0.99792); every upload with its commit and SHA-256 in [submissions/MANIFEST.md](submissions/MANIFEST.md) |
| The pen test (live demo: handwriting on a printed invoice) | [eval/pen_test/](eval/pen_test/) |
| Jury game "Be the clerk" (QR code, play on a phone) | [docs/game/](docs/game/): <https://julienlmu.github.io/panky-be-the-clerk/> |
| Answers for the judges: deployment, VRAM, latency, 1,000 documents an hour, cost | [docs/JUDGING_TECHNICAL.md](docs/JUDGING_TECHNICAL.md) (technical), [docs/JUDGING_STORY.md](docs/JUDGING_STORY.md) (the story) |

## Results

| | |
| --- | --- |
| Kaggle public (about 100 test invoices) | **1.00000** (C12); 0.99792 with three OCR readings and no vision model |
| Dev, 300 training invoices | 0 false pays, 0 false refusals |
| Apertus 8B alone, one OCR reading, dev | all 300 decisions right, extraction 0.992 (one 24 GB GPU) |
| Red team, 28 tampered invoices | all 24 attacks refused (injections, overprinted IBANs, fake QR codes) |
| Pen test, handwriting on phone photos | instructions to the AI (EN, DE), a new total, a new IBAN: refused; a harmless note: paid |

How each number was measured, and what we tried and dropped, is in [technical_report.md](technical_report.md);
every evaluation run is a row in [eval/runs.csv](eval/runs.csv) with its commit, model and predictions hash.

## How it works

```
PDF / scan / photo ──> four readings of every page: three open OCR readings (PP-OCR) + one transcription by an
                       open-weights vision model (Qwen3-VL-32B, transcription only)
                   ──> Apertus v1.5 70B (8B fallback) reads every field from each reading, temperature 0, JSON schema
                   ──> code checks: check digits, printed-on-page, VAT arithmetic, strict Swiss QR-bill, injection scan
                   ──> code decides: 9 rules vs. the vendor master, blacklist and paid invoices
                   ──> pay / not_pay + reasons, shown next to the page on the demo site (app/web.py)
```

## Run it

You need [uv](https://docs.astral.sh/uv/) and the data of the competition in `data/` (see [Get the data](#get-the-data)).
These commands work on Linux, macOS and Windows (on Windows, set `PYTHONUTF8=1` first).

```shell
uv sync --group demo
cp .env.example .env        # then set LLM_API_KEY, and LLM_BASE_URL for your own server

# The 200 test invoices: PDF files in, submission.csv out (the final model routing)
LLM_NAME=apertus-v1-5-8b LLM_NAME_STRONG=apertus-v1-5-70b LLM_ROUTE=all \
    uv run --env-file .env python -m panky.run --split test --out submission.csv

# The site, on http://localhost:8000: works without a key and without the data, from recorded answers
# (add --env-file .env after "uv run" to try the live tricks and to drop new invoices: they ask Apertus)
uv run --group demo python app/web.py

# The same results in a simpler demo, as a backup
uv run --group demo streamlit run app/demo.py
```

| To do this | Run |
| --- | --- |
| Try it on 5 invoices first | add `--limit 5` to the `panky.run` command |
| Score the training invoices | `uv run --env-file .env python -m panky.run --split train --out train_submission.csv`, then `make score PREDICTIONS=train_submission.csv` |
| Attack it with the red-team set | the three commands at the top of [eval/red_team.py](eval/red_team.py) |
| Run the pen test | [eval/pen_test/README.md](eval/pen_test/README.md) |
| Run everything on your own server, offline | [docker/compose.yml](docker/compose.yml) |
| Run the tests (no network, the model is mocked) | `make test` |

## Reproduce the final submissions (Kaggle rule B7)

Apertus on the shared gateway is not bit-deterministic at temperature 0, so every model answer and every page text
of the final runs is committed in `cache/`. With the model server unreachable and no GPU:

```shell
make reproduce-c12                               # final 1, on main: rebuilds submissions/candidate_c12_test.csv byte for byte
make reproduce-c11-ocr                           # final 2, on main: the same without the vision model (public 0.99792)
git checkout a2f66f7 && make reproduce-c10       # an earlier candidate: submissions/candidate_c10_test.csv
```

The vision transcriptions were made once with `src/panky/vlm_transcribe_job.py` (Qwen3-VL-32B-Instruct at a pinned
revision, vLLM, bfloat16, on one H200; one 80 GB GPU is tight) and are read from `cache/ocr/`.

## How we follow the rules

| Rule | How |
| --- | --- |
| Apertus at the core (B6 a i) | Apertus v1.5 extracts every field; code only checks, corrects and combines its answers and makes the decision. |
| Runtime models (B6 a iii) | Only Apertus v1.5 70B / 8B and open-weights helpers: PP-OCR (RapidOCR) for OCR, Qwen3-VL-32B-Instruct for page transcription. No closed model or proprietary AI API at runtime. The `openai` package is only the client for the OpenAI-compatible API of the Apertus gateway. |
| Infrastructure (B6 a iv) | On premise or air-gapped (`docker/compose.yml`: Apertus on vLLM, OCR models bundled, local SQLite), or the sovereign Swiss cloud: only `LLM_BASE_URL` changes. |
| Disclosure (B6 a v) | Every model of development and runtime, with version and role: technical report, section 8. |
| Test invoices (B6 c) | No test answer was written by hand. Once, on 4 Dec, a rule was written from a test page; it was removed (PR #31) before any final and is disclosed in the report. Final picks were fixed in writing before the closest uploads ([submissions/MANIFEST.md](submissions/MANIFEST.md)). |
| Commit and weights (B7 c, d) | The report names the commit and model revisions of each final; `make reproduce-c12` rebuilds it. |
| Open source (C6 b) | Code under Apache-2.0 ([LICENSE](LICENSE)); competition data shared here under CDLA-Permissive-2.0 ([LICENSE-DATA](LICENSE-DATA)); the report under CC-BY-4.0. |
| Secrets | Model settings only from the environment (`LLM_NAME`, `LLM_BASE_URL`, `LLM_API_KEY`); `.env` is ignored by Git. |

## The repository

The template's layout is kept as it is.

| Path | What it is |
| --- | --- |
| `README.md`, `technical_report.md`, `challenge_description.md`, `LICENSE` | The template files: this page, the report, the challenge (unchanged), Apache-2.0 |
| `Panky_Report.pdf` | The technical report as PDF (LaTeX source [docs/report/](docs/report/)) |
| [docs/deliverables/invoice_deck/](docs/deliverables/invoice_deck/) | The pitch deck (HTML and PDF), its speaker notes and source |
| `Panky_Pitch.pdf` | An earlier 10-slide deck (source [docs/deliverables/](docs/deliverables/)); the pitch we give is the invoice deck above |
| `src/panky/` | The pipeline: OCR (`ocr.py`), Apertus (`llm.py`, `extract.py`), QR (`qr.py`), checks, decision (`decide.py`), guardrails (`guard.py`), combining the readings (`second_opinion.py`, `agreement.py`, `vision_codes.py`) |
| `src/evaluation/` | Dev / holdout split, scoring tables, OCR benchmark, degraded copies |
| `utils/` | The template's model of an extraction and the scoring code (unchanged) |
| `tests/` | The tests (`make test`) |
| `app/` | The demo site (`web.py`) and a simpler demo (`demo.py`) |
| `eval/` | Evaluation runs (`runs.csv`), the red-team set, the pen test, robustness results |
| `submissions/` | Every uploaded file and the manifest of commits, hashes and scores |
| `cache/` | OCR text, QR codes and Apertus answers of the final runs (rule B7 d) |
| `docker/` | Offline deployment: Apertus on vLLM plus the pipeline |
| `docs/` | Business value, the clerk's handbook, the demo video, and the team's working notes ([docs/README.md](docs/README.md)) |
| `CLAUDE.md`, `FINDINGS.md`, `.claude/` | The team's working rules and data notes, and the coding-assistant tooling we brought (development only, [.claude/ECC_PROVENANCE.md](.claude/ECC_PROVENANCE.md)) |
| `data/` | The competition data, on your machine only: Git ignores it |

## AI tools and template used

Built on the official template [HackApertus/basel-artificialy](https://github.com/HackApertus/basel-artificialy). During development the team used AI coding assistants: Claude Code (Claude Fable 5.2, Opus 5.5, Sonnet 5.5, Haiku 5.5) and OpenAI Codex, for writing code, reviews and documents. They were never used at runtime and never to produce labels or test answers; at runtime only Apertus and the open models listed in the technical report (section 8) run.

## Get the data

1. Run `make install`. It installs [uv](https://docs.astral.sh/uv/) if you do not have it, then the environment
   into `.venv`.
2. Join [the competition on Kaggle](https://www.kaggle.com/competitions/hackapertus-artificialy) and accept its rules.
   Then run `make download-data`, which downloads the data into `data/`. It needs your Kaggle API token
   (<https://www.kaggle.com/settings/api>, **Generate New Token**), saved in `~/.kaggle/access_token` with
   `chmod 600`, or set as `KAGGLE_API_TOKEN`. Without one, download the data from the competition's Data tab and
   unzip it into `data/`. If the download answers `403 Forbidden`, your account has not accepted the rules.

## Utilities (from the template)

`utils/` holds the code Kaggle scores a submission with.

| Module | What it holds |
| --- | --- |
| `constants.py` | The columns of a submission, the values of a currency, a country and a decision, the fields that are scored and their weights |
| `models.py` | `InvoiceExtraction`, the model of an extraction, a prediction, a ground truth and the scores |
| `metric.py` | How a submission is read and scored |
| `score.py` | The command behind `make score` |
| `logging_setup.py` | `setup_logger`, the logging of a run |

`make score PREDICTIONS=train_submission.csv` scores predictions for training invoices against `data/train.csv`;
add `ONLY_SUBMITTED=true` to score only the invoices the file holds.

## License

All Hack Apertus projects are open source ([Terms & Conditions](https://hackapertus.ch/terms-and-conditions), 6. What
you build is open source). Code: Apache-2.0. Competition data shared in this repository: CDLA-Permissive-2.0.

## Support

FAQ: <https://hackapertus.ch/faq> · Discord, or e-mail hello@hackapertus.ch
