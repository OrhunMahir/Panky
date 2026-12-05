# Submission manifest (rules 7c and 7d)

Which commit, models and answer cache produced each candidate for the final picks. SHA-256 of the CSV as uploaded.
Models for every row: `apertus-v1-5-70b` for every question, `apertus-v1-5-8b` as fallback, temperature 0, through the
Hack Apertus gateway; published weights `swiss-ai/Apertus-v1.5-70B` rev b212ebf875 and `swiss-ai/Apertus-v1.5-8B` rev
1519de0ae7 (the gateway does not report which revision it serves).

| Candidate | Kaggle submission | Public | SHA-256 | Producer | Answer cache | Reproducible from this repo |
|---|---|---|---|---|---|---|
| **Candidate C3** (branch `new-method`), `submissions/candidate_c3_test.csv` | 59364731 | **0.97397** | `7d21e8c408e65855ecf07ab5bf2cd558cc3b5654be6708d32212dfa59affa6cd` | branch `new-method` 496b14d: medium-OCR run (`PANKY_READER=m2`) + small-OCR run (`PANKY_READER=2`) combined by `panky.second_opinion`; 70B + 8B fallback | `cache/llm/` (703 answers both runs read), `cache/ocr/` (readers m2 and 2 for all 416 test pages, 231 second-look views), `cache/qr/` | yes: `make reproduce-c3`, byte-identical on a fresh clone of 496b14d with the model server unreachable, 0 model calls, 0 OCR pages computed |
| **Candidate C12** (branch `orhun/general-fields`, commit 27909dd), `submissions/candidate_c12_test.csv` | 59374624 | **1.00000** | `4db000afd12d1880515bafc096cc2c4ec57f16ca14862fc3026b00d421316b8c` | C11 with one more case in `panky.vision_codes`: when the two dates of the combined OCR answer break the payment terms (every training invoice is due 10, 14, 20, 30, 45 or 60 days after its date, 400 of 400) and the two dates of the vision reading keep them, both dates are the vision reading's. It is the rule `panky.second_opinion` already applies between the OCR readings, extended to the fourth reading. Plus field rules of `panky.decide` that change nothing on test (a reference wrapped over two lines, a city or postcode as printed, the final dot of a name). Against C11: 0 of 200 decisions, the two dates of 1 invoice | the caches of C11, nothing new | yes: `make reproduce-c12`, byte-identical in a cloud clone with the model server unreachable; `make reproduce-c11` on the same commit still rebuilds C11 (`--no-dates`) |
| Hedge without any vision model (C11-OCR), `submissions/candidate_c11_ocr_only_test.csv` | 59379405 | **0.99792** | `a68c8318ff0e3c6e917dd724a1f836e352bd13e2062aeab49ca9b62f918c8d34` | C11's recipe without the fourth reading: the three OCR runs (medium, small, small with rows along the tilt) read by Apertus, `panky.second_opinion`, `panky.agreement` over the three readings; no `vision_codes`. For a final that uses no vision model at all (rule 6a). Against C11: 0 of 200 decisions, 3 fields (1 house number, 2 net amounts). Gates: train 400 replayed with this code (readings m2, small, tilt from `orhun/general-gates`): 0 wrong decisions on dev 300 and holdout 100; 93 damaged dev copies: 0 false pays, 8 false refusals. Removing a reading only lets `agreement` refuse more, so it can pay nothing C11 does not | the caches of C7c, nothing new | yes: `make reproduce-c11-ocr`, byte-identical in a fresh cloud clone with the model server unreachable |
| **Candidate C11** (branch `c11`, commit 6a6c5ff), `submissions/candidate_c11_test.csv` | 59373870 | **0.99884** | `88a5873dd1d1b747798a15bb522facbe0faf6d4599576efa3f17ac0af87570f0` | C10 with three decision rules (`panky.decide`): an invoice number at no invoice-number label counts when it is printed in the vendor's own numbering and no customer, order, delivery-note or project label stands with it (`own_numbering`); VAT checks allow 5-centime rounding and read VAT-table rows (`ROUNDING`); the net of a mixed-rate invoice from its rate rows (`net_over_rates`, PR 48); plus `panky.agreement` (a pay needs two readings with its invoice number). Against C10: 1 of 200 decisions (a refusal for `missing:number` becomes a pay, its number read by 3 of 4 readings) and 2 fields differ. Training data: dev 300, holdout 100, train 400, mild copies 0 decisions changed; damaged copies 5 good invoices paid, 0 false pays | as C10, no new answer | yes: `make reproduce-c11` at 6a6c5ff, byte-identical on a fresh clone from GitHub with the model server unreachable |
| **Candidate C10** (commit a2f66f7, in branch `c11`), `submissions/candidate_c10_test.csv` | 59372391 | **0.98570** | `802e4f974a398e2c3955ba3031f38358a5b3e9a2e67f4d476158ff616bdf8ea0` | c7 combined (main 295dc66) plus a fourth reading: every page transcribed by the open-weights vision model `Qwen/Qwen3-VL-32B-Instruct` rev `0cfaf48183f5` (Apache-2.0; vLLM 0.34.0, bfloat16, greedy; one H200 on Hugging Face Jobs; `panky/vlm_transcribe_job.py`), read by Apertus like an OCR text (`PANKY_READER=q`); `panky.vision_codes` takes codes and amounts from that reading where the OCR answer has a value and the check digits pass; decisions are those of c7 combined. Against c7 combined: 0 of 200 decisions and 4 fields differ | `cache/llm/` (+335 answers of the run on the transcriptions), `cache/ocr/` (+416 transcriptions of the test pages, key `name:size:page:q`) | yes: `make reproduce-c10` at a2f66f7, byte-identical in a clean worktree with the model server unreachable; the transcriptions are read from the cache (a rerun of the vision model on other hardware may differ in single characters) |
| Candidate c7 combined (branch `orhun/c7-combined`), `submissions/candidate_c7_combined_test.csv` (uploaded as `candidate.csv`, the same bytes) | 59369286 | **0.98479** | `0e0a81048d8321e99314fa0454209fcf429539de51011229d3aa265296cabc12` | branch `orhun/c7-combined`: C3's two runs with the code of `c7` and PR 67, plus a third small-OCR run with rows along the tilt (`PANKY_READER=2 PANKY_ROWS=level`), combined by `panky.second_opinion`; 70B + 8B fallback. Against C3: 1 of 200 decisions and 1 date differ | `cache/llm/`, `cache/ocr/` (readers m2, 2 and 2 with `:level1`, second-look views), `cache/qr/` | yes: `make reproduce-c7c`, byte-identical in a cloud clone with the model server unreachable |
| **Final (PR #42)**, `submissions/final_test_ocr2.csv` | 59354584 | **0.95990** | `7a186cf62ee567007ef0a8ad55f4087132bb8b8cd0df9c7a625b9094e32e0be5` | `main` ff35e5a (code 8a03719) | `cache/llm/` (845 answers) and `cache/ocr/` (reader 2) | yes: byte-identical on a fresh clone of ff35e5a with the model server unreachable, 0 model calls |
| Previous final, `submissions/final_test_526d15f.csv` | 59352434 | 0.94729 | `7e321a1442868b87e67a8b1f9859dde304ae59504b517f4380767366169f9ca7` | `main` 132d120 (code 526d15f); also reproduced by `main` 14ee784 (+ #39, #40) | `cache/llm/` (825 answers at 132d120, 848 at 14ee784) | yes: byte-identical on a fresh clone of 132d120 and of 14ee784 with the model server unreachable, 0 model calls |
| Hedge A, `submissions/final_hedge_a_test_3da2728.csv` (on branch `julien/final-hedge-a`) | 59351589 | 0.90694 | `412a50a3dd3d1cfb2009befcd3bc7becdc0f4d4bf8c9e80a58de0f4c7e89e267` | branch `julien/final-hedge-a` 3da2728 | `cache/llm/` of `main` | yes: byte-identical offline, 0 model calls |
| PR #29 readings, `submission_labelnet_dda0622_70b.csv` | 59350346 | 0.94729 | `82a70dee6e66997a23e4d117bc235c2a0ea2833f9726e97769337edd959f98bf` | branch `orhun/labelled-net` dda0622 (before #31) | answers cached on Orhun's machine, not in the repo | no: its decide code still had the invoice-number branch written from a test page (removed in #31), and its cache is not committed |
| v11, `submission_v11_70b.csv` | 59349848 | 0.94656 | `6047054f2a87485aa05830985ba5fcff0ee7f5f3e9c0b29b4a19efa0beaa03d2` | replay of 8abee64 readings with decide v11 | not committed | no (same test-page branch) |
| v10, `submission_v10_70b.csv` | 59348135 | 0.94656 | `d4afe5126f7931c2c750fa30e0cfb91f1b5534c303f4dd5292dfd3be9d98223a` | replay with decide v10 (5092cee) | not committed | no |

The previous final file makes the same 200 decisions as the v10 upload; the PR #42 file differs from it in 2 decisions and 6 extractions. Note: `main` at ff35e5a reproduces only the PR #42 file (its OCR text changed); the previous final is reproduced by `main` 132d120. The two picks selected on Kaggle are named in "Final submissions as selected on Kaggle" at the end of this file.


### Candidate C3: gates (filled in as they are measured)

| Set | main 9db567c (small OCR) | C3 pipeline |
|---|---|---|
| Dev 300 | 0.9986, 0 wrong decisions | small-OCR run alone with C3's code: 0.9996, 0 wrong decisions; **full C3 pipeline (both readers): pending** |
| Holdout 100 | | small-OCR run alone: 0 decisions changed vs main (no labels used); **full C3 pipeline: pending, scored once** |
| Damaged copies of dev (100) | 0.7624, 15 false refusals, 0 false pays | 0.8253, 11 false refusals, 0 false pays (both readers + second opinion, with the review fixes of `93dda5b`) |
| Kaggle public | 0.95990 | 0.97397 |

Split of the two scores (Evaluation page: a submission that pays every invoice has classification 0.5): the fields of C10 with every decision set to `pay`, Kaggle 59372804, public 0.49826, so extraction 0.99652 and classification 0.98914 on the public half. A measurement, never a candidate.

The second-opinion fixes after C3 (`93dda5b`: only the second look's reading reasons can be overruled; a VAT reason
only by a reading with both amounts) leave the C3 test file byte-identical.


## Final picks, fixed before C11 was uploaded (rule B6(c)(iii))

Written on 5 Dec 2026, ~05:00 CET, before the upload of C11: the two Final Submissions are **C10** and **C11**, whatever their public scores. C11 differs from C10 in one decision; its public score is not used to choose between them, nor to change any decision. No further upload varies that invoice.


## Candidate C12: evidence and intent, written before its upload (rule B6(c)(iii))

Written on 5 Dec 2026, ~05:40 CET, before any upload of C12. No test invoice, page or row was opened. A count of
value formats on the C11 answers (the same counts on the training answers beside them) showed 1 of 200 answers
whose two dates break the payment terms; on train 0 of 400 do. The rule that mends such dates already exists
between the OCR readings (`second_opinion.with_other_fields`); C12 lets the fourth reading mend them too.

Checked on labelled data only, with the readings we have of it (the 93 damaged copies of dev invoices, baseline
reading on branch `ulas/degraded-detail`, tilt-rows reading in `eval/tilt_rows/degraded_detail.jsonl`, each as the
base in turn): the rule's condition held 10 times; the reading that kept the terms had both dates right 9 times,
and in the tenth the base's dates were wrong as well. No right date was lost. On the 400 clean train invoices it
held 0 times between the small-OCR and tilt-rows readings (their dates already keep the terms). The vision
transcriptions exist for test pages only, so the fourth reading itself could not be replayed on train here.

Intent: C12 is proposed in place of C11 as a final, on this evidence and whatever its public score. It makes the
same 200 decisions as C11 and leaves the invoice that C11 and C10 decide differently untouched (0 rows in
common with that difference). Which two files are selected is the team's call (Julien, Orhun).

Uploaded once on 5 Dec 2026, 05:15 CET, from a clean worktree at 27909dd on Orhun's machine after `make
reproduce-c12` and `make reproduce-c11` were byte-identical there: Kaggle submission 59374624, public 1.00000.
The proposal above stands as written before the upload.

## Final submissions as selected on Kaggle (5 Dec 2026, about 11:15 CET)

The two files selected on Kaggle are:

1. **C12**, `submissions/candidate_c12_test.csv`, submission 59374624, public 1.00000, `make reproduce-c12` on `main`.
2. **C11-OCR**, the hedge without any vision model, `submissions/candidate_c11_ocr_only_test.csv`, submission
   59379405, public 0.99792, `make reproduce-c11-ocr` on `main`.

They make the same 200 decisions and differ in 5 fields of 4 invoices (1 house number, 2 net amounts, the two
dates of one invoice). C11-OCR was selected because it uses no vision model: one final stands if the vision
transcription were not accepted as a supporting model.

This replaces the picks written above before C11's upload (C10 and C11). C10 and C11 are not selected. Both
finals take C11's decision on the one invoice C10 and C11 decide differently. Both selected files had been
uploaded, and their public scores were known, when the selection was made.
