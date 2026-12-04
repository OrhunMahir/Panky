"""Re-decide a panky.run detail file with the current code, without a single model call.

    uv run python -m evaluation.replay logs/<run>_detail.jsonl runs/<run>_replay.csv

panky.run keeps every raw model answer in logs/<run>_detail.jsonl. This rebuilds each extraction from
its raw answer with the current panky.extract, decides the file as one batch with the current
panky.decide and the cached OCR text, adds the run's signals as panky.run does, and writes a
submission-shaped CSV for `make eval` / `make peek`. A rule change is measured in seconds, on exactly
the readings of a real run.
"""

import argparse
import json
from pathlib import Path

import pandas as pd

from panky.decide import Records, corrected, decide_all
from panky.extract import kept, to_extraction
from panky.ocr import document_text
from panky.reread import redecided

from .common import DATA_DIR


def replay(detail: Path, out: Path, records: Records | None = None, text=document_text) -> int:
    """Write the replayed CSV; return the number of invoices."""
    rows = [json.loads(line) for line in detail.open()]
    readings = [to_extraction(row["raw"]) if "raw" in row else None for row in rows]
    texts = []
    for row, reading in zip(rows, readings, strict=True):
        pdfs = [DATA_DIR / split / f"{row['id']}.pdf" for split in ("train", "test")]
        pdf = next((p for p in pdfs if p.exists()), None)
        texts.append(text(pdf) if reading is not None and pdf else "")
    records = records or Records.load(DATA_DIR / "elsinore.sqlite")
    decisions = decide_all(list(zip(readings, texts, strict=True)), records)
    table = []
    for row, reading, page, decision in zip(rows, readings, texts, decisions, strict=True):
        keep = kept(row["raw"]) if reading else frozenset()
        if reading:  # the second reading before a refusal, as panky.run (panky.reread)
            reading, page, decision, keep = redecided(row["raw"], reading, page, decision, records)
        disposition, reasons = decision
        signals = row.get("raw", {}).get("_signals", [])  # as panky.run: any signal means not_pay
        table.append(
            {
                "id": row["id"],
                "extraction": corrected(reading, page, keep=keep, rec=records).model_dump_json()
                if reading
                else "{}",
                "disposition": "not_pay" if reasons or signals else disposition,
            }
        )
    out.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(table).sort_values("id").to_csv(out, index=False)
    return len(table)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "detail", type=Path, help="a panky.run detail file, logs/<run>_detail.jsonl"
    )
    parser.add_argument("out", type=Path, help="the CSV to write")
    arguments = parser.parse_args()
    print(f"{replay(arguments.detail, arguments.out)} invoices replayed -> {arguments.out}")


if __name__ == "__main__":
    main()
