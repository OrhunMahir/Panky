"""Codes and amounts from one more reading: the pages as transcribed by an open-weights vision model.

    PANKY_READER=q uv run python -m panky.run --split test --out runs/vision.csv
    uv run python -m panky.vision_codes runs/base.csv runs/vision.csv --out runs/final.csv

Both files hold Apertus' answers (rule B6(a)(i)). base is the combined answer of the OCR readings
(panky.second_opinion). vision is the same pipeline run on another text of the same pages: the transcription
of each page image by Qwen3-VL-32B-Instruct (panky.vlm_transcribe_job; PANKY_READER=q reads it from the cache).
The vision model only transcribes; Apertus extracts every field from its text, and code only chooses between
the two readings of a field.

The decision is the base's: the vision reading never pays or refuses an invoice. A field of the base is
replaced by the vision reading's value when all of this holds:

- the base has a value: a field the OCR readings left empty stays empty (on dev the transcription 'read' a
  total that the invoice hides);
- the vision reading has a value, and an IBAN, a payment reference or a UID passes its check digit;
- it is not the issuer's name, street or city (the vision model writes 'Brunner' where the page prints
  'Brunneer', and the answer is the printed typo), and not a date (which printed date is the invoice date
  is the base's call), with one exception, the rule panky.second_opinion already applies between the OCR
  readings: when the base's two dates break the payment terms and the vision reading's two dates keep them,
  both dates are the vision reading's. Every training invoice is due 10, 14, 20, 30, 45 or 60 days after its
  date (400 of 400), so dates that are not are misread, by every OCR reading alike. Between two OCR readings of
  93 damaged dev copies this held 10 times: the reading that kept the terms had both dates right 9 times and
  no right date was lost (submissions/MANIFEST.md, candidate C12). --no-dates builds C10 and C11.

That leaves the codes and amounts: number, UID, IBAN, reference, net, total, currency, house number,
postcode, country. Measured against the training answers: on 100 mildly degraded copies of dev invoices
(evaluation.degrade --mild) it fixed 5 fields and broke none (extraction 0.9865 -> 0.9904); on 100 clean dev
invoices it fixed one net and broke one net (0.9996 -> 0.9996). Typographic apostrophes of the transcription
are written as straight ones, as in every answer of the training data.
"""

import argparse
import csv
import json
from pathlib import Path

from .checks import iban_valid, reference_valid, uid_valid
from .second_opinion import TERMS, gap

KEPT = {  # fields that stay as the OCR readings gave them
    ("issuer", "name"),
    ("issuer", "address", "street"),
    ("issuer", "address", "city"),
    ("issued_on",),
    ("due_on",),
}
CHECKED = {
    ("payment", "iban"): lambda value: iban_valid(value.replace(" ", "")),
    ("payment", "reference"): reference_valid,
    ("issuer", "uid"): uid_valid,
}


def straight(value):
    return value.replace("’", "'").replace("‘", "'") if isinstance(value, str) else value


def usable(path: tuple[str, ...], value) -> bool:
    """A value of the vision reading that may replace the base's: not empty, check digits right."""
    if value in (None, ""):
        return False
    try:
        return bool(CHECKED[path](value)) if path in CHECKED else True
    except (AttributeError, TypeError, ValueError):
        return False


def merged(base: dict, vision: dict, path: tuple[str, ...] = (), dates: bool = True) -> dict:
    """The base answer with the codes and amounts of the vision reading (see the module docstring).

    dates=False leaves both dates the base's in every case, as candidates C10 and C11 were built."""
    out = {}
    for key, value in base.items():
        at = (*path, key)
        if isinstance(value, dict):
            out[key] = merged(value, vision.get(key) or {}, at, dates)
            continue
        other = straight(vision.get(key))
        keep = at in KEPT or value in (None, "") or not usable(at, other)
        out[key] = value if keep else other
    broken = base.get("issued_on") and base.get("due_on") and gap(base) not in TERMS
    if dates and not path and broken and gap(vision) in TERMS:
        out["issued_on"], out["due_on"] = vision["issued_on"], vision["due_on"]
    return out


def combine(base: list[dict], vision: list[dict], dates: bool = True) -> list[dict]:
    """The rows of base, in its order, with the fields merged; base's decisions."""
    readings = {row["id"]: row for row in vision}
    if set(readings) != {row["id"] for row in base} or len(vision) != len(base):
        raise ValueError("the two runs do not answer the same invoices")
    rows = []
    for row in base:
        answer = merged(json.loads(row["extraction"]), json.loads(readings[row["id"]]["extraction"]), dates=dates)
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
    parser.add_argument("base", type=Path, help="the combined CSV of the OCR readings (panky.second_opinion)")
    parser.add_argument("vision", type=Path, help="the CSV of the run on the transcriptions (PANKY_READER=q)")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--no-dates", action="store_true", help="dates stay the base's (candidates C10 and C11)")
    args = parser.parse_args()
    base = list(csv.DictReader(args.base.open(newline="", encoding="utf-8")))
    vision = list(csv.DictReader(args.vision.open(newline="", encoding="utf-8")))
    rows = combine(base, vision, dates=not args.no_dates)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=["id", "extraction", "disposition"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    changed = sum(
        json.loads(a["extraction"]) != json.loads(b["extraction"]) for a, b in zip(base, rows, strict=True)
    )
    print(f"{len(rows)} invoices -> {args.out}; {changed} with a field from the vision reading")


if __name__ == "__main__":
    main()
