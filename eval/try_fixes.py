"""Tries the fixes of docs/FAILING_INVOICES.md on saved dev readings: what would they repair or break?

    uv run python eval/try_fixes.py logs/dev_submission_detail.jsonl

Needs no model calls. Each rule gets a reading of panky.run and the page text, and returns the fields
it would change. Dev only.
"""

import datetime as dt
import json
import re
import sys
from collections import Counter
from pathlib import Path

from evaluation.common import ground_truths, invoice_pdf, split_ids
from panky import ocr
from panky.extract import AMOUNT_TOKEN, dates_on_page, parse_amount

RATE_AND_BASE = re.compile(  # 'VAT 2.6% on 13'288.95'
    r"(?:vat|mwst|ust|tva|iva)\.?\s+(\d{1,2}(?:[.,]\d+)?)\s?%\s+(?:on|auf|sur|su|di|von)\s+"
    r"(?:chf|eur|fr\.?)?\s*(" + AMOUNT_TOKEN.pattern + ")",
    re.IGNORECASE,
)


def dates(reading: dict, text: str) -> dict:
    """Invoice date + payment days = due date. If not, take the printed dates for which it is true."""
    x, terms = reading["extraction"], str(reading["raw"].get("payment_terms_days") or "")
    days = re.search(r"\d+", terms)
    if not (x["issued_on"] and x["due_on"] and days and 0 < int(days.group()) <= 180):
        return {}
    issued, due = (dt.date.fromisoformat(x[key]) for key in ("issued_on", "due_on"))
    term = dt.timedelta(days=int(days.group()))
    printed = {dt.date.fromisoformat(day) for day in dates_on_page(text)}
    if issued + term == due:
        return {}
    if due in printed and due - term in printed:
        return {"issued_on": str(due - term)}
    if issued + term in printed:
        return {"due_on": str(issued + term)}
    if printed and max(printed) - term in printed:
        return {"issued_on": str(max(printed) - term), "due_on": str(max(printed))}
    return {}


def subtotal(reading: dict, text: str) -> dict:
    """The subtotal is the sum over all VAT rates, if those amounts plus their VAT give the total."""
    x = reading["extraction"]
    found = RATE_AND_BASE.findall(text)
    bases = {(float(rate.replace(",", ".")), parse_amount(base)) for rate, base in found}
    if not bases or None in (x["total"], x["subtotal"], *(base for _, base in bases)):
        return {}
    net = round(sum(base for _, base in bases), 2)
    gross = sum(base * (1 + rate / 100) for rate, base in bases)
    if abs(gross - x["total"]) > 0.06 or abs(net - x["subtotal"]) < 0.005:
        return {}
    return {"subtotal": net}


def city(reading: dict, text: str) -> dict:
    """The city as printed after the postcode: with its canton, and with its typos."""
    address = reading["extraction"]["issuer"]["address"]
    postcode, read = address["zip"], address["city"]
    if not postcode or not read:
        return {}
    word = r"([^\W\d_]+(?: [A-Z]{2}(?!\w))?)"
    printed = re.findall(rf"(?<!\d){re.escape(postcode)} {word}", text)
    if read in printed:
        return {}
    for name in printed:
        if re.fullmatch(re.escape(read) + " [A-Z]{2}", name) or sorted(name) == sorted(read):
            return {"issuer.address.city": name}
    return {}


def main() -> None:
    dev = split_ids("dev")
    truths = {truth.id: truth for truth in ground_truths() if truth.id in dev}
    lines = Path(sys.argv[1]).read_text(encoding="utf-8").splitlines()
    readings = [reading for reading in map(json.loads, lines) if reading["id"] in dev]
    for rule in (dates, subtotal, city):
        outcomes, details = Counter(), []
        for reading in readings:
            if "extraction" not in reading:
                continue
            text = ocr.document_text(invoice_pdf(reading["id"]))
            for field, value in rule(reading, text).items():
                truth, before = truths[reading["id"]].extraction, reading["extraction"]
                for part in field.split("."):
                    truth, before = getattr(truth, part), before[part]
                right, was_right = str(value) == str(truth), str(before) == str(truth)
                outcome = "repaired" if right else "broken" if was_right else "still wrong"
                outcomes[outcome] += 1
                details.append(f"  {outcome}: {reading['id']} {field}: {before} -> {value}")
        print(rule.__name__, dict(outcomes), *details, sep="\n")


if __name__ == "__main__":
    main()
