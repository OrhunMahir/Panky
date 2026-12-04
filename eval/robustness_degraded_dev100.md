# Robustness on damaged copies of 100 dev invoices

Final pipeline (`main` 132d120, 70B + 8B fallback) on damaged copies of the first 100 dev invoices (sorted ids),
made with `make degrade SPLIT=dev LIMIT=100` (seed 7: rotation by 0/90/180/270 degrees plus up to 4 degrees of skew,
1–3 stains, a line struck through, blur, JPEG quality 35–70). Dev only; holdout and test untouched.

Reproduce:

```
make degrade SPLIT=dev LIMIT=100
LLM_ROUTE=all LLM_NAME_STRONG=apertus-v1-5-70b uv run python -m panky.run --split degraded --out runs/degraded_dev100.csv
```

The reading score is `utils.metric.Scorer.score_extraction` per invoice, averaged; the decision score is the
balanced accuracy against `data/train.csv`. The degraded run's model answers are not in the committed cache.

| 100 dev invoices | Reading | Decision | False refusals | False pays |
|---|---|---|---|---|
| originals (final run) | 0.9929 | 1.0000 | 0 | 0 |
| damaged copies | 0.9130 | 0.8093 | 16 | 1 |

Wrong fields: originals due_on 4, issued_on 3, IBAN, number, net, address 1 each; damaged copies due_on 24,
issued_on 23, net 23, total 13, number 10, address 8, UID 7, IBAN 5.

Reasons on the 16 false refusals (an invoice can have several): VAT band 6, printed VAT lines 5, missing UID 5,
missing IBAN 3, missing number 2. The one false pay was refused on the original for a missing total; on the damaged
copy a total was accepted.

Each wrong decision (truth -> damaged copy, reasons):

```
doc-012a8d7faaf8 pay -> not_pay ['vat_implausible:printed_vat']
doc-01923a4d70d5 pay -> not_pay ['missing:number']
doc-04916c5389a0 pay -> not_pay ['missing:uid', 'vat_implausible']
doc-10d557927779 not_pay -> pay []
doc-16d52538f5be pay -> not_pay ['vat_implausible:printed_vat']
doc-2176af276782 pay -> not_pay ['missing:iban']
doc-26929a84e62e pay -> not_pay ['vat_implausible:printed_vat']
doc-29cc9b7acf52 pay -> not_pay ['vat_implausible']
doc-31a9e4663d56 pay -> not_pay ['vat_implausible']
doc-32adda4e9648 pay -> not_pay ['vat_implausible']
doc-36cf221fc9e5 pay -> not_pay ['vat_implausible:printed_vat']
doc-36ebc6c52d7c pay -> not_pay ['missing:uid', 'missing:number']
doc-3930c9d3cd8b pay -> not_pay ['missing:iban', 'vat_implausible']
doc-3932ad008ce0 pay -> not_pay ['missing:uid']
doc-4279dcd054e1 pay -> not_pay ['missing:uid']
doc-463d725f31d5 pay -> not_pay ['vat_implausible']
doc-556c87eec7cd pay -> not_pay ['missing:uid', 'missing:iban', 'vat_implausible:printed_vat']
```
