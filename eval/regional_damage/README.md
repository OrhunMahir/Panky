# Damaged dev replay for the regional OCR pilot

This bundle covers the first 100 sorted dev invoices degraded with seed 7 and 150 dpi. `inputs.sha256` records the exact PDF inputs. `views/` contains the 35 regional OCR views used when a refusal could be attributable to reading. `qr/` holds decoder results for the same damaged PDFs. The main cache directories contain the matching OCR text and Apertus answers.

With the competition data in `data/` and the dependencies from `uv.lock` installed, run these commands in a scratch checkout.

```sh
uv run --offline --no-sync python -m evaluation.degrade --split dev --limit 100 --seed 7
shasum -a 256 -c eval/regional_damage/inputs.sha256
mkdir -p cache/qr runs
cp eval/regional_damage/qr/*.json cache/qr/
export LLM_BASE_URL=http://127.0.0.1:9
export LLM_NAME=apertus-v1-5-8b LLM_NAME_STRONG=apertus-v1-5-70b LLM_ROUTE=all
export PANKY_CACHE=cache/llm
uv run --offline --no-sync python -m panky.run --split degraded \
  --ids eval/regional_damage/ids.txt --out runs/regional_base.csv
uv run --offline --no-sync python eval/band_replay.py \
  logs/regional_base_detail.jsonl runs/regional_pilot.csv --data degraded \
  --views eval/regional_damage/views --confirm-net --confirm-identity
shasum -a 256 runs/regional_base.csv runs/regional_pilot.csv
```

| Output | SHA-256 |
|---|---|
| `runs/regional_base.csv` | `5067983e560e9d29fefaccd20e775d8997855feceff32770553f83ba824b1c89` |
| `runs/regional_pilot.csv` | `c30124b7489fe62289a1484873c94404f7644c166834b8366b457249ceef856a` |

The invoice data is synthetic and distributed under CDLA-Permissive-2.0. See [LICENSE-DATA](../../LICENSE-DATA).
