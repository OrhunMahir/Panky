"""Add the third look by region (panky.region) to a labelled detail file, as panky.run does, then replay it.

    uv run python eval/band_replay.py DETAIL OUT --data dev|degraded|holdout|mild

DETAIL is a panky.run detail file of labelled invoices (dev, holdout, or damaged copies of dev). Each invoice
the second look leaves refused for reading problems only gets panky.region.ask, recorded in raw["_region"]. The
new detail file (OUT's stem + _detail.jsonl) replays with `make replay`: with PANKY_REGION=0 it gives the
decisions without the step. Never test: panky.run itself runs the step there.
"""

import argparse
import json
import os
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

from evaluation.common import split_ids
from evaluation.replay import replay, source_pdf
from panky import ocr, region
from panky.decide import Records, decide_all
from panky.extract import to_extraction
from panky.reread import redecided

SPLITS = {"dev": ("dev", "train"), "holdout": ("holdout", "train"), "degraded": ("dev", "degraded"),
          "mild": ("dev", "mild")}


def warm(pdf: Path) -> None:
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    ocr.band_text(pdf)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("detail", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--data", choices=SPLITS, required=True)
    parser.add_argument("--ocr-workers", type=int, default=3)
    parser.add_argument("--llm-workers", type=int, default=6)
    args = parser.parse_args()
    rows = [json.loads(line) for line in args.detail.open(encoding="utf-8")]
    ids, folder = SPLITS[args.data]
    allowed = split_ids(ids)
    if not rows or any(row["id"] not in allowed or row.get("source", {}).get("split") != folder
                       or "sha256" not in row["source"] or "raw" not in row for row in rows):
        parser.error("the input must contain only successful readings of the selected labelled split")
    pdfs = [source_pdf(row, None) for row in rows]
    texts = [ocr.document_text(pdf) for pdf in pdfs]
    readings = [to_extraction(row["raw"]) for row in rows]
    rec = Records.load(Path("data/elsinore.sqlite"))
    decisions = decide_all(list(zip(readings, texts, strict=True)), rec)
    todo = [i for i, row in enumerate(rows)
            if region.triggered(redecided(row["raw"], readings[i], texts[i], decisions[i], rec)[2], row["raw"])]
    with ProcessPoolExecutor(args.ocr_workers) as pool:
        list(pool.map(warm, [pdfs[i] for i in todo]))

    def third(i: int) -> None:
        rows[i]["raw"]["_region"] = region.ask(pdfs[i], readings[i], rows[i]["raw"], texts[i], decisions[i], rec)

    with ThreadPoolExecutor(args.llm_workers) as pool:
        list(pool.map(third, todo))
    detail = args.out.with_name(f"{args.out.stem}_detail.jsonl")
    detail.parent.mkdir(parents=True, exist_ok=True)
    with detail.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    replay(detail, args.out)
    print(f"{len(rows)} labelled invoices, {len(todo)} given the third look -> {detail}, {args.out}")


if __name__ == "__main__":
    main()
