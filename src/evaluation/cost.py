"""What one reading of the pipeline costs: Apertus questions and OCR seconds.

    # Apertus questions of one reading (same arguments as panky.run; replays from cache/llm when offline)
    PANKY_READER=m2 uv run python -m evaluation.cost calls --split test --out runs/cost_first.csv

    # OCR seconds per page of each OCR reading, from scratch (a temporary OCR cache), on the first N invoices
    uv run python -m evaluation.cost ocr --split train --limit 20

`calls` wraps panky.llm.chat and counts every question the run asks (cached or not), with prompt and answer
characters, by model; the totals go to stdout and to logs/<out>_cost.json. `ocr` reads each page again with
the small, medium and small-along-the-tilt readings in a fresh process each and reports seconds per page.
"""

import json
import os
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path


def calls(argv: list[str]) -> None:
    from panky import llm

    counts, chars = Counter(), Counter()
    original = llm.chat

    def counted(messages, model=None, schema=None, max_tokens=1200, retries=3):
        name = model or os.environ["LLM_NAME"]
        answer = original(messages, model=model, schema=schema, max_tokens=max_tokens, retries=retries)
        counts[name] += 1
        chars["prompt"] += sum(len(m["content"]) if isinstance(m["content"], str) else len(json.dumps(m["content"]))
                               for m in messages)
        chars["answer"] += len(answer or "")
        return answer

    llm.chat = counted  # before panky.run imports extract and reread, which bind chat by name
    import runpy

    sys.argv = ["panky.run", *argv]
    try:
        runpy.run_module("panky.run", run_name="__main__")
    finally:
        out = argv[argv.index("--out") + 1] if "--out" in argv else "run"
        report = {"reader": os.environ.get("PANKY_READER", "2"), "rows": os.environ.get("PANKY_ROWS", ""),
                  "questions": dict(counts), "chars": dict(chars)}
        Path("logs").mkdir(exist_ok=True)
        (Path("logs") / f"{Path(out).stem}_cost.json").write_text(json.dumps(report, indent=1))
        print("COST", json.dumps(report))


TIMER = """
import sys, time, tempfile
from pathlib import Path
from panky import ocr
ocr.CACHE = Path(tempfile.mkdtemp())
files = [Path(p) for p in sys.argv[1:]]
ocr.page_text(files[0], 0)  # load the models outside the clock
ocr.CACHE = Path(tempfile.mkdtemp())
pages, start = 0, time.time()
for f in files:
    for i in range(ocr.page_count(f)):
        ocr.page_text(f, i); pages += 1
print(pages, time.time() - start)
"""


def ocr_seconds(argv: list[str]) -> None:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="train")
    ap.add_argument("--limit", type=int, default=20)
    args = ap.parse_args(argv)
    files = sorted((Path("data") / args.split).glob("*.pdf"))[: args.limit]
    for reader, rows in (("2", ""), ("m2", ""), ("2", "level")):
        env = {**os.environ, "PANKY_READER": reader, "PANKY_ROWS": rows}
        out = subprocess.run([sys.executable, "-c", TIMER, *map(str, files)], check=False, env=env,
                             capture_output=True, text=True)
        if out.returncode:
            print(reader, rows, "FAILED", out.stderr[-500:])
            continue
        pages, seconds = out.stdout.split()[-2:]
        pages, seconds = int(pages), float(seconds)
        print(f"reader {reader}{' level' if rows else ''}: {pages} pages, {seconds:.1f} s, "
              f"{seconds / pages:.2f} s/page, {seconds / len(files):.2f} s/invoice")


if __name__ == "__main__":
    started = time.time()
    if len(sys.argv) > 1 and sys.argv[1] == "calls":
        calls(sys.argv[2:])
    elif len(sys.argv) > 1 and sys.argv[1] == "ocr":
        ocr_seconds(sys.argv[2:])
    else:
        sys.exit(__doc__)
