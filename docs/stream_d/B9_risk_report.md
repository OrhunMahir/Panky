# B9: Risk report on the final (PR #42, `main` b1c1b0d)

Batu, Fri 4 Dec. Sources: `eval/runs.csv`, `data/train.csv`, `eval/holdout_ids.txt`, `src/panky/decide.py` at
b1c1b0d, `submissions/final_test_ocr2.csv`, `submissions/final_test_526d15f.csv`, branch `julien/final-hedge-a`
(3da2728, 88a4415), `technical_report.md`. Test numbers are counts over all 200 rows of our own submitted files.
No single test invoice was looked at, and nothing here says which test invoices are scored in which half
(rule 6c).

## 1. Bottom line

- **The invoice-number shape rule is a smaller risk than B8 said, and the relaxed variant B8 proposed as final #2
  has already been measured on Kaggle: it lost.** It is Julien's hedge A (3da2728). Kaggle public was 0.907, against
  0.947 for the same readings with the strict rule.
- **Recommendation (the team picks on Kaggle): keep PR #42 as final #1 and take `final_test_526d15f.csv` (public 0.94729) as final #2, not a relaxed variant.**
  526d15f does not hedge the number rule. It hedges the one other change in #42: the OCR second reading and the
  due-date question.
- The remaining risks are not in the rules. They are new layouts on unseen suppliers, one prompt line that
  favours QR digits over printed text, and the gap between dev and public scores. Section 4 lists each risk with
  its size and owner.

## 2. The number-shape risk, measured

**What the code does.** `decide.invoice_number()` keeps Apertus's reading when it has one of three shapes:
`dddd/dddd`, `dddd-dddd` or `ddddd`. Otherwise it takes the one shaped number printed at an invoice-number label.
If the page labels none, the number is empty, and an empty number refuses the invoice (`missing:number`).
The shape rule has been in place since decide v7 (row 12 of the report). The no-label branch came with v9 (a04945a).
PR #44 only stops a kept reading without the shape from being exported, and the test file is byte-identical.

Note for Julien: the comment above `INVOICE_NUMBER` in `decide.py` says a reading without the shape "never refuses
an invoice on its own". That is not true on the no-label branch, which does refuse. The code is right; only the
comment is wrong.

**Evidence that the three shapes cover the generator.**

| Check | Result |
|---|---|
| True invoice numbers with one of the three shapes, dev | 296 of 296 |
| True invoice numbers with one of the three shapes, holdout (the shapes were learnt on dev) | **96 of 96** |
| Train invoices whose true number is empty | 8 of 400 (dev 4, holdout 4), **all 8 not_pay** |
| Non-empty numbers outside the three shapes, our test file | 0 of 191 |

**The 4.5% that worried B8 is within normal variation.** B8 compared test (9 of 200 empty, 4.5%) against dev
only (1.3%). The holdout alone has 4.0%. If every split had the train rate of 2.0%, 9 or more empty numbers out of
200 would happen with probability 0.02. At the holdout's rate it is 0.41. The rate swings that much between our own
two train splits, so the test rate alone proves nothing.

**The direct test was already run.** Hedge A changed one line: when the page labels no invoice number, keep
Apertus's reading instead of refusing. That is the B8 variant ("refuse only when Apertus read no number at all").

| Hedge A vs strict rule (same readings of the final run fd9a625, code 526d15f) | Strict | Hedge A |
|---|---|---|
| Dev score (false pays) | 0.9913 (1) | 0.9816 (4) |
| Holdout score (false pays) | 0.990 (0) | 0.9514 (4) |
| Test decisions changed | – | 11 refusals became pay |
| **Kaggle public** | **0.947** (0.94729) | **0.907** (0.90694) |

On dev, hedge A's false pays are invoices that print no invoice number, where Apertus read a customer code or
delivery-note number instead. That is why the rule exists: in the `invoice_number()` docstring, such a number
caused 4 of 5 dev false pays at the time. Hedge A lost on dev, on the
holdout and on Kaggle public, so the strict rule holds on test as well.

**Where the 9 empty numbers in the final file come from.** All 9 are also empty in the previous final 526d15f,
which has 2 more. The 2 decisions where the two files differ are those 2 invoices: #42 now reads their number and
pays them. None of the 9 is missing a UID, IBAN or total, so the number is the field that drives these refusals.

**What one wrong decision costs.** The final file pays 90 and refuses 110 of 200. Assuming the truth splits about
the same way, one false refusal costs about 0.5 / 90 × 0.99 ≈ **0.0055** of the final score. One false pay costs
about 0.5 / 110 × 0.99 ≈ **0.0045**. The worst case is about 5 extra false refusals, the excess over the train
rate, if every one of them is really payable: about −0.03. The hedge A result says the real direction is the
opposite. Paying those invoices cost points.

**Residual risk:** low. A real invoice-number format that train never shows would be refused. That is the
safe failure: a person looks at it, nobody pays a fraud.

## 3. The two final picks

| Pick | File | Public | Differs from #42 | Hedges against |
|---|---|---|---|---|
| **#1** | `submissions/final_test_ocr2.csv` (PR #42, ff35e5a) | 0.95990 | – | – |
| **#2** | `submissions/final_test_526d15f.csv` (132d120) | 0.94729 | 2 decisions, 6 extractions | The OCR second reading and the due-date question doing worse on unseen pages than on dev |
| Not chosen | Relaxed number rule (= hedge A) | 0.907 | 11 decisions (on the 526d15f readings) | Measured; loses |

Both picks are reproducible byte for byte offline from the repo (`submissions/MANIFEST.md`). Julien should mark the
two picks there once they are selected on Kaggle.

## 4. Risk register (content, not the demo)

| # | Risk | Affects | Size | Status / owner |
|---|---|---|---|---|
| R1 | Invoice-number shape rule refuses a real number in a new format | Decision | Low (section 2) | Accepted; report §9 updated with the evidence |
| R2 | `QR_NOTE` in `extract.py` tells Apertus to prefer QR digits "unless the printed text clearly shows something else". Artificialy said on Discord: report the printed fields | Extraction only (IBAN, total, reference: weight 3) | Unmeasured. Decisions are safe: a QR that pays an account or amount the page does not print is refused | Open, Orhun (since 14:51) |
| R3 | New layouts: about 40% of test invoices come from suppliers in no train invoice | Extraction, then decision | Main reason public (0.960) is below dev (0.998) | Accepted; frozen, no more dev tuning |
| R4 | Overfitting dev: dev rose +0.023 and public +0.013 over the last rounds | Score | Mild | Freeze (B8); report quotes Kaggle public as the honest number |
| R5 | The 70B is not bit-deterministic at temperature 0 (7 of 300 dev invoices change one field from an empty cache) | Rule 7d rerun | Covered | `cache/llm/` committed; fresh clone reproduces the file with 0 model calls |
| R6 | Damaged or harsh photos | Decision | Fails safe: 16 false refusals to 1 false pay per 100 damaged copies | Accepted; report §4.4 |
| R7 | Pitch or docs imply which test invoices count for public or private | Rule 6c(iii) | Disqualification risk | Grep for "private half / public half / which half / final ranking" on every doc: 0 hits |
| R8 | Code comment on `INVOICE_NUMBER` says the opposite of what the no-label branch does | Review, jury reading the code | Cosmetic | Open, Julien (`decide.py` owner) |

## 5. What waits on outside input

- Kaggle private score: into `technical_report.md` after Sat 14:30, then rebuild `Panky_Report.pdf` (Batu).
- Demo link for the report header (Ulaş).
- Marking the two picks in `submissions/MANIFEST.md` (Julien), and the QR_NOTE check (Orhun, R2).
