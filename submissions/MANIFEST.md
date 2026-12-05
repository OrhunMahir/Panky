# Submission manifest (rules 7c and 7d)

Which commit, models and answer cache produced each candidate for the final picks. SHA-256 of the CSV as uploaded.
Models for every row: `apertus-v1-5-70b` for every question, `apertus-v1-5-8b` as fallback, temperature 0, through the
Hack Apertus gateway; published weights `swiss-ai/Apertus-v1.5-70B` rev b212ebf875 and `swiss-ai/Apertus-v1.5-8B` rev
1519de0ae7 (the gateway does not report which revision it serves).

| Candidate | Kaggle submission | Public | SHA-256 | Producer | Answer cache | Reproducible from this repo |
|---|---|---|---|---|---|---|
| **Final (PR #42)**, `submissions/final_test_ocr2.csv` | 59354584 | **0.95990** | `7a186cf62ee567007ef0a8ad55f4087132bb8b8cd0df9c7a625b9094e32e0be5` | `main` ff35e5a (code 8a03719) | `cache/llm/` (845 answers) and `cache/ocr/` (reader 2) | yes: byte-identical on a fresh clone of ff35e5a with the model server unreachable, 0 model calls |
| Tilt rows as second opinion, `submissions/candidate_tilt_second_opinion_test.csv` | not uploaded | | `51bd61cf5bbbb38068a6cbffdaf61841dc222127b68a916f073757cac55fe702` | branch `orhun/tilt-second-opinion`: `main` 1f8a6b5 as the first run, `PANKY_ROWS=level` as the second, `panky.second_opinion` | `cache/llm/` and `cache/ocr/` of the branch (second run read on Batu's machine) | yes: `make reproduce-second`, byte-identical with the model server unreachable, 0 model calls |
| Previous final, `submissions/final_test_526d15f.csv` | 59352434 | 0.94729 | `7e321a1442868b87e67a8b1f9859dde304ae59504b517f4380767366169f9ca7` | `main` 132d120 (code 526d15f); also reproduced by `main` 14ee784 (+ #39, #40) | `cache/llm/` (825 answers at 132d120, 848 at 14ee784) | yes: byte-identical on a fresh clone of 132d120 and of 14ee784 with the model server unreachable, 0 model calls |
| Hedge A, `submissions/final_hedge_a_test_3da2728.csv` (on branch `julien/final-hedge-a`) | 59351589 | 0.90694 | `412a50a3dd3d1cfb2009befcd3bc7becdc0f4d4bf8c9e80a58de0f4c7e89e267` | branch `julien/final-hedge-a` 3da2728 | `cache/llm/` of `main` | yes: byte-identical offline, 0 model calls |
| PR #29 readings, `submission_labelnet_dda0622_70b.csv` | 59350346 | 0.94729 | `82a70dee6e66997a23e4d117bc235c2a0ea2833f9726e97769337edd959f98bf` | branch `orhun/labelled-net` dda0622 (before #31) | answers cached on Orhun's machine, not in the repo | no: its decide code still had the invoice-number branch written from a test page (removed in #31), and its cache is not committed |
| v11, `submission_v11_70b.csv` | 59349848 | 0.94656 | `6047054f2a87485aa05830985ba5fcff0ee7f5f3e9c0b29b4a19efa0beaa03d2` | replay of 8abee64 readings with decide v11 | not committed | no (same test-page branch) |
| v10, `submission_v10_70b.csv` | 59348135 | 0.94656 | `d4afe5126f7931c2c750fa30e0cfb91f1b5534c303f4dd5292dfd3be9d98223a` | replay with decide v10 (5092cee) | not committed | no |

The previous final file makes the same 200 decisions as the v10 upload; the PR #42 file differs from it in 2 decisions and 6 extractions. Note: `main` at ff35e5a reproduces only the PR #42 file (its OCR text changed); the previous final is reproduced by `main` 132d120. Mark the two picks here once they are chosen on Kaggle.
