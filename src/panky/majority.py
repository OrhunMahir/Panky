"""Codes and amounts by the majority of the OCR readings, for a final without any vision model.

    uv run python -m panky.majority runs/base.csv runs/first.csv runs/second.csv runs/third.csv --out runs/final.csv

base is the combined answer of the OCR readings (panky.second_opinion, then panky.agreement); the runs are the
three readings themselves, each an Apertus answer on another OCR text of the same pages (rule B6(a)(i): code
only chooses between Apertus' readings of a field). The decision is always the base's.

A field of the base is replaced when the base has a value and two of the readings agree on another value
(for an IBAN, a payment reference or a UID, one that passes its check digit). An empty majority never
empties a field: the small OCR misses a UID that the medium one reads (holdout). The two dates go together:
both are taken only when two readings agree on both and those keep the payment terms (10, 14, 20, 30, 45 or
60 days on 400 of 400 training invoices).

Train 400 (readings m2, small, tilt; base = second opinion + agreement): 5 fields fixed (2 issuer names whose
accent or space the medium OCR lost, 3 dates of 2 invoices), 0 broken, 0 decisions (it never decides).
"""

import argparse
import csv
import json
from pathlib import Path

from .second_opinion import TERMS, gap
from .vision_codes import straight, usable

DATES = ("issued_on", "due_on")


def voted(base: dict, readings: list[dict], path: tuple[str, ...] = ()) -> dict:
    out = {}
    for key, value in base.items():
        at = (*path, key)
        if isinstance(value, dict):
            out[key] = voted(value, [r.get(key) or {} for r in readings], at)
            continue
        if not path and key in DATES:
            out[key] = value
            continue
        others = [straight(r.get(key)) for r in readings]
        others = [v for v in others if v != value and v not in (None, "") and usable(at, v)]
        winner = next((v for v in others if others.count(v) >= 2), None)
        out[key] = value if value in (None, "") or winner is None else winner
    if not path:
        mine = tuple(base.get(k) for k in DATES)
        pairs = [tuple(r.get(k) for k in DATES) for r in readings]
        pairs = [p for p in pairs if p != mine and all(p) and gap(dict(zip(DATES, p))) in TERMS]
        winner = next((p for p in pairs if pairs.count(p) >= 2), None)
        if all(mine) and winner:
            out.update(zip(DATES, winner))
    return out


def combine(base: list[dict], runs: list[list[dict]]) -> list[dict]:
    readings = [{row["id"]: row for row in run} for run in runs]
    if any(set(r) != {row["id"] for row in base} for r in readings):
        raise ValueError("the runs do not answer the same invoices")
    rows = []
    for row in base:
        answer = voted(
            json.loads(row["extraction"]), [json.loads(r[row["id"]]["extraction"]) or {} for r in readings]
        )
        rows.append(
            {
                "id": row["id"],
                "extraction": json.dumps(answer, ensure_ascii=False, separators=(",", ":")),
                "disposition": row["disposition"],
            }
        )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("base", type=Path)
    parser.add_argument("runs", type=Path, nargs="+")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    load = lambda path: list(csv.DictReader(path.open(newline="", encoding="utf-8")))
    base = load(args.base)
    rows = combine(base, [load(path) for path in args.runs])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=["id", "extraction", "disposition"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    changed = sum(json.loads(a["extraction"]) != json.loads(b["extraction"]) for a, b in zip(base, rows, strict=True))
    print(f"{len(rows)} invoices -> {args.out}; {changed} with a field from the majority of the readings")


if __name__ == "__main__":
    main()
