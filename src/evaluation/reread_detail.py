"""Add the second look before a refusal (panky.reread) to the rows of a panky.run detail file.

    uv run python -m evaluation.reread_detail logs/<run>_detail.jsonl logs/<run>_reread_detail.jsonl [--pdfs data/degraded]

Each invoice that the current code refuses for reading problems only is read again (OCR second view, Apertus
for just those fields); the answers go into raw["_reread"]. `make replay` on the new file then gives the
decisions with the second look. Prints how many invoices were read again, never which.
"""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from panky.decide import Records, decide_all
from panky.extract import to_extraction
from panky.ocr import document_text
from panky.reread import ask, triggered

from .common import DATA_DIR


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("detail", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--pdfs", type=Path, default=None, help="folder of the PDFs (default: data/train, data/test)")
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()

    rows = [json.loads(line) for line in args.detail.open()]
    folders = [args.pdfs] if args.pdfs else [DATA_DIR / "train", DATA_DIR / "test"]
    pdfs = [next((f / f"{row['id']}.pdf" for f in folders if (f / f"{row['id']}.pdf").exists()), None)
            for row in rows]
    readings = [to_extraction(row["raw"]) if "raw" in row and pdf else None for row, pdf in zip(rows, pdfs)]
    texts = [document_text(pdf) if reading else "" for pdf, reading in zip(pdfs, readings)]
    decisions = decide_all(list(zip(readings, texts)), Records.load(DATA_DIR / "elsinore.sqlite"))
    todo = [i for i, (reading, (_, reasons)) in enumerate(zip(readings, decisions))
            if reading and triggered(reasons, rows[i]["raw"])]

    def one(i: int) -> None:
        try:
            rows[i]["raw"]["_reread"] = ask(pdfs[i], readings[i], rows[i]["raw"], texts[i], decisions[i][1])
        except Exception as error:  # noqa: BLE001 - as panky.run: the refusal stands
            rows[i]["raw"]["_reread"] = {"error": repr(error)}

    with ThreadPoolExecutor(args.workers) as pool:
        list(pool.map(one, todo))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    found = sum(bool(rows[i]["raw"]["_reread"].get("fields")) for i in todo)
    errors = sum("error" in rows[i]["raw"]["_reread"] for i in todo)
    print(f"{len(rows)} invoices, {len(todo)} read again, {found} with a new printed value, {errors} errors -> {args.out}")
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
