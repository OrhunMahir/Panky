"""Time one reading per invoice (OCR, then Apertus, checks and decision) on cold caches, one invoice at a time.

    PYTHONPATH=src:. LLM_NAME=apertus-v1-5-8b LLM_NAME_STRONG=apertus-v1-5-70b LLM_ROUTE=all PANKY_READER=m2 \
        uv run python src/evaluation/timing.py ids.txt   # run with cache/ and logs/ empty
"""

import json
import statistics as st
import sys
import time
from pathlib import Path

from panky import ocr
from panky.decide import Records, decide
from panky.extract import extract

ids = Path(sys.argv[1]).read_text().split()
rec = Records.load(Path("data/elsinore.sqlite"))
ocr.document_text(max(Path("data/train").glob("*.pdf")))  # load OCR models once, outside the sample
rows = []
for i in ids:
    pdf = Path("data/train") / f"{i}.pdf"
    t0 = time.perf_counter()
    ocr.document_text(pdf)
    t1 = time.perf_counter()  # fills the OCR cache
    LOG = Path("logs/llm_calls.jsonl")
    n_before = len(LOG.read_text().splitlines()) if LOG.exists() else 0
    x, _ = extract(pdf)
    decide(x, rec)
    t2 = time.perf_counter()
    calls = [json.loads(line) for line in LOG.read_text().splitlines()[n_before:]]
    rows.append(
        {
            "id": i,
            "ocr": t1 - t0,
            "rest": t2 - t1,
            "total": t2 - t0,
            "calls": len(calls),
            "llm_s": sum(c["seconds"] for c in calls),
            "models": sorted({c["model"] for c in calls}),
        }
    )
    print(json.dumps(rows[-1]), flush=True)
for k in ("ocr", "rest", "total", "calls", "llm_s"):
    v = [r[k] for r in rows]
    print(k, "median", round(st.median(v), 2), "max", round(max(v), 2), "sum", round(sum(v), 1))
