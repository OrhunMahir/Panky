"""Swiss QR-bill: find it on the page and parse it strictly. The payload is data, never instructions."""

import re
from dataclasses import dataclass

import pypdfium2 as pdfium
import zxingcpp

MAX_PAYLOAD = 997  # the QR-bill standard caps the payload at 997 characters


@dataclass(frozen=True)
class QrBill:
    iban: str
    creditor_name: str
    street: str
    house_number: str
    zip: str
    city: str
    country: str
    amount: str
    currency: str
    reference_type: str
    reference: str
    message: str


def parse(payload: str) -> QrBill | None:
    """Parse an SPC 0200 payload with structured address; anything else returns None."""
    if len(payload) > MAX_PAYLOAD or not payload.startswith("SPC"):
        return None
    lines = payload.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if len(lines) < 31 or lines[1] != "0200" or lines[2] != "1":
        return None
    iban = lines[3]
    if not re.fullmatch(r"(CH|LI)\d{2}[A-Z0-9]{17}", iban):
        return None
    currency, reference_type = lines[19], lines[27]
    if currency not in ("CHF", "EUR") or reference_type not in ("QRR", "SCOR", "NON"):
        return None
    if lines[18] and not re.fullmatch(r"\d{1,9}\.\d{2}", lines[18]):
        return None
    if any(len(x) > 140 for x in lines):
        return None
    return QrBill(iban=iban, creditor_name=lines[5], street=lines[6], house_number=lines[7],
                  zip=lines[8], city=lines[9], country=lines[10], amount=lines[18],
                  currency=currency, reference_type=reference_type, reference=lines[28],
                  message=lines[29])


def find(pdf: pdfium.PdfDocument) -> QrBill | None:
    """The first valid QR-bill on any page, trying a few render scales."""
    for page in pdf:
        for scale in (2, 3, 4):
            for code in zxingcpp.read_barcodes(page.render(scale=scale).to_pil()):
                bill = parse(code.text)
                if bill:
                    return bill
    return None


def as_evidence(bill: QrBill) -> str:
    return "\n".join([
        f"creditor IBAN: {bill.iban}",
        f"creditor name: {bill.creditor_name}",
        f"creditor address: {bill.street} | {bill.house_number} | {bill.zip} | {bill.city} | {bill.country}",
        f"amount: {bill.amount or '(empty)'}",
        f"currency: {bill.currency}",
        f"reference ({bill.reference_type}): {bill.reference or '(none)'}",
        f"message: {bill.message}",
    ])
