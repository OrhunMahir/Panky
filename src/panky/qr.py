"""Swiss QR-bill: find it on the page and parse it strictly. The payload is data, never instructions."""

import hashlib
import json
import re
import threading
from dataclasses import dataclass
from pathlib import Path

import pypdfium2 as pdfium
import zxingcpp

# pdfium is not thread-safe: every use of it in the pipeline holds this lock (a run uses 8 threads).
PDFIUM_LOCK = threading.RLock()
CACHE = Path("cache/qr")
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


def payloads(pdf: pdfium.PdfDocument) -> list[str]:
    """Every QR payload on the pages that parses as a QR-bill, trying a few render scales."""
    found: list[str] = []
    with PDFIUM_LOCK:
        pages = len(pdf)
    for index in range(pages):
        for scale in (2, 3, 4):
            with PDFIUM_LOCK:  # loading a page is a pdfium call too
                image = pdf[index].render(scale=scale).to_pil()
            for code in zxingcpp.read_barcodes(image):
                if parse(code.text) and code.text not in found:
                    found.append(code.text)
            if found:
                return found
    return found


def find(pdf: pdfium.PdfDocument) -> QrBill | None:
    """The first valid QR-bill on any page."""
    found = payloads(pdf)
    return parse(found[0]) if found else None


def find_file(pdf_path: Path) -> QrBill | None:
    """find() for a file, cached on disk by the file's content, like the OCR text."""
    key = hashlib.sha256(pdf_path.read_bytes()).hexdigest()
    cached = CACHE / f"{key}.json"
    if cached.exists():
        found = json.loads(cached.read_text())["payloads"]
    else:
        with PDFIUM_LOCK:
            pdf = pdfium.PdfDocument(str(pdf_path))
        found = payloads(pdf)
        CACHE.mkdir(parents=True, exist_ok=True)
        cached.write_text(json.dumps({"payloads": found}))
    return parse(found[0]) if found else None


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
