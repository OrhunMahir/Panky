"""The invoices that are ready to pay, as one file that every Swiss bank takes, and as an Excel list.

The bank file is a pain.001.001.09 after the Swiss Payment Standards 2026 (version 2.3). The worker
uploads it in the e-banking and approves it there: the site itself never pays anything.
An invoice that is in a file is no longer ready to pay, so that it cannot be paid twice.
"""

import io
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal
from difflib import SequenceMatcher

import results
from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from words import t

from panky.checks import compact, iban_valid, qr_reference_valid, rf_reference_valid
from panky.decide import Records, uid_key

PAYER = "Elsinore Research AG"
FOLDER = results.ROOT / "logs" / "payments"  # each file as it was made, and what is in it
SCHEMA = "urn:iso:std:iso:20022:tech:xsd:pain.001.001.09"


def is_swiss(iban: str) -> bool:
    return iban[:2] in ("CH", "LI")


def is_qr_iban(iban: str) -> bool:
    """An account that can only be paid to with a QR reference."""
    return is_swiss(iban) and 30000 <= int(iban[4:9]) <= 31999


def account_to_pay_from(text: str) -> str | None:
    iban = compact(text)
    return iban if is_swiss(iban) and iban_valid(iban) and not is_qr_iban(iban) else None


def pay_on(result: dict, today: date) -> date:
    """The due date, or the last working day before it; today if that is over."""
    due = result["extraction"]["due_on"]
    day = max(date.fromisoformat(due), today) if due else today
    while day.weekday() > 4:
        day -= timedelta(1)
    while day < today or day.weekday() > 4:
        day += timedelta(1)
    return day


def by_hand(result: dict) -> str | None:
    """Why the bank would refuse this payment, so that it has to be paid by hand."""
    x = result.get("extraction")
    if not x or not x["total"] or x["total"] <= 0 or not x["currency"]:
        return t("The total is missing.")
    if not x["issuer"]["name"]:
        return t("The vendor’s name is missing.")
    iban, reference = compact(x["payment"]["iban"] or ""), x["payment"]["reference"] or ""
    if not iban:
        return t("The IBAN is missing.")
    if not iban_valid(iban):
        return t("The IBAN is not valid: its check digits are wrong.")
    if is_qr_iban(iban) and not qr_reference_valid(reference):
        return t("The payment reference is missing or not valid.")
    if not is_swiss(iban) and x["currency"] != "EUR":
        return t("Only euros can be sent to this account.")
    return None


def sort_out(ready: list[dict]) -> tuple[list[dict], list[tuple[dict, str]]]:
    """The invoices for the file, and those to pay by hand, each with the reason."""
    chosen, left, seen = [], [], set()
    for result in ready:
        why = by_hand(result)
        if not why:
            x = result["extraction"]
            vendor = uid_key(x["issuer"]["uid"]) if x["issuer"]["uid"] else x["issuer"]["name"]
            keys = {(vendor, x["number"])} if x["number"] else set()
            if x["payment"]["reference"]:
                keys.add((compact(x["payment"]["iban"]), compact(x["payment"]["reference"])))
            if keys & seen:
                why = t("It looks like a copy of another invoice in this file.")
            seen |= keys
        if why:
            left.append((result, why))
        else:
            chosen.append(result)
    return chosen, left


def latin(text: str, length: int) -> str:
    """Only the characters that banks accept."""
    text = text.replace("’", "'").replace("–", "-")
    allowed = [
        c if " " <= c <= "~" or "\xa0" <= c <= "\u017f" else unicodedata.normalize("NFKD", c)[0]
        for c in text
    ]
    text = "".join(c if " " <= c <= "~" or "\xa0" <= c <= "\u017f" else "?" for c in allowed)
    return " ".join(text.split())[:length].strip()


def plain_id(text: str) -> str:
    """References that banks pass on allow few characters."""
    return re.sub(r"[^A-Za-z0-9.+-]+", "-", text).strip("-")[:35] or "NOTPROVIDED"


def add(parent: ET.Element, path: str, text: object = None, **attributes: str) -> ET.Element:
    """Add elements inside each other; the last one gets the text."""
    for tag in path.split("/"):
        parent = ET.SubElement(parent, tag)
    parent.attrib.update(attributes)
    if text is not None:
        parent.text = str(text)
    return parent


def amount(result: dict) -> Decimal:
    return Decimal(str(result["extraction"]["total"])).quantize(Decimal("0.01"))


def payees(chosen: list[dict]) -> dict[str, dict]:
    """Each invoice's vendor, without the typos that are printed on it.

    The right spelling is the one in our records, or the usual one on the invoices with this account.
    A name that is really another one stays as printed: the bank must see who is being paid.
    """
    known = Records.load(results.RECORDS).by_uid if results.RECORDS.exists() else {}
    usual = defaultdict(Counter)
    vendors = {}
    for result in chosen:
        x = result["extraction"]
        vendors[result["id"]] = {"name": x["issuer"]["name"], **x["issuer"]["address"]}
        for part, text in vendors[result["id"]].items():
            usual[compact(x["payment"]["iban"]), part][text] += 1
    for result in chosen:
        x, vendor = result["extraction"], vendors[result["id"]]
        record = known.get(uid_key(x["issuer"]["uid"]), {}) if x["issuer"]["uid"] else {}
        for part in ("name", "street", "city"):
            common = usual[compact(x["payment"]["iban"]), part].most_common(1)[0][0]
            right, printed = record.get(part) or common, vendor[part]
            if right and printed and SequenceMatcher(None, right, printed).ratio() >= 0.8:
                vendor[part] = right
    return vendors


def add_payment(group: ET.Element, result: dict, payee: dict) -> None:
    x = result["extraction"]
    iban, reference = compact(x["payment"]["iban"]), compact(x["payment"]["reference"] or "")
    payment = add(group, "CdtTrfTxInf")
    ids = add(payment, "PmtId")
    add(ids, "InstrId", plain_id(result["id"]))
    add(ids, "EndToEndId", plain_id(x["number"] or ""))
    add(payment, "Amt/InstdAmt", amount(result), Ccy=x["currency"])
    vendor = add(payment, "Cdtr")
    add(vendor, "Nm", latin(payee["name"], 70))
    if payee["city"] and payee["country"]:
        place = add(vendor, "PstlAdr")
        for tag, part, length in (
            ("StrtNm", "street", 70),
            ("BldgNb", "house_number", 16),
            ("PstCd", "zip", 16),
            ("TwnNm", "city", 35),
            ("Ctry", "country", 2),
        ):
            if payee[part]:
                add(place, tag, latin(payee[part], length))
    add(payment, "CdtrAcct/Id/IBAN", iban)
    about = add(payment, "RmtInf")
    if is_qr_iban(iban) or rf_reference_valid(reference):
        found = add(about, "Strd/CdtrRefInf")
        kind = add(found, "Tp")
        if is_qr_iban(iban):
            add(kind, "CdOrPrtry/Prtry", "QRR")
        else:
            add(kind, "CdOrPrtry/Cd", "SCOR")
            add(kind, "Issr", "ISO")
        add(found, "Ref", reference)
    else:
        printed = (x["number"], x["payment"]["reference"])
        add(about, "Ustrd", latin(" ".join(filter(None, printed)) or result["id"], 140))


def bank_file(chosen: list[dict], account: str, name: str, now: datetime) -> bytes:
    """One group of payments for each day, currency and kind (within Switzerland, or SEPA)."""
    groups, vendors = defaultdict(list), payees(chosen)
    for result in chosen:
        x = result["extraction"]
        sepa = not is_swiss(compact(x["payment"]["iban"]))
        groups[pay_on(result, now.date()), x["currency"], sepa].append(result)
    document = ET.Element("Document", xmlns=SCHEMA)
    message = add(document, "CstmrCdtTrfInitn")
    header = add(message, "GrpHdr")
    add(header, "MsgId", name)
    add(header, "CreDtTm", now.isoformat(timespec="seconds"))
    add(header, "NbOfTxs", len(chosen))
    add(header, "CtrlSum", sum(amount(result) for result in chosen))
    sender = add(header, "InitgPty")
    add(sender, "Nm", PAYER)
    contact = add(sender, "CtctDtls")
    for kind, value in (("NAME", "Panky"), ("SPSV", "2.3")):
        other = add(contact, "Othr")
        add(other, "ChanlTp", kind)
        add(other, "Id", value)
    for number, ((day, _, sepa), payments) in enumerate(sorted(groups.items()), 1):
        group = add(message, "PmtInf")
        add(group, "PmtInfId", f"{name}-{number}")
        add(group, "PmtMtd", "TRF")
        add(group, "BtchBookg", "true")
        if sepa:
            add(group, "PmtTpInf/SvcLvl/Cd", "SEPA")
        add(group, "ReqdExctnDt/Dt", day)
        add(group, "Dbtr/Nm", PAYER)
        add(group, "DbtrAcct/Id/IBAN", account)
        bank = add(group, "DbtrAgt/FinInstnId/ClrSysMmbId")
        add(bank, "ClrSysId/Cd", "CHBCC")
        add(bank, "MmbId", int(account[4:9]))
        for result in payments:
            add_payment(group, result, vendors[result["id"]])
    ET.indent(document)
    return ET.tostring(document, encoding="UTF-8", xml_declaration=True)


def excel_list(chosen: list[dict], today: date) -> bytes:
    """The same payments for the accountants. Long numbers stay whole, and no text is a formula."""
    book = Workbook()
    sheet = book.active
    titles = (
        (t("Vendor"), 34),
        (t("Company number"), 20),
        (t("Invoice number"), 18),
        (t("Issued"), 12),
        (t("Due"), 12),
        (t("Pay on"), 12),
        (t("Currency"), 10),
        (t("Without VAT"), 14),
        (t("Total"), 14),
        ("IBAN", 32),
        (t("Reference"), 32),
    )
    sheet.append([title for title, _ in titles])
    for result in chosen:
        x = result["extraction"]
        days = [date.fromisoformat(day) if day else None for day in (x["issued_on"], x["due_on"])]
        row = [x["issuer"]["name"], x["issuer"]["uid"], x["number"], *days, pay_on(result, today)]
        row += [x["currency"], x["subtotal"], x["total"]]
        row += [results.iban_groups(x["payment"]["iban"]), x["payment"]["reference"]]
        sheet.append(row)
        for cell in sheet[sheet.max_row]:
            if isinstance(cell.value, str):
                cell.data_type = "s"
            elif isinstance(cell.value, date):
                cell.number_format = "dd.mm.yyyy"
            elif cell.value is not None:
                cell.number_format = "#,##0.00"
    for place, (_, width) in enumerate(titles, 1):
        sheet.cell(1, place).font = Font(bold=True)
        sheet.column_dimensions[get_column_letter(place)].width = width
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def made() -> list[dict]:
    """The files that were made, newest first: name, at, account, invoices."""
    files = sorted(FOLDER.glob("*.json"), reverse=True)
    return [json.loads(file.read_text(encoding="utf-8")) for file in files]


def make(chosen: list[dict], account: str) -> str:
    """Write a new bank file. Its name is never used again, as banks refuse a name they know."""
    now = datetime.now()
    name = f"PANKY-{now:%Y%m%d-%H%M%S}"
    FOLDER.mkdir(parents=True, exist_ok=True)
    (FOLDER / f"{name}.xml").write_bytes(bank_file(chosen, account, name, now))
    about = {
        "name": name,
        "at": now.isoformat(timespec="seconds"),
        "account": account,
        "invoices": [result["id"] for result in chosen],
        "approved": False,
    }
    (FOLDER / f"{name}.json").write_text(json.dumps(about, indent=1), encoding="utf-8")
    return name


def approve(name: str) -> None:
    """From now on the file can be downloaded for the bank."""
    path = FOLDER / f"{name}.json"
    about = json.loads(path.read_text(encoding="utf-8")) | {"approved": True}
    path.write_text(json.dumps(about, indent=1), encoding="utf-8")


def in_a_file() -> set[str]:
    return {invoice for file in made() for invoice in file["invoices"]}


def take_back(name: str) -> None:
    """Forget a file that was not uploaded: its invoices are ready to pay again."""
    (FOLDER / f"{name}.json").unlink(missing_ok=True)
    (FOLDER / f"{name}.xml").unlink(missing_ok=True)
