# Invoice number on a line with its label in another order (pilot, no upload)

Change (`src/panky/decide.py`, `on_label_line`): an invoice number Apertus read is kept when it has an invoice
number's shape and an invoice-number label stands on the same OCR line, before or after it. The OCR sometimes puts
a header row and its values on one line in another order ('2026-0020   Invoice No   21.03.2026', a dev invoice);
`at_invoice_label` then finds no label before the number and the number counts as missing. Reading prompts are
unchanged, so every Apertus answer comes from the cache.

Why: on test, 13 refusals of the first run name `missing:number`; at the dev + holdout rate about 5 would be
expected per 200 (every other refusal reason is at its expected rate). Counts only; no test invoice was opened.

| set | vs | better | worse | false pays |
|---|---|---|---|---|
| dev 300 | c7 + region, reader 2 | 0 | 0 | 0 |
| holdout 100 | c7 + region, reader 2 | 0 | 0 | 0 |
| damaged 100 | c7 + region, reader 2 | 1 | 0 | 0 |

Test (3 runs + second_opinion) against `submissions/candidate_c7_combined_test.csv`: 1 decision differs
(not_pay -> pay), 2 extraction rows differ. `missing:number` in the first run: 13 -> 12. By the team rule a file
that differs by 1 decision is not uploaded without Orhun and Julien agreeing.
