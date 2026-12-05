"""An invoice is paid only when a second reading confirms its invoice number.

    uv run python -m panky.agreement runs/combined.csv runs/first.csv runs/second.csv runs/third.csv runs/vision.csv \
        --out runs/agreed.csv

The combined answer (panky.second_opinion) pays an invoice; the runs are the readings of the same invoices with
other OCR readers and the vision transcription. If fewer than two of the runs read the invoice number the
combined answer pays on, the invoice is refused instead: a number only one reading sees may be one that an
invoice hides and one reader made out through a patch. Fields stay as they are; only the decision changes.

On the training data no pay lacks this agreement (76 of 76 on the mildly degraded and damaged copies), so the
rule changes nothing there; it is a guard for decide.own_numbering, which accepts a number at no label.
"""

import argparse
import csv
import json
from pathlib import Path

NEEDED = 2  # readings that must have the same invoice number


def number(row: dict) -> str | None:
    value = (json.loads(row["extraction"]) or {}).get("number")
    return value.strip() if isinstance(value, str) and value.strip() else None


def agreed(combined: list[dict], runs: list[list[dict]]) -> tuple[list[dict], list[str]]:
    """(the combined rows with unconfirmed pays refused, the ids refused)."""
    readings = [{row["id"]: row for row in run} for run in runs]
    ids = {row["id"] for row in combined}
    if any(set(reading) != ids for reading in readings):
        raise ValueError("the runs do not answer the same invoices")
    rows, refused = [], []
    for row in combined:
        if row["disposition"] == "pay":
            paid_on = number(row)
            confirmed = sum(paid_on is not None and number(reading[row["id"]]) == paid_on for reading in readings)
            if confirmed < NEEDED:
                row = {**row, "disposition": "not_pay"}
                refused.append(row["id"])
        rows.append(row)
    return rows, refused


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("combined", type=Path)
    parser.add_argument("runs", type=Path, nargs="+")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    load = lambda path: list(csv.DictReader(path.open(newline="", encoding="utf-8")))
    rows, refused = agreed(load(args.combined), [load(path) for path in args.runs])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=["id", "extraction", "disposition"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows)} invoices -> {args.out}; {len(refused)} pays refused for an unconfirmed invoice number")


if __name__ == "__main__":
    main()
