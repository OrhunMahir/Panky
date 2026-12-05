"""Re-decide a panky.run detail file with the current code, without a single model call.

    uv run python -m evaluation.replay logs/<run>_detail.jsonl runs/<run>_replay.csv [--split train]

panky.run keeps every raw model answer in logs/<run>_detail.jsonl. This rebuilds each extraction from
its raw answer with the current panky.extract, decides the file as one batch with the current
panky.decide and the cached OCR text, looks for signals again as panky.run does, and writes a
submission-shaped CSV for `make eval` / `make peek`. A rule change is measured in seconds, on exactly
the readings of a real run.

A damaged copy has the name of its original, so the detail file says which PDF each answer was read from.
A PDF that is missing or has changed since the run stops the replay. Detail files from before 4 Dec, 21:00
do not say it: name the folder of data/ that was read with --split.
"""

import argparse
import gzip
import hashlib
import json
from pathlib import Path

import pandas as pd

from panky import guard, qr
from panky.decide import Records, corrected, decide_all
from panky.extract import kept, signals, to_extraction
from panky.ocr import document_text
from panky.reread import redecided

from .common import DATA_DIR


def source_pdf(row: dict, split: str | None) -> Path:
    """The PDF this answer was read from; stops when that is not known or not the same file any more."""
    source = row.get("source") or {"split": split}
    if source["split"] is None:
        raise SystemExit(
            f"{row['id']}: this detail file does not say which PDFs were read. Name their folder in "
            f"{DATA_DIR}/: --split train, test or degraded (make replay FROM=degraded)."
        )
    pdf = DATA_DIR / source["split"] / f"{row['id']}.pdf"
    if not pdf.exists():
        raise SystemExit(f"{pdf} is missing: these answers were read from it.")
    if "sha256" in source and hashlib.sha256(pdf.read_bytes()).hexdigest() != source["sha256"]:
        raise SystemExit(
            f"{pdf} is not the file these answers were read from: run panky.run again."
        )
    return pdf


def page_signals(pdf: Path, page: str) -> list[str]:
    """The signals of the current code for this PDF, found as panky.extract.extract_once finds them."""
    bill, text = qr.find_file(pdf), guard.neutralise(page)
    evidence = "\n" + guard.neutralise(qr.as_evidence(bill)) if bill else ""
    return signals({}, text, text + evidence, bill)


def replay(
    detail: Path,
    out: Path,
    records: Records | None = None,
    text=document_text,
    split: str | None = None,
    find_signals=page_signals,
    detail_out: Path | None = None,
) -> int:
    """Write the replayed CSV; return the number of invoices."""
    opener = gzip.open if detail.suffix == ".gz" else open
    with opener(detail, "rt", encoding="utf-8") as source:
        rows = [json.loads(line) for line in source]
    readings = [to_extraction(row["raw"]) if "raw" in row else None for row in rows]
    pdfs = [source_pdf(row, split) if "raw" in row else None for row in rows]
    texts = [text(pdf) if pdf else "" for pdf in pdfs]
    records = records or Records.load(DATA_DIR / "elsinore.sqlite")
    decisions = decide_all(list(zip(readings, texts, strict=True)), records)
    table = []
    details = []
    for row, reading, pdf, page, decision in zip(
        rows, readings, pdfs, texts, decisions, strict=True
    ):
        found = find_signals(pdf, page) if pdf else []  # as panky.run: any signal means not_pay
        keep = kept(row["raw"]) if reading else frozenset()
        if reading:  # the second reading before a refusal, as panky.run (panky.reread)
            reading, page, decision, keep = redecided(row["raw"], reading, page, decision, records)
        disposition, reasons = decision
        table.append(
            {
                "id": row["id"],
                "extraction": corrected(
                    reading,
                    page,
                    keep=keep,
                    rec=records,
                    terms=row["raw"].get("payment_terms_days"),
                ).model_dump_json()
                if reading
                else "{}",
                "disposition": "not_pay" if reasons or found else disposition,
            }
        )
        if detail_out is not None:
            if not reading or "sha256" not in row.get("source", {}):
                raise ValueError("digit replay requires a complete, hash-bound Apertus reading")
            details.append(
                {
                    **row,
                    "disposition": table[-1]["disposition"],
                    "reasons": reasons + found,
                    "raw": {**row["raw"], "_signals": found},
                    "extraction": json.loads(table[-1]["extraction"]),
                }
            )
    out.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(table).sort_values("id").to_csv(out, index=False, lineterminator="\n")
    if detail_out is not None:
        detail_out.parent.mkdir(parents=True, exist_ok=True)
        detail_out.write_text(
            "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in details), encoding="utf-8"
        )
    return len(table)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "detail", type=Path, help="a panky.run detail file, logs/<run>_detail.jsonl"
    )
    parser.add_argument("out", type=Path, help="the CSV to write")
    parser.add_argument(
        "--detail-out",
        type=Path,
        help="also record the current reasons for paired digit evaluation",
    )
    parser.add_argument(
        "--split", help="the folder of data/ that was read, for a detail file that does not say it"
    )
    arguments = parser.parse_args()
    count = replay(
        arguments.detail, arguments.out, split=arguments.split, detail_out=arguments.detail_out
    )
    print(f"{count} invoices replayed -> {arguments.out}")


if __name__ == "__main__":
    main()
