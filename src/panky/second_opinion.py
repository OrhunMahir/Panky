"""A second opinion before an invoice is refused for a reading problem: the same invoices, read by another OCR model.

    PANKY_READER=m2 uv run python -m panky.run --split test --out runs/first.csv
    PANKY_READER=2  uv run python -m panky.run --split test --out runs/second.csv
    uv run python -m panky.second_opinion runs/first.csv runs/second.csv --out runs/final.csv

Two runs of panky.run over the same invoices, each with its own OCR reader, are combined. The first run's answer
stands, unless it refuses an invoice for reading reasons only (a missing field, VAT that does not add up, a failed
IBAN check digit) and the second run pays the invoice with no reason at all. Then the second run's answer is
taken whole, fields and decision, so what is written is the reading that passed every check. A firm reason in the
first run (blacklist, unknown vendor, already paid, the IBAN differs from the records, a signal) always stands:
the second opinion never overrules it, and it never refuses an invoice the first run pays.

Every answer is still Apertus's reading of one OCR text (rule 6a(i)); code only chooses between the two.
On the damaged copies of dev (small and medium OCR) this pays 2 more good invoices and no fraud.
"""

import argparse
import csv
import json
from pathlib import Path

READING = ("missing:", "vat_implausible", "iban_checksum")  # reasons that come from reading, not from the records


def detail_of(run: Path) -> Path:
    """The detail file panky.run writes next to a run: logs/<name>_detail.jsonl."""
    return Path("logs") / f"{run.stem}_detail.jsonl"


def reasons_by_id(detail: Path) -> dict[str, list[str]]:
    rows = [json.loads(line) for line in detail.open(encoding="utf-8")]
    return {row["id"]: row.get("reasons", []) for row in rows}


def reading_only(reasons: list[str]) -> bool:
    return bool(reasons) and all(reason.startswith(READING) for reason in reasons)


def combine(first: list[dict], first_reasons: dict[str, list[str]], second: list[dict],
            second_reasons: dict[str, list[str]]) -> tuple[list[dict], list[str]]:
    """(the combined rows in the first run's order, the ids answered by the second run)."""
    other = {row["id"]: row for row in second}
    if set(other) != {row["id"] for row in first} or len(other) != len(first):
        raise ValueError("the two runs do not answer the same invoices")
    rows, taken = [], []
    for row in first:
        invoice = row["id"]
        if (row["disposition"] == "not_pay" and reading_only(first_reasons.get(invoice, []))
                and other[invoice]["disposition"] == "pay" and not second_reasons.get(invoice)):
            rows.append(other[invoice])
            taken.append(invoice)
        else:
            rows.append(row)
    return rows, taken


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("first", type=Path, help="the CSV of the first run (its answers stand)")
    parser.add_argument("second", type=Path, help="the CSV of the run with the other OCR reader")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--first-detail", type=Path, help="default: logs/<first>_detail.jsonl")
    parser.add_argument("--second-detail", type=Path, help="default: logs/<second>_detail.jsonl")
    args = parser.parse_args()
    first = list(csv.DictReader(args.first.open(newline="", encoding="utf-8")))
    second = list(csv.DictReader(args.second.open(newline="", encoding="utf-8")))
    rows, taken = combine(first, reasons_by_id(args.first_detail or detail_of(args.first)), second,
                          reasons_by_id(args.second_detail or detail_of(args.second)))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=["id", "extraction", "disposition"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows)} invoices -> {args.out}; {len(taken)} answered by the second reading")


if __name__ == "__main__":
    main()
