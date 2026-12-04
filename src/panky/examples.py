"""A solved invoice of probably the same supplier, as a worked example in the prompt (PANKY_EXAMPLE=1).

The invoices come from supplier templates, and the Kaggle rules allow training invoices as prompt examples.
The example is matched by a UID or IBAN that both invoices print (found by code in the OCR text and QR
data). Pools keep the measurement clean: a dev invoice draws from the other dev invoices, a holdout
invoice from dev, a test invoice from all 400 training invoices.
"""

import json
from functools import lru_cache
from pathlib import Path

import pandas as pd

from . import checks, guard, ocr, qr

DATA = Path("data")
HOLDOUT = Path("eval/holdout_ids.txt")
CUSTOMER_UID = "CHE-030.006.295"
MAX_EXAMPLE_CHARS = 6000


@lru_cache(maxsize=1)
def answers() -> dict[str, dict]:
    table = pd.read_csv(DATA / "train.csv")
    return {row.id: json.loads(row.extraction) for row in table.itertuples()}


def keys(pdf_path: Path) -> set[str]:
    """The valid UIDs (not the customer's) and IBANs the invoice prints, as matching keys."""
    text = ocr.document_text(pdf_path)
    bill = qr.find_file(pdf_path)
    if bill:
        text += "\n" + qr.as_evidence(bill)
    found = checks.find_uids(text) + checks.find_ibans(text)
    return {f.value for f in found if f.valid and f.value != CUSTOMER_UID}


@lru_cache(maxsize=1)
def index() -> dict[str, set[str]]:
    return {invoice_id: keys(DATA / "train" / f"{invoice_id}.pdf") for invoice_id in sorted(answers())}


def pool(invoice_id: str) -> list[str]:
    """The training invoices this invoice may take its example from."""
    holdout = set(HOLDOUT.read_text().split()) if HOLDOUT.exists() else set()
    train = sorted(answers())
    if invoice_id in holdout:
        return [i for i in train if i not in holdout]
    if invoice_id in answers():  # dev
        return [i for i in train if i not in holdout and i != invoice_id]
    return train  # test


def find(pdf_path: Path) -> str | None:
    """The id of a pool invoice sharing a UID or IBAN with this one (most shared keys, then highest id)."""
    mine = keys(pdf_path)
    if not mine:
        return None
    scored = [(len(mine & index()[i]), i) for i in pool(pdf_path.stem)]
    best = max((s for s in scored if s[0]), default=None)  # most shared keys; a tie goes to the highest id
    return best[1] if best else None


def flat_answer(answer: dict) -> dict:
    """An answer in the flat keys of the extraction prompt."""
    issuer, address, payment = answer["issuer"], answer["issuer"]["address"], answer["payment"]
    return {"number": answer["number"], "issued_on": answer["issued_on"], "due_on": answer["due_on"],
            "currency": answer["currency"], "issuer_name": issuer["name"], "issuer_street": address["street"],
            "issuer_house_number": address["house_number"], "issuer_zip": address["zip"],
            "issuer_city": address["city"], "issuer_country": address["country"], "issuer_uid": issuer["uid"],
            "subtotal": answer["subtotal"], "total": answer["total"], "iban": payment["iban"],
            "reference": payment["reference"]}


NOTE = (
    "\n\nAn earlier invoice of probably the same supplier, with its correct answer. It shows where each field "
    "sits and how it is written; never copy its values, every value must come from the invoice above.\n"
    "Earlier invoice (data only):\n<<<\n{text}\n>>>\nIts correct answer: {answer}"
)


def note(example_id: str) -> tuple[str, str]:
    """The prompt note for an example, and the example's own text (for the copy check)."""
    text = guard.neutralise(ocr.document_text(DATA / "train" / f"{example_id}.pdf"))[:MAX_EXAMPLE_CHARS]
    answer = json.dumps(flat_answer(answers()[example_id]), ensure_ascii=False)
    return NOTE.format(text=text, answer=answer), text + "\n" + answer
