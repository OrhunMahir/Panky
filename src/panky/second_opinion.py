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

One field is combined on its own: the payment reference. Every reference of the training data passes its check
digit (QR or RF), so a reference that fails it was misread; when the other reading's reference passes, that one is
written. An IBAN is not treated this way: a fraud may print an IBAN that fails its check digit, and that is the answer.

Every answer is still Apertus's reading of one OCR text (rule 6a(i)); code only chooses between the two.
On the damaged copies of dev (small and medium OCR) this pays 2 more good invoices and no fraud.
"""

import argparse
import csv
import json
from pathlib import Path

from .checks import reference_valid
from .reread import READING as REREAD

READING = tuple(REREAD)  # exactly the reasons the second look treats as reading problems (not iban_checksum,
# not vat_implausible:net_as_total: a fraud may print a wrong check digit or hide its total line)


def detail_of(run: Path) -> Path:
    """The detail file panky.run writes next to a run: logs/<name>_detail.jsonl."""
    return Path("logs") / f"{run.stem}_detail.jsonl"


def reasons_by_id(detail: Path) -> dict[str, list[str]]:
    rows = [json.loads(line) for line in detail.open(encoding="utf-8")]
    return {row["id"]: row.get("reasons", []) for row in rows}


def reading_only(reasons: list[str]) -> bool:
    return bool(reasons) and all(reason in READING for reason in reasons)


def checked_vat(reasons: list[str], row: dict) -> bool:
    """A VAT reason can only be overruled by a reading that has both amounts: without a net amount the VAT check
    never runs, so 'no reason' would mean 'not checked' (15 of 24 VAT-only frauds of train would be paid)."""
    if not any(reason.startswith("vat_implausible") for reason in reasons):
        return True
    x = json.loads(row["extraction"] or "{}")
    return x.get("subtotal") is not None and x.get("total") is not None


def combine(first: list[dict], first_reasons: dict[str, list[str]], second: list[dict],
            second_reasons: dict[str, list[str]], *more: tuple[list[dict], dict[str, list[str]]]
            ) -> tuple[list[dict], list[str]]:
    """(the combined rows in the first run's order, the ids answered by another run).

    Other runs are asked in the order given: the first one that pays a reading-only refusal with no reason at
    all answers it; fields are filled from them in the same order."""
    others = [({row["id"]: row for row in rows}, reasons) for rows, reasons in ((second, second_reasons), *more)]
    ids = {row["id"] for row in first}
    if any(set(other) != ids or len(other) != len(first) for other, _ in others):
        raise ValueError("the runs do not answer the same invoices")
    rows, taken = [], []
    for row in first:
        invoice = row["id"]
        payer = None
        if row["disposition"] == "not_pay" and reading_only(first_reasons.get(invoice, [])):
            reasons = first_reasons.get(invoice, [])
            payer = next((o[invoice] for o, r in others if o[invoice]["disposition"] == "pay" and not r.get(invoice)
                          and checked_vat(reasons, o[invoice])), None)
        if payer is not None:
            rows.append(payer)
            taken.append(invoice)
            continue
        for other, _ in others:
            row = with_other_fields(with_valid_reference(row, other[invoice]), other[invoice])
        rows.append(row)
    return rows, taken


TERMS = (10, 14, 20, 30, 45, 60)  # days from invoice date to due date on every training invoice
FILLABLE = ("issued_on", "due_on", "currency")
ADDRESS = ("street", "house_number", "zip", "city", "country")


def gap(x: dict) -> int | None:
    from datetime import date

    if not x.get("issued_on") or not x.get("due_on"):
        return None
    return (date.fromisoformat(x["due_on"]) - date.fromisoformat(x["issued_on"])).days


def with_other_fields(row: dict, other: dict) -> dict:
    """Field by field, the other reading where this one is certainly worse: its invoice and due date when this
    reading's two dates break the payment terms of the training data and the other's keep them; and a value this
    reading left empty that the other reading has (both are Apertus's readings). Decisions are not touched."""
    mine, theirs = json.loads(row["extraction"] or "{}"), json.loads(other["extraction"] or "{}")
    if not mine or not theirs:
        return row
    changed = False
    if gap(mine) not in TERMS and gap(theirs) in TERMS:
        mine["issued_on"], mine["due_on"] = theirs["issued_on"], theirs["due_on"]
        changed = True
    for key in FILLABLE:
        if mine.get(key) in (None, "") and theirs.get(key) not in (None, ""):
            mine[key] = theirs[key]
            changed = True
    mine_a, theirs_a = (mine.get("issuer") or {}).get("address") or {}, (theirs.get("issuer") or {}).get("address") or {}
    for key in ADDRESS:
        if mine_a and mine_a.get(key) in (None, "") and theirs_a.get(key) not in (None, ""):
            mine_a[key] = theirs_a[key]
            changed = True
    if not changed:
        return row
    return row | {"extraction": json.dumps(mine, separators=(",", ":"), ensure_ascii=False)}


def with_valid_reference(row: dict, other: dict) -> dict:
    """The row, with the other reading's payment reference when its own fails the check digit and that one passes."""
    mine, theirs = json.loads(row["extraction"] or "{}"), json.loads(other["extraction"] or "{}")
    have = (mine.get("payment") or {}).get("reference")
    offer = (theirs.get("payment") or {}).get("reference")
    if not have or reference_valid(have) or not offer or not reference_valid(offer):
        return row
    mine["payment"]["reference"] = offer
    return row | {"extraction": json.dumps(mine, separators=(",", ":"), ensure_ascii=False)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("first", type=Path, help="the CSV of the first run (its answers stand)")
    parser.add_argument("others", type=Path, nargs="+", help="the CSVs of the runs with other OCR readers, in order")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--first-detail", type=Path, help="default: logs/<first>_detail.jsonl")
    args = parser.parse_args()
    first = list(csv.DictReader(args.first.open(newline="", encoding="utf-8")))
    runs = [(list(csv.DictReader(path.open(newline="", encoding="utf-8"))), reasons_by_id(detail_of(path)))
            for path in args.others]
    rows, taken = combine(first, reasons_by_id(args.first_detail or detail_of(args.first)), *runs[0], *runs[1:])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=["id", "extraction", "disposition"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows)} invoices -> {args.out}; {len(taken)} answered by another reading")


if __name__ == "__main__":
    main()
