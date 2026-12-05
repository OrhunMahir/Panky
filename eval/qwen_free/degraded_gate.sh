#!/bin/bash
# Gate of panky.majority on the 93 damaged dev copies: replay the three recorded readings with the code of this
# commit (no Apertus call), combine as candidate QF2 does, push the CSVs. Run from the repo root on a machine
# with data/degraded (the copies of ulas/degraded-detail).
set -eu
Q=eval/qwen_free
mkdir -p logs runs
PANKY_READER=m2 uv run python $Q/replay_detail.py $Q/degraded_m2_detail.jsonl $Q/deg_m2.csv logs/deg_m2_detail.jsonl degraded
PANKY_READER=2 uv run python $Q/replay_detail.py $Q/degraded_small_detail.jsonl $Q/deg_small.csv logs/deg_small_detail.jsonl degraded
PANKY_READER=2 PANKY_ROWS=level uv run python $Q/replay_detail.py $Q/degraded_tilt_detail.jsonl $Q/deg_tilt.csv logs/deg_tilt_detail.jsonl degraded
cp logs/deg_m2_detail.jsonl logs/deg_tilt_detail.jsonl logs/deg_small_detail.jsonl $Q/
echo done
