# The third look by region (panky.region): measurements

The step: an invoice still refused after the second look, every reason a reading problem and no signal, has
each page turned upright, straightened, sharpened and read in three overlapping bands (`ocr.band_text`).
Apertus is asked for the fields behind the refusal from that reading, each with its cited span (`reread.ask`),
then, if needed, the net and identity confirmations. It pays only when every original rule holds on the band
reading. `PANKY_REGION=0` turns it off; a recorded answer is then not applied either, so one detail file
replays both ways.

Each run below is one live `panky.run` with the step on (70B, `LLM_ROUTE=all`); "off" is `make replay` of the
same detail file with `PANKY_REGION=0`. The live CSV and the replay with the step on are identical on every set.

| Set | Third looks | Extraction off → on | False refusals off → on | False pays off → on | Changed decisions |
|---|---|---|---|---|---|
| dev 300 (originals) | 66 | 0.9986 → 0.9986 | 0 → 0 | 0 → 0 | 0 |
| holdout 100 (run once) | 30 | 0.9950 → 0.9950 | 0 → 0 | 0 → 0 | 0 |
| damaged copies, 100 dev (seed 7) | 37 | 0.9226 → 0.9322 | 13 → 7 | 0 → 0 | 6, all now right |
| of these, the 7 copies with no page turned | | 0.9835 → 0.9835 | 0 → 0 | 0 → 0 | 0 |
| mild copies, the same 100 dev (seed 7) | 29 | 0.9785 → 0.9788 | 4 → 3 | 0 → 0 | 1, now right |

The damaged copies (`make degrade`) turn 93 of 100 invoices by a quarter or half turn, which real train and test
pages never are. The mild copies (`python -m evaluation.degrade --split dev --limit 100 --seed 7 --mild`) keep the
pages upright: up to 2.5 degrees of skew, 100 dpi, one light stain, light blur and JPEG compression. They are the
closer stand-in for the test pages, and there the gain is one invoice in a hundred.

On test (one run, 70B, no tuning, no invoice looked at) the step gives 48 invoices a third look and changes
0 decisions and 0 extractions: `submissions/region_test.csv` is identical to the same run with `PANKY_REGION=0`.

The pilot on `codex/panky-region-pilot` measured 13 → 5 false refusals on the damaged copies; it also carried the
fixes of `codex/panky-evidence-fixes`, which are not in this branch.

Reproduce (training invoices only; `.env` with a key, or the answers in your cache):

```sh
uv run python -m evaluation.degrade --split dev --limit 100 --seed 7
shasum -a 256 -c eval/regional_damage/inputs.sha256
uv run python -m panky.run --split degraded --ids eval/regional_damage/ids.txt --out runs/regional.csv
PANKY_REGION=0 make replay DETAIL=logs/regional_detail.jsonl OUT=runs/regional_off.csv
make replay DETAIL=logs/regional_detail.jsonl OUT=runs/regional_on.csv
```

`eval/band_replay.py` adds the step to an existing labelled detail file without rereading the first pass.

The invoice data is synthetic and distributed under CDLA-Permissive-2.0. See [LICENSE-DATA](../../LICENSE-DATA).
