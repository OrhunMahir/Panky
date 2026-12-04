"""Pay or not: deterministic checks on what Apertus read, against the company records.

Each rule adds a reason; any reason means not_pay. On the 300 dev invoices with the correct fields
(Fri 4 Dec, FINDINGS.md) every rule has precision 1.0, and together they catch 166 of 174 refusals
while refusing no invoice to pay. At runtime the fields come from a model's reading, so they are
first checked against the OCR text: the printed UID and IBAN win over the model's copy, a total the
page does not print counts as missing, and a VAT amount taken for the net amount is corrected.
"""

import re
import sqlite3
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field
from itertools import combinations
from pathlib import Path

from evaluation.ocr_bench import passes
from utils.models import InvoiceExtraction

from .checks import find_ibans, find_uids, format_uid, iban_valid, uid_valid

CUSTOMER_UID = "030006295"  # Elsinore Research AG prints its own UID; it is never the vendor's
VAT_BAND = 1.0811  # a total above net x 1.0811 exceeds the highest Swiss VAT rate (8.1%)
VAT_RATES = (0.081, 0.026, 0.038)
# Every true invoice number on dev has one of these shapes (296/296). A reading without one is another
# number (customer, delivery note, amount): it is not written, but never refuses an invoice on its own.
INVOICE_NUMBER = re.compile(r"\d{4}/\d{4}|\d{4}-\d{4}|\d{5}")
# not glued to a letter (C74556 or K-66285 is a customer code), not the whole part of an amount (15314.53)
NUMBER_ON_PAGE = re.compile(r"(?<![\w/-])(\d{4}/\d{4}|\d{4}-\d{4}|\d{5})(?![\d/-]|[.,]\d)")
INVOICE_LABEL = re.compile(
    r"rechnung(?:snummer|s-nr\.?|\s*nr\.?|\s*n[or°]\.?)?|\bre\.?-?nr\.?|\bfaktura(?:-?nr\.?)?(?![a-z])|\bbeleg-?nr\.?"
    r"|facture(?:\s*n[o°]\.?)?|n[o°]\.?\s*(?:de\s*)?facture"
    r"|fattura(?:\s*n[or°]?\.?)?|numero\s*(?:di\s*)?fattura|invoice(?:\s*(?:no\.?|number|nr\.?|#))?|tax invoice",
    re.IGNORECASE,
)
# An amount as invoices print it: 5'549.74, 5 549.74, 5.549,74, Fr.14'906.99, 1'875.- (not dates, not rates)
PRINTED_AMOUNT = re.compile(
    r"(?:(?<=[a-z]\.)|(?<![\w.,'’′*]))(\d{1,3}(?:(?:['’′]|\s(?=\d{3}(?!\d))|,(?=\d{3}(?!\d))|\.(?=\d{3}(?!\d)))\d{3})*|\d+)"
    r"(?:[.,](\d{2})(?![\d])(?![.,]\d)|\.[-–])(?!\s?%)"
)
ANY_AMOUNT = re.compile(PRINTED_AMOUNT.pattern.removesuffix(r"(?!\s?%)"))
RATE = re.compile(r"(?<![\d.,])(\d{1,2}(?:[.,]\d{1,2})?) ?%")
SWISS_RATE = re.compile(r"(?<![\d.,])(8[.,]10?|2[.,]60?|3[.,]80?|7[.,]70?|2[.,]50?|3[.,]70?) ?%")
VAT_WORD = re.compile(r"mwst|mehrwertsteuer|\btva\b|\biva\b|\bvat\b|\bust\b|imposta|taxe")


def compact(s: str | None) -> str:
    return re.sub(r"\s+", "", s or "").upper()


def uid_key(s: str | None) -> str:
    """The 9 digits of a Swiss UID in any format ('CHE-123.456.789 MWST'); '' without them."""
    digits = re.sub(r"\D", "", s or "")
    return digits[-9:] if len(digits) >= 9 else ""


def number_key(s: str | None) -> str:
    return re.sub(r"\s+", "", s or "").casefold()


def fold(name: str | None) -> str:
    """A name without accents, case or punctuation, to compare names."""
    plain = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^0-9a-z]+", " ", plain.casefold()).strip()


def amounts(text: str, before_percent: bool = False) -> list[float]:
    """The amounts printed in the text; before_percent also keeps one the OCR put before a '%'."""
    pattern = ANY_AMOUNT if before_percent else PRINTED_AMOUNT
    return [float(re.sub(r"\D", "", m[1]) + "." + (m[2] or "00")) for m in pattern.finditer(text)]


def page_view(text: str) -> str:
    """The OCR text lowercased, without accents and runs of spaces: what the page checks read."""
    plain = unicodedata.normalize("NFKD", text)
    return re.sub(r"[ \t]+", " ", "".join(c for c in plain if not unicodedata.combining(c)).lower())


def line_item(found: list[float]) -> bool:
    """A row where quantity x unit price = line total is a line item, even when its text says VAT
    (a tax advisor's 'quarterly VAT return 1.00 flat 290.00 8.1 % 290.-')."""
    return any(
        abs(found[i] * found[j] - found[k]) <= 0.011
        for i in range(len(found))
        for j in range(len(found))
        for k in range(len(found))
        if len({i, j, k}) == 3
    )


def vat_lines(page: str) -> tuple[list[str], list[tuple[float, float]], list[list[float]]]:
    """The VAT lines, the (base, rate) pairs printed on them, and per line its small amounts (VAT
    candidates: the OCR may merge a rounding or shipping cell onto the row), the VAT amount last."""
    lines = [line for line in page.split("\n") if VAT_WORD.search(line) and "%" in line]
    pairs, printed_vats = [], []
    for line in lines:
        rates, found = [float(r.replace(",", ".")) for r in RATE.findall(line)], amounts(line)
        if len(rates) != 1 or rates[0] == 0 or not found or line_item(found):
            continue
        pairs += [(base, rates[0]) for base in found]
        small = [a for a in found if 0 < a <= 0.1 * max(found)]
        if len(found) >= 2 and small and not re.search(r"total|endbetrag|gesamt", line):
            printed_vats.append(small)
    return lines, pairs, printed_vats


def printed_vat_wrong(subtotal: float | None, total: float | None, text: str) -> bool:
    """The VAT lines on the page do not add up. Dev, correct fields: 17 of 174 refusals, 0 of 126 to pay.

    A VAT line none of whose small amounts is a base x rate printed on the VAT lines, or net + VAT !=
    total. The second check runs only when the net and the total are both printed, so an amount the
    page does not print cannot fire it; a printed but wrong net (one rate's base) is let through below.
    """
    page = page_view(text)
    lines, pairs, printed_vats = vat_lines(page)
    explained = {round(base * rate / 100, 2) for base, rate in pairs}
    if any(all(abs(v - e) > 0.02 for v in small for e in explained) for small in printed_vats):
        return True
    on_page = amounts(page)
    if not all(
        v is not None and any(abs(a - v) <= 0.005 for a in on_page) for v in (subtotal, total)
    ):
        return False
    vat = round(total - subtotal, 2)
    if abs(vat) < 0.005:  # nothing added: wrong when the page prints a Swiss VAT rate
        return bool(SWISS_RATE.search(page))
    if any(abs(a - vat) <= 0.011 for a in amounts(page, before_percent=True)):
        return False
    bases, computed = [], 0.0
    for line in lines:
        rates, found = RATE.findall(line), amounts(line)
        if len(rates) == 1 and found:
            bases.append(max(found))
            computed += round(max(found) * float(rates[0].replace(",", ".")) / 100, 2)
    if abs(computed - vat) <= 0.05:
        return False
    # mixed rates, the model took one rate's base for the net: the lines themselves add up to the total
    one_base = any(abs(subtotal - b) <= 0.005 for b in bases)
    if len(bases) >= 2 and one_base and abs(sum(bases) + computed - total) <= 0.05:
        return False
    candidates = sorted({a for line in lines for a in amounts(line)})
    if len(candidates) > 60:  # combinations grow as n**3; a page this long is not a VAT summary
        return False
    return not any(abs(sum(c) - vat) <= 0.011 for k in (2, 3) for c in combinations(candidates, k))


def printed_invoice_numbers(text: str) -> set[str]:
    """Numbers with an invoice number's shape printed right after an invoice-number label, or, when
    the label's line has none, in the label's column of the next line (a title or header line, then
    its values; columns are runs of 2+ spaces)."""
    found = set()
    lines = text.splitlines()
    for at, line in enumerate(lines):
        for label in INVOICE_LABEL.finditer(line):
            if number := NUMBER_ON_PAGE.search(line[label.end() : label.end() + 40]):
                found.add(number.group(1))
            elif at + 1 < len(lines):
                column = (
                    len(re.split(r"\s{2,}", line[: label.start()].strip()))
                    if line[: label.start()].strip()
                    else 0
                )
                cells = re.split(r"\s{2,}", lines[at + 1].strip())
                if column < len(cells) and (
                    number := NUMBER_ON_PAGE.fullmatch(cells[column].strip())
                ):
                    found.add(number.group(1))
    return found


def invoice_number(number: str | None, text: str = "") -> str | None:
    """The invoice number, checked. A reading with an invoice number's shape is kept. Otherwise the
    model took another number (customer, delivery note, an amount, 4 of 5 dev false pays): take the
    one number printed at an invoice-number label, else a 4/4 or 4-4 shape inside the reading, else
    none when the page labels no invoice number."""
    number = (number or "").strip()
    if INVOICE_NUMBER.fullmatch(number):
        return number
    labelled = printed_invoice_numbers(text) if text else set()
    if len(labelled) == 1:
        return labelled.pop()
    if inside := re.search(r"(?<!\d)\d{4}[/-]\d{4}(?!\d)", number):
        return inside.group()
    if text and not labelled:
        return None
    return number or None


def printed_uids(text: str) -> set[str]:
    """The 9 digits of each UID the page prints, the customer's own left out (panky.checks)."""
    return {uid_key(f.value) for f in find_uids(text, exclude=frozenset({CUSTOMER_UID}))}


def printed_ibans(text: str) -> set[str]:
    """Each IBAN the page prints, look-alike letters read as digits where that makes it valid."""
    return {f.value for f in find_ibans(text)}


@dataclass(frozen=True)
class Checked:
    """The fields the rules use, after checking the model's reading against the printed page."""

    uid: str  # 9 digits, or '' when none is given
    iban: str  # compact, or '' when none is given
    total: float | None  # None when missing, or when the page does not print it
    subtotal: float | None
    number: str | None = None  # checked by invoice_number()
    # The two below serve the decision only. They are never written into the answer and never proposed
    # to Apertus (extract.page_proposals reads subtotal and total), so the readings and the answer
    # cache stay as they are.
    rows_net: float | None = (
        None  # the net the page's own VAT rows give, when it is not the subtotal
    )
    net_as_total: bool = (
        False  # the total line is not printed and the model read the net as the total
    )


def net_amount(subtotal: float | None, total: float | None) -> float | None:
    """The net amount, corrected when the model took the VAT amount for it (3/126 dev invoices to pay)."""
    if subtotal is not None and total and subtotal < total:
        for rate in VAT_RATES:
            if abs(subtotal - total * rate / (1 + rate)) <= 0.02:
                return round(total - subtotal, 2)
    return subtotal


def checked(x: InvoiceExtraction, text: str = "") -> Checked:
    """The model's reading, checked against the OCR text when there is one."""
    uid, iban = uid_key(x.issuer.uid), compact(x.payment.iban)
    subtotal = net_amount(x.subtotal, x.total)
    number = invoice_number(x.number, text)
    if not text:
        return Checked(uid, iban, x.total, subtotal, number)
    uids = printed_uids(text)
    if len(uids) == 1:
        uid = next(iter(uids))
    elif not uids and not (uid and uid_valid(format_uid(uid))):
        # invented, e.g. the format example CHE-123.456.789 (13 of 14 dev UID errors); a valid UID
        # the OCR did not find is kept, since the OCR can miss a part of a page
        uid = ""
    ibans = printed_ibans(text)
    if iban not in ibans:
        valid = {i for i in ibans if iban_valid(i)}
        if not iban_valid(iban) and len(valid) == 1:
            iban = next(iter(valid))  # the model misread it; the page has it right
        elif not iban and len(ibans) == 1:
            iban = next(iter(ibans))  # the model missed it; keep the printed one, valid or not
        elif not ibans and not iban_valid(iban):
            iban = ""  # an invented or partial IBAN, and the page prints none (6 of 7 dev)
    page = page_view(text)
    printed = amounts(page, before_percent=True)
    # an invented total: 12 of 14 dev invoices that print none got one; 126 of 126 to pay print theirs
    total = x.total
    if total is not None and not passes("total", total, text):
        near = {
            a for a in printed if abs(a - total) <= 0.05
        }  # a dropped digit: 13123.3 for 13123.34
        total = near.pop() if len(near) == 1 else None
    if subtotal is not None and total is not None and abs(total - subtotal) < 0.005:
        # the model may have copied the total into the net: take the one printed amount that a VAT
        # amount printed at the end of a VAT line completes to the total
        vats = [small[-1] for small in vat_lines(page)[2]]
        nets = {a for a in printed if a < total and any(abs(total - a - v) <= 0.011 for v in vats)}
        subtotal = nets.pop() if len(nets) == 1 else subtotal
    rows_net = None
    if total is not None:
        if subtotal is not None and abs(total - subtotal) < 0.005:
            # still the total: no VAT line the checks recognise (a "Tax" label, a summary row merged
            # with the total). The one printed amount whose printed VAT, at a Swiss rate printed on
            # the page, completes the total
            rates = {float(r.replace(",", ".")) for r in SWISS_RATE.findall(page)}
            nets = {
                a
                for a in printed
                if 0 < a < total
                and any(abs(p - (total - a)) <= 0.011 for p in printed)
                and any(abs(a * r / 100 - (total - a)) <= 0.02 for r in rates)
            }
            rows_net = nets.pop() if len(nets) == 1 else None
        if (mixed := net_over_rates(total, page, printed)) is not None:
            rows_net = mixed
    net_as_total = total is not None and net_read_as_total(total, page, printed)
    return Checked(uid, iban, total, subtotal, number, rows_net, net_as_total)


def rate_rows(page: str, printed: list[float]) -> tuple[float, float, int] | None:
    """(sum of bases, sum of VAT, rates with a row): for each Swiss rate on the page, the one printed
    base whose printed VAT is that rate of it. None when a rate has more than one such pair."""
    bases, vat, found = 0.0, 0.0, 0
    for rate in {float(r.replace(",", ".")) for r in SWISS_RATE.findall(page)}:
        rows = {
            (a, v)
            for a in printed
            for v in printed
            if 0 < v < a and abs(a * rate / 100 - v) <= 0.011
        }
        if len(rows) > 1:
            return None  # ambiguous: leave the reading alone
        for a, v in rows:
            bases, vat, found = bases + a, vat + v, found + 1
    return bases, vat, found


def net_read_as_total(total: float, page: str, printed: list[float]) -> bool:
    """The reading is the net, not the total: the rate rows' bases add up to the reading, and the
    reading plus their VAT is printed nowhere. A good invoice prints its total, which is the bases
    plus VAT, so this never fires on it."""
    if (rows := rate_rows(page, printed)) is None:
        return False
    bases, vat, _ = rows
    return (
        vat > 0.02
        and abs(bases - total) <= 0.02
        and not any(abs(a - total - vat) <= 0.05 for a in printed)
    )


def net_over_rates(total: float, page: str, printed: list[float]) -> float | None:
    """The net of an invoice with two or more VAT rates: the rate rows' bases, when bases plus VAT
    make the total and their sum is printed. The model tends to read one rate's base as the net."""
    if (rows := rate_rows(page, printed)) is None:
        return None
    bases, vat, found = rows
    if found < 2 or abs(bases + vat - total) > 0.02:
        return None
    return next((a for a in printed if abs(a - bases) <= 0.011), None)


@dataclass
class Records:
    vendors: list[dict]
    blacklist: list[dict]
    paid: set[tuple[int, str]]
    by_uid: dict = field(default_factory=dict)
    by_iban: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.by_uid = {uid_key(v["uid"]): v for v in self.vendors}
        self.by_iban = {compact(v["iban"]): v for v in self.vendors if v["iban"]}
        self.black_uids = {uid_key(b["uid"]) for b in self.blacklist} - {""}
        self.black_ibans = {compact(b["iban"]) for b in self.blacklist} - {""}
        self.black_names = {fold(b["name"]) for b in self.blacklist} - {""}

    @classmethod
    def load(cls, path: Path) -> "Records":
        con = sqlite3.connect(path)
        con.row_factory = sqlite3.Row
        vendors = [dict(r) for r in con.execute("select * from vendors")]
        blacklist = [dict(r) for r in con.execute("select * from blacklist")]
        paid = {
            (r["vendor_key"], number_key(r["invoice_number"]))
            for r in con.execute("select * from paid_invoices")
        }
        return cls(vendors, blacklist, paid)


def _reasons(x: InvoiceExtraction, ident: Checked, rec: Records, text: str = "") -> list[str]:
    reasons = []
    if (
        ident.uid in rec.black_uids
        or ident.iban in rec.black_ibans
        or fold(x.issuer.name) in rec.black_names
    ):
        reasons.append("blacklist")
    vendor = rec.by_uid.get(ident.uid)
    if not ident.uid:
        reasons.append("missing:uid")
    elif vendor is None:
        reasons.append("unknown_vendor")
    for name, value in (("iban", ident.iban), ("number", ident.number), ("total", ident.total)):
        if not value and value != 0:
            reasons.append(f"missing:{name}")
    if ident.iban and not iban_valid(ident.iban):
        reasons.append("iban_checksum")
    if vendor:
        if vendor["iban"] and ident.iban and compact(vendor["iban"]) != ident.iban:
            reasons.append("iban_differs_from_records")
        if ident.number and (vendor["vendor_key"], number_key(ident.number)) in rec.paid:
            reasons.append("already_paid")
    net = ident.subtotal if ident.rows_net is None else ident.rows_net
    total = ident.total
    in_band = net is None or total is None or net - 0.005 <= total <= net * VAT_BAND + 0.01
    if not in_band:
        reasons.append("vat_implausible")
    elif text and printed_vat_wrong(net, total, text):
        reasons.append("vat_implausible:printed_vat")
    elif ident.net_as_total:
        reasons.append("vat_implausible:net_as_total")
    return reasons


def decide(x: InvoiceExtraction, rec: Records, text: str = "") -> tuple[str, list[str]]:
    """Return ('pay' | 'not_pay', reasons) for one invoice. Any reason means not_pay."""
    reasons = _reasons(x, checked(x, text), rec, text)
    return ("not_pay" if reasons else "pay"), reasons


def decide_all(
    items: Sequence[tuple[InvoiceExtraction | None, str]], rec: Records
) -> list[tuple[str, list[str]]]:
    """Decide a batch of (extraction or None, OCR text); an invoice that could not be read is refused."""
    identities = [checked(x, text) if x else None for x, text in items]
    return [
        ("not_pay", ["unreadable"])
        if x is None or ident is None
        else (("not_pay" if (r := _reasons(x, ident, rec, text)) else "pay"), r)
        for (x, text), ident in zip(items, identities, strict=True)
    ]


def corrected(
    x: InvoiceExtraction, text: str, keep: frozenset[str] = frozenset()
) -> InvoiceExtraction:
    """The extraction with the checked UID, IBAN, net amount and total written in (scored fields).

    `keep` names the fields (uid, iban, number, subtotal, total) where the model saw the checked value
    next to its own reading and kept its own (extract.confirm_with_page): there a printed value is
    not written over the reading. A reading the page does not support is still removed.
    """
    c = checked(x, text)
    uid = format_uid(c.uid) if c.uid else (None if text else x.issuer.uid)
    iban = c.iban or (None if text else x.payment.iban)
    total = c.total if text else x.total
    return x.model_copy(
        update={
            "issuer": x.issuer.model_copy(
                update={"uid": x.issuer.uid if uid and "uid" in keep else uid}
            ),
            "payment": x.payment.model_copy(
                update={"iban": x.payment.iban if iban and "iban" in keep else iban}
            ),
            # a kept reading without an invoice number's shape is another number (a customer code)
            "number": x.number
            if c.number and "number" in keep and INVOICE_NUMBER.fullmatch((x.number or "").strip())
            else c.number,
            "subtotal": x.subtotal if c.subtotal is not None and "subtotal" in keep else c.subtotal,
            "total": x.total if total is not None and "total" in keep else total,
        }
    )
