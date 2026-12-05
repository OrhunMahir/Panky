# Deskew pilot: turn a tilted page straight, read it again, rows along the tilt

**Result: passes the decision gate but brings no gain. Not recommended for the Kaggle candidate as it is.** On clean
dev 300 + holdout 100 no decision changes (0 for the worse, 0 new false pays, against both the plain run and the
tilt-rows run). Extraction is mixed: dev 0.9986 → 0.9989, holdout 0.9950 → 0.9913. Turning the image costs
characters ("S.à r.l." read as "S.à r.1." and "S.à rJ."). On the damaged copies it is net +1 decision (12 instead
of 13 false refusals) and 0.9195 → 0.9241 extraction. That set is mostly turned by 90/180 degrees, unlike test, so
read those numbers with caution.

## What was run
- Branch `batu/deskew-pilot`, on top of `orhun/tilt-second-opinion` (52faee5 = 1601434 + its dev-run data).
- `PANKY_ROWS=deskew` (new, `src/panky/ocr.py`): the page is read as usual. If the median slope of its wide line
  boxes is between 0.33 and 15 degrees (the range `view()` already uses), the page image is turned by that angle
  (bicubic, white fill) and read again. Then rows are formed along the tilt as with `PANKY_ROWS=level`. The cache key
  gets `:deskew1`, and the cache file also stores the angle. Without the variable nothing changes.
- Three runs over the same 400 invoices (`evaluation.splits --list dev` + `eval/holdout_ids.txt`):
  `PANKY_ROWS=` (base), `level` (Orhun's tilt rows), `deskew`. 0 errors in each. Wall time on the Mac (8 workers,
  mostly cached): 53 s, 290 s, 1894 s.
- Damaged copies: the first 100 dev invoices, `make degrade SPLIT=dev LIMIT=100` (seed 7), base and deskew.
  0 errors. Wall time 161 s, 513 s.
- LLM settings from `.env.example` (8B + 70B, `LLM_ROUTE=all`). Test invoices were not touched and nothing was
  uploaded to Kaggle.

## Clean dev 300 + holdout 100 (the gate)

| split | run | balanced acc | false pays | false refusals | extraction |
|---|---|---|---|---|---|
| dev | base | 1.0000 | 0 | 0 | 0.9986 |
| dev | level | 0.9960 | 0 | 1 | 0.9987 |
| dev | deskew | 1.0000 | 0 | 0 | 0.9989 |
| holdout | base | 1.0000 | 0 | 0 | 0.9950 |
| holdout | level | 1.0000 | 0 | 0 | 0.9946 |
| holdout | deskew | 1.0000 | 0 | 0 | 0.9913 |

- Deskew vs base: 0 better, 0 worse, 0 new false pays (dev and holdout).
- Deskew vs level: 1 better on dev (doc-04916c5389a0, the false refusal of the level run, angle -2.5°), 0 worse,
  0 new false pays.
- Fields that differ from base. Dev: 7 fixed, 3 broken. Holdout: 1 fixed, 4 broken (two issuer names with
  "r.l." misread, one reference lost, one subtotal).

## Small angles
311 of the 400 clean invoices have a page turned. Every one of those angles is below 5° (median 1.0°, max 4.4°),
so the clean result above is the small-angle result. On the damaged copies 63 of 100 invoices have a page turned:
60 below 5° and 3 at 5-6.5°. The rest are turned by 90/180°, which this step does not touch.

| damaged 100 | balanced acc | false pays | false refusals | extraction |
|---|---|---|---|---|
| base | 0.8523 | 0 | 13 | 0.9195 |
| deskew | 0.8636 | 0 | 12 | 0.9241 |

Fixed: doc-2176af276782 (5.0°), doc-31a9e4663d56 (3.8°). Broken: doc-4f1c284b18e1 (-4.4°).

## Files
- `devho_{base,level,deskew}.csv`: the three runs over dev 300 + holdout 100 (submission format).
- `damaged_{base,deskew}.csv`, `damaged_ids.txt`: the damaged-copy runs.
- `devho_angles.json`, `damaged_angles.json`: per invoice, the largest angle a page was turned by (0 = not turned).
- The OCR and Apertus caches of these runs are committed under `cache/`, so the runs replay without the gateway.
