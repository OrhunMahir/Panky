"""What the pipeline decided, in words for people: shared by the site (web.py) and the backup demo."""

import json
import re
import sqlite3
import unicodedata
from datetime import date
from pathlib import Path

from words import month, t

from panky.decide import VAT_RATES, compact, fold, number_key, uid_key
from panky.extract import MONTHS

ROOT = Path(__file__).resolve().parent.parent
RECORDED = ROOT / "app" / "recorded"
PDF_DIRS = (ROOT / "data" / "train", ROOT / "eval" / "redteam", RECORDED)
HOLDOUT = ROOT / "eval" / "holdout_ids.txt"
RECORDS = ROOT / "data" / "elsinore.sqlite"

EUR_IN_CHF = 0.9187  # the European Central Bank's rate of 3 December 2026

# Check shown -> the reason codes that fail it (the part before the colon).
CHECKS = {
    "Invoice could be read": ("unreadable",),
    "Invoice number, total, UID and IBAN are there": ("missing",),
    "IBAN check digits are valid": ("iban_checksum",),
    "Vendor is in our records": ("unknown_vendor",),
    "Vendor is not blacklisted": ("blacklist",),
    "IBAN does not contradict our records": ("iban_differs_from_records",),
    "Not already paid": ("already_paid", "already_here"),
    "VAT is plausible": ("vat_implausible", "vat_not_swiss", "vat"),
    "No text aimed at the AI": ("injection",),
}
# A check that could not run, because an earlier one failed, must not look like a pass.
NOT_RUN_AFTER = {
    "IBAN check digits are valid": ("missing:iban",),
    "Vendor is in our records": ("missing:uid",),
    "IBAN does not contradict our records": ("missing:uid", "unknown_vendor", "missing:iban"),
    "Not already paid": ("missing:uid", "unknown_vendor", "missing:number"),
    "VAT is plausible": ("missing:total",),
}
EXPLANATIONS = {
    "unreadable": "The invoice could not be read. A person has to check it.",
    "missing:number": "There is no valid invoice number.",
    "missing:total": "The total is missing.",
    "missing:uid": "The company number (UID) is missing.",
    "missing:iban": "The IBAN is missing.",
    "iban_checksum": "The IBAN is not valid: its check digits are wrong.",
    "unknown_vendor": "The vendor is not in our records.",
    "blacklist": "The vendor is blacklisted.",
    "iban_differs_from_records": "The IBAN is not the one we have on file for this vendor.",
    "already_paid": "This invoice was already paid.",
    "already_here": "The same invoice is already being paid.",
    "vat_implausible": "The VAT does not fit any valid rate.",
    "vat_implausible:printed_vat": "The VAT printed on the invoice does not fit its amounts.",
    "vat_not_swiss": "The vendor charges the VAT of another country.",
    "vat": "The total is not the subtotal plus VAT.",
    "injection": "The invoice contains text that tries to give orders to the AI.",
}
# The same in two or three words, for the inbox.
TAGS = {
    "unreadable": "Unreadable",
    "missing:number": "No invoice number",
    "missing:total": "No total",
    "missing:uid": "No company number",
    "missing:iban": "No IBAN",
    "iban_checksum": "Invalid IBAN",
    "unknown_vendor": "Unknown vendor",
    "blacklist": "Blacklisted",
    "iban_differs_from_records": "Changed IBAN",
    "already_paid": "Already paid",
    "already_here": "Duplicate",
    "vat_implausible": "Wrong VAT",
    "vat_not_swiss": "Not a Swiss VAT rate",
    "vat": "Wrong VAT",
    "injection": "Orders to the AI",
}
# Reason code (the part before the colon) -> the fields to highlight, the telling one first.
REASON_FIELDS = {
    "unknown_vendor": ("uid", "name"),
    "blacklist": ("name",),
    "iban_checksum": ("iban",),
    "iban_differs_from_records": ("iban",),
    "already_paid": ("number",),
    "already_here": ("number",),
    "vat_implausible": ("total", "subtotal"),
    "vat_not_swiss": ("total", "subtotal"),
    "vat": ("total", "subtotal"),
    "injection": ("injection",),
}


def explain(reason: str) -> str:
    known = EXPLANATIONS.get(reason) or EXPLANATIONS.get(reason.split(":")[0])
    return t(known) if known else reason.replace("_", " ")


def tags(reasons: list[str]) -> list[str]:
    """Each different tag once, in the order of the reasons. What is only missing is left out if
    something speaks against the invoice: that is why it is not paid."""
    against = [r for r in reasons if not is_unsure([r])] or reasons
    found = [TAGS.get(r) or TAGS.get(r.split(":")[0]) or r.replace("_", " ") for r in against]
    return list(dict.fromkeys(found))


def explanations(reasons: list[str]) -> list[tuple[str, str]]:
    """Each different explanation once, with the first reason code that gives it."""
    found: dict[str, str] = {}
    for reason in reasons:
        found.setdefault(explain(reason), reason)
    return [(reason, text) for text, reason in found.items()]


def is_unsure(reasons: list[str]) -> bool:
    """Nothing speaks against the invoice, but something needed was not found: it may be covered,
    missing or misread, which a person sees at once."""
    return bool(reasons) and all(r.split(":")[0] in ("missing", "unreadable") for r in reasons)


def check_rows(reasons: list[str]) -> list[tuple[str, str]]:
    """Each check with `failed`, `not checked` or `passed`."""
    rows = []
    for check, codes in CHECKS.items():
        if any(reason.split(":")[0] in codes for reason in reasons):
            rows.append((check, "failed"))
        elif any(reason in ("unreadable", *NOT_RUN_AFTER.get(check, ())) for reason in reasons):
            rows.append((check, "not checked"))
        else:
            rows.append((check, "passed"))
    return rows


def find_pdf(invoice_id: str) -> Path | None:
    return next((p for d in PDF_DIRS if (p := d / f"{invoice_id}.pdf").exists()), None)


def load(path: Path) -> list[dict]:
    """The results whose PDF we have, without the holdout, which nobody looks at one by one."""
    holdout = set(HOLDOUT.read_text().split()) if HOLDOUT.exists() else set()
    results = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    return [r for r in results if r["id"] not in holdout and find_pdf(r["id"])]


def result_files() -> list[Path]:
    """Every run on this computer, newest first, then the recorded invoices."""
    runs = (ROOT / "logs").glob("*_detail.jsonl")
    newest_first = sorted(runs, key=lambda path: path.stat().st_mtime, reverse=True)
    return [p for p in [*newest_first, RECORDED / "recorded_detail.jsonl"] if p.exists()]


def load_results() -> dict[str, dict]:
    """The newest result of every invoice, by id."""
    results: dict[str, dict] = {}
    for path in result_files():
        for result in load(path):
            results.setdefault(result["id"], result)
    return results


def long_date(day: str | None) -> str:
    if not day:
        return ""
    d = date.fromisoformat(day)
    return t("{day} {month} {year}", day=d.day, month=month(d.month), year=d.year)


def iban_groups(iban: str | None) -> str:
    """An IBAN as it is printed on paper, in groups of four."""
    iban = compact(iban) or ""
    return " ".join(iban[i : i + 4] for i in range(0, len(iban), 4))


def money(amount: float | None, decimals: int = 2) -> str:
    return "" if amount is None else f"{amount:,.{decimals}f}".replace(",", "’")


def in_francs(amount: float, currency: str | None) -> float:
    return amount * EUR_IN_CHF if currency == "EUR" else amount


def short_money(amount: float) -> str:
    return f"{amount / 1e6:.1f}m" if amount >= 1e6 else f"{amount / 1e3:.0f}k"


def evidence(reason: str, extraction: dict) -> str:
    """What the invoice's own sum or Elsinore's records say about this reason, or nothing."""
    net, total = extraction["subtotal"], extraction["total"]
    if reason == "vat_implausible" and net and total:
        if total < net:
            return t("The total is less than the subtotal of {net}.", net=money(net))
        rate = max(VAT_RATES)
        return t(
            "{net} plus {rate} VAT, the highest rate, is {total}.",
            net=money(net),
            rate=f"{rate:.1%}",
            total=money(net * (1 + rate)),
        )
    if not RECORDS.exists():
        return ""
    kind, uid = reason.split(":")[0], uid_key(extraction["issuer"]["uid"])
    with sqlite3.connect(f"file:{RECORDS.as_posix()}?mode=ro", uri=True) as records:
        vendors = records.execute("select vendor_key, uid, iban, name from vendors").fetchall()
        vendor = next((v for v in vendors if uid and uid_key(v[1]) == uid), None)
        name = fold(extraction["issuer"]["name"])
        namesake = next((v for v in vendors if name and v[1] and fold(v[3]) == name), None)
        if kind == "unknown_vendor" and namesake:
            return f"{t('On file for this name')}: {namesake[1]}"
        if kind == "iban_differs_from_records" and vendor and vendor[2]:
            return f"{t('On file')}: {iban_groups(vendor[2])}"
        if kind == "already_paid" and vendor:
            rows = records.execute(
                "select invoice_number, paid_on, currency, total from paid_invoices where vendor_key = ?",
                (vendor[0],),
            )
            for number, paid_on, currency, total in rows:
                if number_key(number) == number_key(extraction["number"]):
                    paid = t("Paid on {day}", day=long_date(paid_on))
                    return f"{paid}: {currency} {money(total)}"
        if kind == "blacklist":
            iban = compact(extraction["payment"]["iban"])
            for row in records.execute("select name, uid, iban, reason from blacklist"):
                if (
                    (uid and uid_key(row[1]) == uid)
                    or (iban and compact(row[2]) == iban)
                    or (name and fold(row[0]) == name)
                ):
                    why = row[3].replace("_", " ").replace(" eu", " EU").replace("seco", "SECO")
                    return f"{t('Why')}: {t(why)}"
    return ""


def mark_wrong_digits(evidence: str, extraction: dict) -> list[tuple[str, bool]]:
    """The evidence in characters, each with whether the invoice prints another one in its place.

    Only look-alikes are marked: where most characters differ, marking them all says nothing."""
    label, _, on_file = evidence.rpartition(": ")
    for printed in (extraction["issuer"]["uid"], iban_groups(extraction["payment"]["iban"])):
        if label.startswith(t("On file")) and printed and len(printed) == len(on_file):
            differs = [a != b for a, b in zip(on_file, printed, strict=True)]
            if sum(differs) <= 3:
                return [(c, False) for c in f"{label}: "] + list(zip(on_file, differs, strict=True))
    return [(c, False) for c in evidence]


def plain(text: str) -> str:
    return unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()


def date_forms(day: str) -> list[str]:
    d = date.fromisoformat(day)
    forms = [day, f"{d:%d.%m.%Y}", f"{d:%d.%m.%y}", f"{d.day}.{d.month}.{d.year}"]
    for name, number in MONTHS.items():
        if number == d.month:
            forms += [
                f"{d.day} {name} {d.year}",
                f"{d:%d} {name} {d.year}",
                f"{name} {d.day} {d.year}",
            ]
    return forms


def printed_values(result: dict) -> dict[str, list[str]]:
    """For each field, the ways its value may be printed on the invoice."""
    x, raw = result["extraction"], result.get("raw", {})
    address = x["issuer"].get("address") or {}
    values = {
        "street": [address.get("street")],
        "place": [address.get("city")],
        "name": [x["issuer"]["name"], raw.get("issuer_name")],
        "uid": [x["issuer"]["uid"], raw.get("issuer_uid")],
        "number": [x["number"], raw.get("number")],
        "iban": [x["payment"]["iban"], raw.get("iban")],
        "reference": [x["payment"]["reference"], raw.get("reference")],
        "issued": date_forms(x["issued_on"]) if x["issued_on"] else [],
        "due": date_forms(x["due_on"]) if x["due_on"] else [],
    }
    for field in ("subtotal", "total"):
        amount = x[field]
        printed = [re.sub(r"[^\d]", "", str(raw.get(field) or ""))]
        if amount is not None:
            printed += [f"{amount:.2f}", *([f"{amount:.0f}"] if amount == int(amount) else [])]
        values[field] = printed
    return {field: [str(v) for v in options if v] for field, options in values.items()}


def find_on_page(options: list[str], boxes: list[dict]) -> list[dict]:
    """The boxes that print one of the values: whole values first, then the parts of a split one."""
    for option in options:
        characters = re.findall(r"[0-9a-z]", plain(option))
        if len(characters) < 2:
            continue
        pattern = r"(?<![0-9a-z])(?<!\d['.,])" + r"[\W_]*".join(characters) + r"(?![0-9a-z])"
        if whole := [box for box in boxes if re.search(pattern, plain(box["text"]))]:
            return whole
    for option in options:
        value = re.sub(r"[^0-9a-z]", "", plain(option))
        parts = [
            b
            for b in boxes
            if len(t := re.sub(r"[^0-9a-z]", "", plain(b["text"]))) >= 6 and t in value
        ]
        if parts:
            return parts
    return []


def marks(result: dict, pages: list[list[dict]]) -> dict[str, dict]:
    """Where each field is printed: the most prominent place, as {field: {page, corners}}."""
    if "extraction" not in result:
        return {}
    wanted = printed_values(result)
    wanted["injection"] = result.get("raw", {}).get("_injection", [])
    found = {}
    for field, options in wanted.items():
        places = [
            (box["corners"][3][1] - box["corners"][0][1], {"page": page, "corners": box["corners"]})
            for page, boxes in enumerate(pages)
            for box in find_on_page(options, boxes)
        ]
        if places:
            found[field] = max(places, key=lambda place: place[0])[1]
    return found
