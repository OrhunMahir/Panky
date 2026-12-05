"""C12 with the two small-model OCR readings run only where they can change the answer.

    uv run python -m panky.cascade runs/c12_first.csv runs/c12_second.csv runs/c12_third.csv runs/c12_vision.csv \
        --out runs/cascade.csv [--check submissions/candidate_c12_test.csv]

C12 reads every invoice four times (medium OCR, small OCR, small OCR with rows along the tilt, the vision
transcription) and asks Apertus about each text. The second and third readings are only consulted by
panky.second_opinion and panky.agreement, and only in these cases, all visible in the first and the vision
reading alone:

- the first reading refuses the invoice for reading reasons only (a second reading may pay it);
- its payment reference fails the check digit (another reading's valid one is taken);
- its invoice and due date break the payment terms, or one is missing (another reading's pair is taken);
- it left the invoice date, due date, currency or a part of the address empty (another reading fills it);
- it pays, and the vision reading has another invoice number (agreement needs two readings with the number).

Everywhere else the second and third readings cannot change a single field or decision, so they are not
run. `answer` builds an invoice's answer this way; the file is byte-identical to C12 on any set of
invoices by construction, which `--check` confirms on a given file. Every field is still Apertus' reading
(rule 6a(i)); code only decides which readings to ask for.
"""

import argparse
import csv
import json
from collections import Counter
from collections.abc import Callable
from pathlib import Path

from . import agreement, second_opinion, vision_codes
from .checks import reference_valid
from .second_opinion import ADDRESS, FILLABLE, TERMS, gap, reading_only

Row = dict
Reading = tuple[Row, list[str]]  # a run's row of one invoice and its reasons (logs/<run>_detail.jsonl)


def why_more(first: Row, first_reasons: list[str], vision: Row) -> list[str]:
    """Why the second and third readings are needed for this invoice; empty when they cannot change it."""
    why = []
    if first["disposition"] == "not_pay" and reading_only(first_reasons):
        why.append("reading_refusal")
    x = json.loads(first["extraction"] or "{}")
    if x:
        reference = (x.get("payment") or {}).get("reference")
        if reference and not reference_valid(reference):
            why.append("reference_check")
        if gap(x) not in TERMS:
            why.append("dates")
        if any(x.get(key) in (None, "") for key in FILLABLE):
            why.append("empty_field")
        address = (x.get("issuer") or {}).get("address") or {}
        if address and any(address.get(key) in (None, "") for key in ADDRESS):
            why.append("empty_address")
    if first["disposition"] == "pay":
        paid_on = agreement.number(first)
        if paid_on is not None and agreement.number(vision) != paid_on:
            why.append("agreement")
    return why


def answer(first: Reading, vision: Row, more: Callable[[], list[Reading]], dates: bool = True) -> tuple[Row, list[str]]:
    """(C12's answer for one invoice, why the second and third readings were asked for: empty if they were not).

    more() runs the second and third readings of this invoice; it is called only when needed."""
    row, reasons = first
    why = why_more(row, reasons, vision)
    runs = [row, vision]
    base = row
    if why:
        others = more()
        invoice = row["id"]
        (second, second_reasons), *rest = [([r], {invoice: rs}) for r, rs in others]
        combined, _ = second_opinion.combine([row], {invoice: reasons}, second, second_reasons, *rest)
        base = combined[0]
        runs = [row, *(r for r, _ in others), vision]
    agreed, _ = agreement.agreed([base], [[r] for r in runs])
    return vision_codes.combine(agreed, [vision], dates=dates)[0], why


def load(path: Path) -> list[Row]:
    return list(csv.DictReader(path.open(newline="", encoding="utf-8")))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path)
    parser.add_argument("third", type=Path)
    parser.add_argument("vision", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--check", type=Path, help="a file of the full pipeline that the output must equal byte for byte")
    parser.add_argument("--no-dates", action="store_true", help="as vision_codes --no-dates (C10, C11)")
    args = parser.parse_args()
    runs = [load(path) for path in (args.first, args.second, args.third, args.vision)]
    reasons = [second_opinion.reasons_by_id(second_opinion.detail_of(path)) for path in (args.first, args.second, args.third)]
    by_id = [{row["id"]: row for row in run} for run in runs]
    rows, asked = [], Counter()
    for row in runs[0]:
        invoice = row["id"]
        more = lambda i=invoice: [(by_id[k][i], reasons[k].get(i, [])) for k in (1, 2)]
        out, why = answer((row, reasons[0].get(invoice, [])), by_id[3][invoice], more, dates=not args.no_dates)
        rows.append(out)
        asked.update(why)
        asked["invoices asking for more"] += bool(why)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=["id", "extraction", "disposition"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    n = len(rows)
    print(f"{n} invoices -> {args.out}; second and third readings needed for {asked['invoices asking for more']} "
          f"({asked['invoices asking for more'] / max(n, 1):.0%}), skipped for the others")
    for key, count in sorted(asked.items()):
        if key != "invoices asking for more":
            print(f"  {key}: {count}")
    if args.check:
        same = args.out.read_bytes() == args.check.read_bytes()
        print("identical to" if same else "DIFFERS from", args.check)
        if not same:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
