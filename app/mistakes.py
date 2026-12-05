"""What we got wrong, where the right answers are known: the training invoices we built it with.

Kaggle gives one score for a whole file and does not say which invoices are wrong. The holdout is only
ever read as a total, so `results` leaves it out.
"""

import csv
from functools import cache

import results
from words import t

from evaluation.common import ground_truths
from evaluation.errors import mismatches
from utils.models import InvoiceExtraction

ANSWERS = results.ROOT / "data" / "train.csv"
RUNS = results.ROOT / "eval" / "runs.csv"
MANIFEST = results.ROOT / "submissions" / "MANIFEST.md"
# Scored field -> its name on the site, and what to highlight on the invoice.
FIELDS = {
    "payment.iban": ("IBAN", "iban"),
    "payment.reference": ("Reference", "reference"),
    "total": ("Total", "total"),
    "subtotal": ("Without VAT", "subtotal"),
    "currency": ("Currency", "total"),
    "number": ("Invoice number", "number"),
    "issued_on": ("Issued", "issued"),
    "due_on": ("Due", "due"),
    "issuer.name": ("Vendor", "name"),
    "issuer.uid": ("Company number", "uid"),
    "issuer.address.street": ("Street", "street"),
    "issuer.address.house_number": ("House number", "street"),
    "issuer.address.zip": ("Postcode", "place"),
    "issuer.address.city": ("City", "place"),
    "issuer.address.country": ("Country", "place"),
}


def kaggle_scores() -> list[float]:
    """The scores that were better than all before, the best last."""
    best: list[float] = []
    if RUNS.exists():
        with RUNS.open(encoding="utf-8", newline="") as file:
            for row in csv.DictReader(file):
                score = float(row["kaggle_public"] or 0)
                if score > max(best, default=0):
                    best.append(score)
    # The newest uploads are only in the manifest: name, submission, score, ...
    if MANIFEST.exists():
        uploads = [line.split("|") for line in MANIFEST.read_text(encoding="utf-8").splitlines()]
        scores = {float(u[3].strip(" *")) for u in uploads if len(u) > 4 and u[2].strip().isdigit()}
        best += sorted(score for score in scores if score > max(best, default=0))
    return best


@cache
def answers() -> dict:
    return {truth.id: truth for truth in ground_truths()} if ANSWERS.exists() else {}


def wrong_values(result: dict) -> list[tuple]:
    """(field, right value, our value)"""
    ours = result.get("extraction")
    truth = answers()[result["id"]].extraction
    return mismatches(truth, ours and InvoiceExtraction.model_validate(ours))


def decided_wrong(result: dict) -> bool:
    return result["disposition"] != answers()[result["id"]].disposition.value


def shown(field: str, value: object) -> str:
    if value is None:
        return t("Not on the invoice")
    if field in ("total", "subtotal"):
        return results.money(value)
    if field.endswith("_on"):
        return results.long_date(str(value))
    return str(value)


def explained(result: dict) -> list[dict]:
    """Each mistake as a note on the invoice."""
    notes = []
    if decided_wrong(result):
        right, ours = t("Pay"), t("Don’t pay")
        if result["disposition"] == "pay":
            right, ours = ours, right
        text = t("The right decision: {decision}", decision=right)
        notes.append({"text": text, "fields": "", "ours": t("We said: {decision}", decision=ours)})
    for field, right, ours in wrong_values(result):
        name, place = FIELDS[field]
        text = f"{t(name)}: {shown(field, right)}"
        read = t("We read: {value}", value=shown(field, ours))
        ours = t("We found nothing.") if ours is None else read
        notes.append({"text": text, "fields": place, "ours": ours})
    return notes


def right_places(result: dict, pages: list[list[dict]]) -> dict[str, dict]:
    """Where the right values are printed."""
    truth = answers()[result["id"]].extraction.model_dump(mode="json")
    return results.marks({"extraction": truth}, pages)
