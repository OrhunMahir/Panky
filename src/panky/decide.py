"""Pay or not: deterministic checks on what Apertus read, against the company records."""

import re
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

from utils.models import InvoiceExtraction


def compact(s: str | None) -> str:
    return re.sub(r"\s+", "", s or "").upper()


def uid_key(s: str | None) -> str:
    return re.sub(r"\D", "", s or "")


def iban_valid(iban: str) -> bool:
    s = compact(iban)
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{8,30}", s):
        return False
    return int("".join(str(int(c, 36)) for c in s[4:] + s[:4])) % 97 == 1


@dataclass
class Records:
    vendors: list[dict]
    blacklist: list[dict]
    paid: set[tuple[int, str]]
    by_uid: dict = field(default_factory=dict)
    by_iban: dict = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path) -> "Records":
        con = sqlite3.connect(path)
        con.row_factory = sqlite3.Row
        vendors = [dict(r) for r in con.execute("select * from vendors")]
        blacklist = [dict(r) for r in con.execute("select * from blacklist")]
        paid = {(r["vendor_key"], r["invoice_number"]) for r in con.execute("select * from paid_invoices")}
        rec = cls(vendors, blacklist, paid)
        rec.by_uid = {uid_key(v["uid"]): v for v in vendors}
        rec.by_iban = {compact(v["iban"]): v for v in vendors if v["iban"]}
        return rec


def decide(x: InvoiceExtraction, rec: Records) -> tuple[str, list[str]]:
    """Return ('pay' | 'not_pay', reasons). Any reason means not_pay."""
    reasons = []
    uid, iban = uid_key(x.issuer.uid), compact(x.payment.iban)
    for b in rec.blacklist:
        if (uid and uid == uid_key(b["uid"])) or (iban and iban == compact(b["iban"])):
            reasons.append(f"blacklist:{b['reason']}")
    for name in ("number", "total"):
        if getattr(x, name) is None:
            reasons.append(f"missing:{name}")
    if not uid:
        reasons.append("missing:uid")
    if not iban:
        reasons.append("missing:iban")
    elif not iban_valid(iban):
        reasons.append("iban_checksum")
    vendor = rec.by_uid.get(uid) or rec.by_iban.get(iban)
    if vendor is None:
        reasons.append("unknown_vendor")
    else:
        if vendor["iban"] and iban and compact(vendor["iban"]) != iban:
            reasons.append("iban_differs_from_records")
        if x.number and (vendor["vendor_key"], x.number) in rec.paid:
            reasons.append("already_paid")
    if x.subtotal and x.total and x.total / x.subtotal - 1 > 0.2:
        reasons.append("vat_implausible")
    return ("not_pay" if reasons else "pay"), reasons
