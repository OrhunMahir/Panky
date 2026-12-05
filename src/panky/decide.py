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
from datetime import date
from functools import lru_cache
from itertools import combinations
from pathlib import Path

from evaluation.ocr_bench import passes
from utils.models import InvoiceExtraction

from .checks import find_ibans, find_uids, format_uid, iban_valid, uid_valid

CUSTOMER_UID = "030006295"  # Elsinore Research AG prints its own UID; it is never the vendor's
VAT_BAND = 1.0811  # a total above net x 1.0811 exceeds the highest Swiss VAT rate (8.1%)
VAT_RATES = (0.081, 0.026, 0.038)
# Every true invoice number on dev has one of these shapes (296/296). A reading without one is another
# number (customer, delivery note, amount) and is not written. If the page offers no shaped invoice number
# in its place, the number counts as missing, and that refuses the invoice (missing:number).
INVOICE_NUMBER = re.compile(r"\d{4}/\d{4}|\d{4}-\d{4}|\d{5}")
# not glued to a letter (C74556 or K-66285 is a customer code), not the whole part of an amount (15314.53)
NUMBER_ON_PAGE = re.compile(r"(?<![\w/-])(\d{4}/\d{4}|\d{4}-\d{4}|\d{5})(?![\d/-]|[.,]\d)")
INVOICE_LABEL = re.compile(
    r"rechnung(?:snummer|s-nr\.?|\s*nr\.?|\s*n[or°]\.?)?|\bre\.?-?nr\.?|\bfaktura(?:-?nr\.?)?(?![a-z])|\bbeleg-?nr\.?"
    r"|facture(?:\s*n[o°]\.?)?|n[o°]\.?\s*(?:de\s*)?facture"
    r"|fattura(?:\s*n[or°]?\.?)?|numero\s*(?:di\s*)?fattura|invoice(?:\s*(?:no\.?|number|nr\.?|#))?|tax invoice",
    re.IGNORECASE,
)
# Labels whose value is never the invoice number or the invoice date (casefolded, accents folded). A label
# cell is read from its end: the last label in it names the value after it ("CONSEGNATO IL   05.10.25").
NOT_NUMBER_LABEL = (
    r"kunden\w*|kd\.?-?nr\.?|auftrag\w*|bestell\w*|lieferschein\w*|vertrag\w*|ware\w*"
    r"|clients?|codice\s+cliente|cliente|commande|bon\s+de\s+livraison|bulletin\s+de\s+livraison"
    r"|ordine|bolla|ddt|documento\s+di\s+trasporto|customer\w*|account|order|purchase|delivery\s+note|p\.?o\.?(?=\W|$)"
)
NOT_DATE_LABEL = (
    r"liefer\w*|leistung\w*|versand\w*|bestell\w*|auftrag\w*"
    r"|livr\w*|livraison|commande|consegn\w*|ordine|spedizione"
    r"|deliver\w*|ship\w*|order|service|period\w*|periode|zeitraum"
)
INVOICE_DATE_LABEL = (
    r"rechnungsdatum|fakturadatum|belegdatum|datum|date(?:\s+de\s+(?:la\s+)?facture)?|data(?:\s+(?:della\s+)?fattura)?"
    r"|invoice\s+date|issued(?:\s+on)?|vom|du|del"
)
LABEL_WORD = re.compile(  # read on plain_lines() text: lowercase, no accents
    rf"(?<![a-z0-9])(?:(?P<not_number>{NOT_NUMBER_LABEL})|(?P<not_date>{NOT_DATE_LABEL})"
    rf"|(?P<date>{INVOICE_DATE_LABEL})|(?P<invoice>{INVOICE_LABEL.pattern}))(?![a-z])"
)
DATE_ON_LINE = re.compile(
    r"(?<![\d.])(\d{4}-\d{1,2}-\d{1,2}|\d{1,2}\s?[./-]\s?\d{1,2}\s?[./-]\s?(?:\d{4}|\d{2}))(?![\d])"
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


@lru_cache(maxsize=512)
def unaccented_page(text: str) -> str:
    """Fold accents once for the checks that share an invoice's OCR text."""
    if text.isascii():
        return text.lower()
    plain = unicodedata.normalize("NFKD", text)
    return "".join(c for c in plain if not unicodedata.combining(c)).lower()


def page_view(text: str) -> str:
    """The OCR text lowercased, without accents and runs of spaces: what the page checks read."""
    return re.sub(r"[ \t]+", " ", unaccented_page(text))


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


# Swiss invoices may round VAT or the total to 5 centimes (up to 0.025 off). The smallest gap of a VAT fraud in
# train is 0.16 (printed VAT vs base x rate) and 0.75 (printed VAT vs total - net): 0.03 lets none of them through.
ROUNDING = 0.03


def printed_vat_wrong(subtotal: float | None, total: float | None, text: str) -> bool:
    """The VAT lines on the page do not add up. Dev, correct fields: 17 of 174 refusals, 0 of 126 to pay.

    A VAT line none of whose small amounts is a base x rate printed on the VAT lines, or net + VAT !=
    total. The second check runs only when the net and the total are both printed, so an amount the
    page does not print cannot fire it; a printed but wrong net (one rate's base) is let through below.
    """
    page = page_view(text)
    lines, pairs, printed_vats = vat_lines(page)
    explained = {round(base * rate / 100, 2) for base, rate in pairs}
    if any(all(abs(v - e) > ROUNDING for v in small for e in explained) for small in printed_vats):
        return True
    on_page = amounts(page)
    if not all(
        v is not None and any(abs(a - v) <= 0.005 for a in on_page) for v in (subtotal, total)
    ):
        return False
    vat = round(total - subtotal, 2)
    if abs(vat) < 0.005:  # nothing added: wrong when the page prints a Swiss VAT rate
        return bool(SWISS_RATE.search(page))
    if any(abs(a - vat) <= ROUNDING for a in amounts(page, before_percent=True)):
        return False
    bases, computed = [], 0.0
    for line in lines:
        rates, found = RATE.findall(line), amounts(line)
        if len(rates) == 1 and found:
            bases.append(max(found))
            computed += round(max(found) * float(rates[0].replace(",", ".")) / 100, 2)
    for line in page.split("\n"):
        # a row of a VAT table ('8.1%  1'000.00  81.00'): no VAT word on the row, but one amount is the rate of another
        rates, found = SWISS_RATE.findall(line), amounts(line)
        if line in lines or len(rates) != 1:
            continue
        rate = float(rates[0].replace(",", "."))
        rows = [(b, v) for b in found for v in found if 0 < v < b and abs(b * rate / 100 - v) <= ROUNDING]
        if len(rows) == 1:
            bases.append(rows[0][0])
            computed += rows[0][1]
    if abs(computed - vat) <= 0.05:
        return False
    # mixed rates, the model took one rate's base for the net: the lines themselves add up to the total
    one_base = any(abs(subtotal - b) <= 0.005 for b in bases)
    if len(bases) >= 2 and one_base and abs(sum(bases) + computed - total) <= 0.05:
        return False
    candidates = sorted({a for line in lines for a in amounts(line)})
    if len(candidates) > 60:  # combinations grow as n**3; a page this long is not a VAT summary
        return False
    return not any(abs(sum(c) - vat) <= ROUNDING for k in (2, 3) for c in combinations(candidates, k))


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


def shape_of(number: str) -> str:
    """The shape of an invoice number: '0021/2025' -> 'dddd/dddd' (digits as d, the rest as printed)."""
    return re.sub(r"\d", "d", number_key(number))


def plain_lines(text: str) -> list[str]:
    """The OCR lines lowercased and without accents, the runs of spaces between cells kept."""
    return unaccented_page(text).split("\n")


def last_label(cell: str) -> str | None:
    """The kind of the last label in a cell: 'not_number', 'not_date', 'date', 'invoice' or None."""
    kinds = [m.lastgroup for m in LABEL_WORD.finditer(cell)]
    return kinds[-1] if kinds else None


def value_label(lines: list[str], at: int, start: int) -> str | None:
    """The kind of label a value printed at `start` of line `at` stands under: the cell right before it
    on its line when that cell has letters ('Kundennummer: 66285'), else the header cell above it in
    its column (a header line, then its values; cells are runs of 2+ spaces apart). None when the
    line holds two labels and then the values: which value is whose cannot be told."""
    cells = [c for c in re.split(r"\s{2,}", lines[at][:start].strip()) if c]
    if cells and re.search(r"[a-z]", cells[-1]):
        if len(cells) >= 2 and last_label(cells[-2]):
            return None  # two labels, then values: the OCR merged a header row with its values
        return last_label(cells[-1])
    if at == 0:
        return None
    header = [c for c in re.split(r"\s{2,}", lines[at - 1].strip()) if c]
    return last_label(header[len(cells)]) if len(cells) < len(header) else None


def denied_number(number: str, text: str) -> bool:
    """The number is printed, and only after labels whose value is no invoice number (customer number,
    order, delivery note): 'Kundennummer   66285' or a 'Kunden-Nr.' header above it."""
    if not number:
        return False
    lines = plain_lines(text)
    value = re.compile(rf"(?<![\w/-]){re.escape(number.casefold())}(?![\w/-]|[.,]\d)")
    kinds = [
        value_label(lines, at, m.start())
        for at, line in enumerate(lines)
        for m in value.finditer(line)
    ]
    return bool(kinds) and all(kind == "not_number" for kind in kinds)


def at_invoice_label(number: str, text: str) -> bool:
    """The number is printed right at an invoice-number label: after it in the same cell ('Rechnung Nr.
    2025-0012', 'Réf. facture: 1234'), under it in the header line above (a header, then its values), or
    alone on the line after a line that ends with the label ('... · NUMERO FATTURA', then '00015').
    The cell must hold the label alone: 'ref. previous invoice 2025-0012' is no invoice-number label."""
    lines = plain_lines(text)
    value = re.compile(rf"(?<![\w/-]){re.escape(number.casefold())}(?![\w/-]|[.,]\d)")
    # 'Numéro de facture' and 'Document no.' only here, not in INVOICE_LABEL: that one is in the reading prompts
    alone = re.compile(rf"(?:(?:ref|no|nr|n°)\.?\s*)?(?:{INVOICE_LABEL.pattern}|numero\s*(?:de\s*)?facture"
                       r"|document\s*no\.?)\s*[:#.]?", re.IGNORECASE)
    split = re.compile(r"\s{2,}|·")
    for at, line in enumerate(lines):
        for m in value.finditer(line):
            cells = [c.strip() for c in split.split(line[: m.start()]) if c.strip()]
            if cells and re.search(r"[a-z]", cells[-1]):
                if alone.fullmatch(cells[-1]):
                    return True
                # a label of its own, or words only; a cell with digits too (a date in words, '1 january
                # 2025') is the value of another column, so the header above is still looked at
                if last_label(cells[-1]) or not re.search(r"\d", cells[-1]):
                    continue
            if not at:
                continue
            header = [c.strip() for c in split.split(lines[at - 1]) if c.strip()]
            rest = split.split(line[m.end():])[0].strip()  # the number fills its cell: '20121 Milano' does not
            if len(cells) < len(header) and alone.fullmatch(header[len(cells)]) and not rest:
                return True
            if line.strip() == m.group() and header and alone.fullmatch(header[-1]):
                return True
    return False


def shaped_numbers(text: str, shape: str) -> set[str]:
    """Every number printed in the vendor's shape, not glued to a letter and not part of an amount."""
    body = "".join(r"\d" if c == "d" else re.escape(c) for c in shape)
    pattern = re.compile(rf"(?<![\w/-])({body})(?![\w/-]|[.,]\d)", re.IGNORECASE)
    return set(pattern.findall(text))


def invoice_number(
    number: str | None,
    text: str = "",
    shape: str | None = None,
    exclude: frozenset[str] = frozenset(),
    labels: bool = False,
) -> str | None:
    """The invoice number, checked. A reading with an invoice number's shape is kept. Otherwise the
    model took another number (customer, delivery note, an amount, 4 of 5 dev false pays): take the
    one number printed at an invoice-number label, else a 4/4 or 4-4 shape inside the reading, else
    none when the page labels no invoice number.

    The decision adds what the company records know (checked() with records; the reading prompts in
    panky.extract do not, so the model cache stays valid):
    - shape: the one shape of the vendor's paid invoices (117 of 117 vendors have one; 265 of 265
      training invoices of these vendors fit it). A reading in that shape is kept; a reading in
      another shape, or none, is replaced by the one number printed in that shape right at an
      invoice-number label (at_invoice_label; exclude: postcodes), never by one printed elsewhere. Without such a number the reading stays: a
      shape never refuses an invoice on its own.
    - labels: a reading printed only after a customer, order or delivery-note label is no invoice
      number; it is replaced as above, else missing.
    """
    number = (number or "").strip()
    denied = labels and bool(text) and denied_number(number, text)
    shaped = bool(INVOICE_NUMBER.fullmatch(number)) or bool(
        shape and number and shape_of(number) == shape
    )
    if shaped and not denied and not (shape and shape_of(number) != shape):
        return number
    labelled = printed_invoice_numbers(text) if text else set()
    if labels:
        labelled = {n for n in labelled if not denied_number(n, text)}
    fits = set()
    if shape and text:
        fits = {
            n
            for n in shaped_numbers(text, shape)
            if n not in exclude
            and not (labels and denied_number(n, text))
            and (n in labelled or at_invoice_label(n, text))
        }
        if len(fits & labelled) == 1:
            return (fits & labelled).pop()
    if len(labelled) == 1 and not shaped:
        return labelled.pop()
    if len(fits) == 1:
        return fits.pop()
    if shaped and not denied:
        return number
    if len(labelled) == 1:
        return labelled.pop()
    inside = re.search(r"(?<!\d)\d{4}[/-]\d{4}(?!\d)", number)
    if inside and not (denied and inside.group() == number):
        return inside.group()
    if (text and not labelled) or denied:
        return None
    return number or None


def invoice_date(issued_on: date | None, text: str) -> date | None:
    """The invoice date, checked against its label. A reading printed only after a label whose date is
    no invoice date (delivery, order, service period: 'CONSEGNATO IL   05.10.25') is replaced
    by the one other date printed after an invoice-date label, else left empty. A reading the page
    does not print in figures, or prints once without a label, stays as it is."""
    if not issued_on or not text:
        return issued_on
    from .extract import parse_date  # extract imports this module inside a function only

    lines = plain_lines(text)
    kinds: dict[str, list[str | None]] = {}
    for at, line in enumerate(lines):
        for m in DATE_ON_LINE.finditer(line):
            if day := parse_date(m.group(1)):
                kinds.setdefault(day, []).append(value_label(lines, at, m.start()))
    found = kinds.get(issued_on.isoformat())
    if not found or not all(kind in ("not_date", "not_number") for kind in found):
        return issued_on
    others = {
        day
        for day, labels in kinds.items()
        if day != issued_on.isoformat() and any(kind in ("date", "invoice") for kind in labels)
    }
    return date.fromisoformat(others.pop()) if len(others) == 1 else None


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
    # Rule 6a(i): when Apertus read no invoice number, the number the page and the records point to is not
    # filled in. It is kept here for the duplicate check only: it can add already_paid, never make an
    # invoice payable.
    unread_number: str | None = None
    # Apertus's number when it has an invoice number's shape but is not printed at an invoice-number label.
    # It is written as read, but it does not count as the invoice number for the decision (missing:number):
    # when the real number is hidden, Apertus takes a project, contact or reference number. The second look
    # (panky.reread) pays the invoice when it finds the number at a label on the straightened view.
    unlabelled_number: str | None = None


def net_amount(subtotal: float | None, total: float | None) -> float | None:
    """The net amount, corrected when the model took the VAT amount for it (3/126 dev invoices to pay)."""
    if subtotal is not None and total and subtotal < total:
        for rate in VAT_RATES:
            if abs(subtotal - total * rate / (1 + rate)) <= 0.02:
                return round(total - subtotal, 2)
    return subtotal


def checked(x: InvoiceExtraction, text: str = "", rec: "Records | None" = None) -> Checked:
    """The model's reading, checked against the OCR text when there is one. With the company records
    (the decision, the written answer) the invoice number is also checked against the vendor's shape
    and the labels it stands after; without them (panky.extract's proposals to Apertus) it is not,
    so the prompts and the model cache stay as they are."""
    uid, iban = uid_key(x.issuer.uid), compact(x.payment.iban)
    subtotal = net_amount(x.subtotal, x.total)
    if not text:
        number, unread_number, unlabelled_number = read_number(x, text, uid, rec)
        return Checked(uid, iban, x.total, subtotal, number, None, False, unread_number, unlabelled_number)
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
    number, unread_number, unlabelled_number = read_number(x, text, uid, rec)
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
    if total is not None and subtotal is not None and abs(total - subtotal) < 0.005:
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
    if total is not None and (mixed := net_over_rates(total, page, printed)) is not None:
        rows_net = mixed  # PR #48: two or more VAT rates, the model read one rate's base as the net
    net_as_total = total is not None and net_read_as_total(total, page, printed)
    return Checked(
        uid, iban, total, subtotal, number, rows_net, net_as_total, unread_number, unlabelled_number
    )


OTHER_NUMBER_LABEL = re.compile(rf"(?<![a-z0-9])(?:{NOT_NUMBER_LABEL}|projekt\w*|project\w*|projet\w*|progett\w*)(?![a-z])")


def own_numbering(number: str, x: InvoiceExtraction, uid: str, rec: "Records", text: str) -> bool:
    """The number fits the vendor's own numbering: the one shape of the vendor's paid invoices, or it carries the
    year of the invoice date ('0012/2025' issued in 2025). Such a number needs no label next to it.

    Why: the label test alone set aside 10 numbers on the training data (train, mildly degraded and damaged copies),
    and all 10 were the true invoice number, printed at a label the list does not know or on a row the OCR split.
    When a training invoice hides its number, Apertus never read another number of an invoice number's shape (8 of 8).
    panky.agreement adds the second condition for paying: two readings have the same number."""
    vendor = rec.by_uid.get(uid) or {}
    shape = rec.shapes.get(vendor.get("vendor_key"))
    year = str(x.issued_on.year) if x.issued_on else None
    if not ((shape is not None and shape == shape_of(number)) or (year is not None and year in re.split(r"[/-]", number))):
        return False
    # never a number that stands with a customer, order, delivery-note or project label, on its line or the line above
    lines = plain_lines(text)
    value = re.compile(rf"(?<![\w/-]){re.escape(number.casefold())}(?![\w/-]|[.,]\d)")
    printed = [at for at, line in enumerate(lines) if value.search(line)]
    if not printed:  # a reading the page does not print is never the invoice number
        return False
    return not any(OTHER_NUMBER_LABEL.search(near) for at in printed for near in lines[max(at - 1, 0): at + 1])


def read_number(
    x: InvoiceExtraction, text: str, uid: str, rec: "Records | None"
) -> tuple[str | None, str | None, str | None]:
    """(the invoice number to decide on, the number found for an empty reading, a reading at no label).

    Without the records (extract.page_proposals) nothing changes: the proposal Apertus is asked about.
    With them (the decision, the written answer), rule 6a(i): a reading is checked and corrected, but an
    empty one is never filled in from the page or the records; that number serves the duplicate check only."""
    found = numbered(x, text, uid, rec)
    if rec is None:
        return found, None, None
    if not (x.number or "").strip():
        return None, found, None
    if (
        found
        and text
        and not (found in printed_invoice_numbers(text) or at_invoice_label(found, text) or on_label_line(found, text))
        and not own_numbering(found, x, uid, rec, text)
    ):
        # 167 of 168 training invoices to pay print their number at an invoice-number label (the other has
        # its header rows swapped by the OCR). At no label, and not in the vendor's own numbering, it is
        # another number until the second look finds it
        return None, None, found
    return found, None, None


def on_label_line(number: str, text: str) -> bool:
    """The number has an invoice number's shape (INVOICE_NUMBER) and stands on an OCR line next to an
    invoice-number label, before or after it. The OCR puts a header row and its values on one line in another
    order ('2026-0020   Invoice No   21.03.2026'), where at_invoice_label finds no label before the number.
    The invoice label must be the label nearest to the number, with no other number between them, and the label
    right before the number must not be a customer, order or delivery-note label ('Invoice No 2024-0007
    Kunden-Nr. 66285' gives no invoice number 66285)."""
    if not INVOICE_NUMBER.fullmatch(number) or denied_number(number, text):
        return False
    value = re.compile(rf"(?<![\w/-]){re.escape(number)}(?![\w/-]|[.,]\d)")
    document = re.compile(r"(?<![a-z])document\s*no\.?(?![a-z])")
    for line in plain_lines(text):
        labels = [(m.lastgroup, m.start(), m.end()) for m in LABEL_WORD.finditer(line)
                  if m.lastgroup in ("invoice", "not_number")]
        labels += [("invoice", m.start(), m.end()) for m in document.finditer(line)]
        for m in value.finditer(line):
            if not any(kind == "invoice" for kind, _, _ in labels):
                continue
            before = [lab for lab in labels if lab[2] <= m.start()]
            if before and max(before, key=lambda lab: lab[2])[0] == "not_number":
                continue
            kind, start, end = min(labels, key=lambda lab: m.start() - lab[2] if lab[2] <= m.start()
                                   else lab[1] - m.end())
            if kind != "invoice":
                continue
            gap = line[end:m.start()] if end <= m.start() else line[m.end():start]
            if NUMBER_ON_PAGE.search(gap):
                continue
            return True
    return False


def numbered(x: InvoiceExtraction, text: str, uid: str, rec: "Records | None") -> str | None:
    """invoice_number() for this reading; with the records, with the vendor's shape and the labels."""
    if rec is None:
        return invoice_number(x.number, text)
    vendor = rec.by_uid.get(uid) or {}
    zips = {vendor.get("zip"), x.issuer.address.zip}
    return invoice_number(
        x.number,
        text,
        shape=rec.shapes.get(vendor.get("vendor_key")),
        exclude=frozenset(z.strip() for z in zips if z),
        labels=True,
    )


def rate_rows(page: str, printed: list[float]) -> tuple[float, float, int] | None:
    """(sum of bases, sum of VAT, number of rows): for each Swiss rate on the page, the one printed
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


def net_over_rates(total: float, page: str, printed: list[float]) -> float | None:
    """The net of an invoice with two or more VAT rates: the rate rows' bases, when bases plus VAT
    make the total and their sum is printed. The model tends to read one rate's base as the net (PR #48)."""
    if (rows := rate_rows(page, printed)) is None:
        return None
    bases, vat, found = rows
    if found < 2 or abs(bases + vat - total) > 0.02:
        return None
    return next((a for a in printed if abs(a - bases) <= 0.011), None)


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
        shapes: dict[int, set[str]] = {}
        for vendor_key, number in self.paid:
            shapes.setdefault(vendor_key, set()).add(shape_of(number))
        # the one shape of each vendor's paid invoices; none for a vendor with two or without history
        self.shapes = {key: found.pop() for key, found in shapes.items() if len(found) == 1}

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
        if any(
            n and (vendor["vendor_key"], number_key(n)) in rec.paid
            for n in (ident.number, ident.unread_number, ident.unlabelled_number)
        ):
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
    reasons = _reasons(x, checked(x, text, rec), rec, text)
    return ("not_pay" if reasons else "pay"), reasons


def decide_all(
    items: Sequence[tuple[InvoiceExtraction | None, str]], rec: Records
) -> list[tuple[str, list[str]]]:
    """Decide a batch of (extraction or None, OCR text); an invoice that could not be read is refused."""
    identities = [checked(x, text, rec) if x else None for x, text in items]
    return [
        ("not_pay", ["unreadable"])
        if x is None or ident is None
        else (("not_pay" if (r := _reasons(x, ident, rec, text)) else "pay"), r)
        for (x, text), ident in zip(items, identities, strict=True)
    ]


RATE_ON_BASE = re.compile(  # 'Plus VAT 2.6% on 13'288.95', 'VAT 2,6% ON 49 017,38', 'MWST 8.1% auf 12 020.00'
    r"(?:vat|mwst|ust|tva|iva)\.?\s+(\d{1,2}(?:[.,]\d{1,2})?)\s?%\s+(?:on|auf|sur|su|di|von)\s+"
    r"(?:chf|eur|fr\.?)?\s*(\d{1,3}(?:(?:['\u2019]|[ .,](?=\d{3}(?!\d)))\d{3})*(?:[.,]\d{2})?|\d+(?:[.,]\d{2})?)"
    r"(?![\d'\u2019])",
    re.IGNORECASE,
)


def summed_net(subtotal: float | None, total: float | None, text: str) -> float | None:
    """The net amount as the sum of the bases the VAT lines name ('VAT 2.6% on 13'288.95'), when the
    model took one rate's base or the VAT amount for it. Only when those bases plus their VAT give the
    total, their sum is printed on the page (the 'Total before VAT' line, possibly on another page),
    and the reading is not the amount printed at the net-total label (unless it is the VAT amount,
    which the OCR can put next to that label)."""
    if subtotal is None or total is None or not text:
        return subtotal
    from .extract import amounts_on_page, labelled_net, parse_amount

    bases = {
        (float(rate.replace(",", ".")), parse_amount(base))
        for rate, base in RATE_ON_BASE.findall(text)
    }
    if not bases or any(base is None for _, base in bases):
        return subtotal
    net = round(sum(base for _, base in bases), 2)
    gross = sum(base * (1 + rate / 100) for rate, base in bases)
    if abs(net - subtotal) < 0.005 or abs(gross - total) > 0.06:
        return subtotal
    vat = round(sum(base * rate / 100 for rate, base in bases), 2)
    labelled = labelled_net(text)
    if labelled and abs(labelled[0] - subtotal) < 0.005 and abs(subtotal - vat) > 0.02:
        # the reading is the amount printed at the net-total label: it is the answer as printed, even
        # where it does not fit the VAT lines (a tampered net, which the decision refuses)
        return subtotal
    return net if any(abs(a - net) < 0.005 for a in amounts_on_page(text)) else subtotal


def term_dates(
    issued: date | None, due: date | None, terms: str | None, text: str
) -> tuple[date | None, date | None, bool]:
    """(invoice date, due date, consistent): invoice date + payment days = due date, using the dates the
    page prints. When the model's pair does not fit its own payment days, the pair that does is taken,
    every date of it printed: the due date with its invoice date printed (a delivery date was read as
    the invoice date), the invoice date with its due date printed (an invented due date), or the
    model's due date as the invoice date (a tilted row). Dev: 5 of 5 such dates; none broken."""
    days = re.search(r"\d{1,3}", str(terms or ""))
    if not (issued and due and days and 0 < int(days.group()) <= 180 and text):
        return issued, due, False
    from datetime import timedelta

    from .extract import dates_on_page

    term = timedelta(days=int(days.group()))
    if issued + term == due:
        return issued, due, True
    printed = {date.fromisoformat(day) for day in dates_on_page(text)}
    if due in printed and due - term in printed:
        return due - term, due, True
    if issued in printed and issued + term in printed:
        return issued, issued + term, True
    if due in printed and due + term in printed:
        return due, due + term, True
    return issued, due, False


def one_slip(a: str, b: str) -> bool:
    """Whether a and b differ by one typing slip: a letter left out, typed twice or inserted, or two
    neighbours swapped ('Sarnen' / 'SSarnen', 'Genève' / 'enève', 'Lugano' / 'Lugnao'). A replaced letter
    is no slip: that is how the OCR misreads ('Locamo' for Locarno)."""
    if a == b:
        return False
    if abs(len(a) - len(b)) == 1:
        short, long = sorted((a, b), key=len)
        return any(long[:i] + long[i + 1 :] == short for i in range(len(long)))
    if len(a) == len(b):
        differ = [i for i in range(len(a)) if a[i] != b[i]]
        return len(differ) == 2 and differ[1] == differ[0] + 1 and a[differ[0]] == b[differ[1]] and a[differ[1]] == b[differ[0]]
    return False


def accents(text: str) -> int:
    return sum(unicodedata.category(c) == "Mn" for c in unicodedata.normalize("NFD", text))


def unaccented(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")


def printed_city(city: str | None, postcode: str | None, text: str) -> str | None:
    """The city as printed after its postcode, where the reading is tidier or poorer than the page:
    - the canton dropped ('Ecublens VD');
    - a typo on the page put right (answers are copied as printed, typos included): the page prints, after
      the postcode, a name one typing slip away (one_slip) and never the reading itself;
    - accents lost: the page prints the same name with more accents after the postcode ('Pfäffikon SZ' in
      the letterhead, 'Pfaffikon SZ' in the small print). The OCR drops accents, it does not add them.
    The OCR also misreads cities ('Locamo' for Locarno): a replaced letter is not taken."""
    if not city or not postcode or not text:
        return city
    word = r"([^\W\d_]+(?:[ -][^\W\d_]+)*?(?: [A-Z]{2}(?![\w]))?)(?![^\W\d_])"
    printed = set(re.findall(rf"(?<![\d]){re.escape(postcode)} {word}", text))
    richer = [n for n in printed if n != city and unaccented(n) == unaccented(city) and accents(n) > accents(city)]
    if richer:
        return max(sorted(richer), key=accents)
    if city in printed:
        return city
    for name in sorted(printed):
        if re.fullmatch(re.escape(city) + " [A-Z]{2}", name) or one_slip(name, city):
            return name
    return city


def printed_postcode(postcode: str | None, city: str | None, text: str) -> str | None:
    """The postcode printed right before the city, when the reading has no digit at all (the city read twice,
    'Luxemburg' for '2163 Luxemburg'): every postcode of the training data has a digit. Only when the page
    prints one such postcode before this city; a reading with a digit is never touched, an empty one stays empty."""
    if not postcode or not city or not text or re.search(r"\d", postcode):
        return postcode
    printed = set(re.findall(rf"(?<![\w-])((?:[A-Z]{{1,2}}-)?\d{{4,5}}(?:-\d{{3}})?) {re.escape(city)}(?![^\W\d_])", text))
    return printed.pop() if len(printed) == 1 else postcode


def whole_reference(reference: str | None, text: str) -> str | None:
    """A payment reference cut off where the page wraps it in a narrow column ('Causale: RF71 0352 4150', and
    '6555' in the same column of the next line). A reference that fails its check digit (every reference of the
    training data passes) and is printed at the end of its cell is joined with a cell of the next two lines; it
    is taken when exactly one such join passes the check digit. Nothing is computed: both parts are printed."""
    from .checks import compact as squeeze
    from .checks import reference_valid

    ref = squeeze(reference or "").upper()
    if not ref or reference_valid(ref) or not text or not re.fullmatch(r"RF\d{2}[A-Z0-9]*|\d{4,26}", ref):
        return reference
    spaced = re.compile(r"(?<![A-Za-z0-9])" + r" ?".join(map(re.escape, ref)) + r"(?![A-Za-z0-9])", re.IGNORECASE)
    lines = text.splitlines()
    joins = set()
    for at, line in enumerate(lines):
        for m in spaced.finditer(line):
            rest = [c for c in re.split(r"\s{2,}", line[m.end() :].strip()) if c][:1]
            below = [c for below_line in lines[at + 1 : at + 3] for c in re.split(r"\s{2,}", below_line.strip()) if c]
            for cell in rest + below:
                tail = squeeze(cell).upper()
                if re.fullmatch(r"[A-Z0-9]{1,23}", tail) and re.search(r"\d", tail) and reference_valid(ref + tail):
                    joins.add(ref + tail)
    return joins.pop() if len(joins) == 1 else reference


def closed_name(name: str | None, text: str) -> str | None:
    """The issuer's name with the last dot of its legal form ('S.à r.l.', 'S.p.A.'), when the reading lost it and
    the page prints the same name with it. Every training name whose last word holds a dot also ends with one
    (58 of 58); the sender line above the address window often prints it without ('S.à r.L')."""
    if not name or not text or name.endswith(".") or "." not in name.split()[-1]:
        return name
    return name + "." if re.search(re.escape(name) + r"\.", text, re.IGNORECASE) else name


# Legal forms with lower-case letters, as every training name prints them (S.à r.l. 14, S.p.A. 11, S.r.l.s. 4, ...).
LEGAL_FORMS = ("S.à r.l.", "S.à.r.l.", "S.r.l.s.", "S.r.l.", "S.p.A.", "S.a.s.", "S.n.c.", "S.c.a.r.l.", "e.K.", "e.V.", "Lda.", "Sàrl", "Sagl", "GmbH")


def legal_form_case(name: str | None) -> str | None:
    """The issuer's legal form at the end of the name in its fixed spelling, when the reading got one letter's case
    wrong: the small OCR reads the 'l' of 'S.r.l.s.' or 'S.à r.l.' as 'L' or 'I' ('Moretti S.r.L.s.', holdout).
    No training name prints a legal form in another spelling (0 of 400; typos on the page are slips, never a case
    change). Only one letter, differing in case or read as I for l, is put right; a form in capitals, or with a
    slip, stays as read."""
    if not name:
        return name
    for form in LEGAL_FORMS:
        cut = name[-len(form) :]
        if len(name) > len(form) and name[-len(form) - 1].isalnum():
            continue
        if len(cut) != len(form) or cut == form:
            continue
        differ = [(a, b) for a, b in zip(cut, form) if a != b]
        if len(differ) == 1 and differ[0][0] in (differ[0][1].upper(), "I" if differ[0][1] == "l" else ""):
            return name[: -len(form)] + form
    return name


def corrected(
    x: InvoiceExtraction,
    text: str,
    keep: frozenset[str] = frozenset(),
    rec: Records | None = None,
    terms: str | None = None,
) -> InvoiceExtraction:
    """The extraction with the checked UID, IBAN, net amount and total written in (scored fields).

    `keep` names the fields (uid, iban, number, subtotal, total) where the model saw the checked value
    next to its own reading and kept its own (extract.confirm_with_page): there a printed value is
    not written over the reading. A reading the page does not support is still removed.

    `terms` is Apertus' payment-terms reading (raw "payment_terms_days"): the dates are checked
    against it. The dates, the city and the net written here serve the answer only; the decision
    was taken before, on checked(), so none of them can change a pay / not_pay.
    """
    c = checked(x, text, rec)
    uid = format_uid(c.uid) if c.uid else (None if text else x.issuer.uid)
    iban = c.iban or (None if text else x.payment.iban)
    total = c.total if text else x.total
    # Rule 6a(i): a field Apertus left empty stays empty. Where the page offers a value, Apertus was asked
    # (extract.confirm_with_page) and its pick is the reading; code corrects readings, it does not fill in.
    uid = uid if x.issuer.uid else None
    written = c.number or c.unlabelled_number
    iban = iban if x.payment.iban else None
    total = total if x.total is not None else None
    issued, due, consistent = term_dates(x.issued_on, x.due_on, terms, text)
    if not consistent:  # dates that fit the payment terms are not second-guessed by their labels
        issued = invoice_date(issued, text)
    subtotal = (
        None
        if x.subtotal is None
        else x.subtotal
        if c.subtotal is not None and "subtotal" in keep
        else c.subtotal
    )
    postcode = printed_postcode(x.issuer.address.zip, x.issuer.address.city, text)
    address = x.issuer.address.model_copy(
        update={"zip": postcode, "city": printed_city(x.issuer.address.city, postcode, text)}
    )
    return x.model_copy(
        update={
            "issuer": x.issuer.model_copy(
                update={
                    "name": legal_form_case(closed_name(x.issuer.name, text)),
                    "uid": x.issuer.uid if uid and "uid" in keep else uid,
                    "address": address,
                }
            ),
            "payment": x.payment.model_copy(
                update={
                    "iban": x.payment.iban if iban and "iban" in keep else iban,
                    "reference": whole_reference(x.payment.reference, text),
                }
            ),
            # a kept reading without an invoice number's shape is another number (a customer code)
            # an unlabelled number is still written as Apertus read it; only the decision sets it aside
            "number": x.number
            if written and "number" in keep and INVOICE_NUMBER.fullmatch((x.number or "").strip())
            else written,
            "issued_on": issued,
            "due_on": due,
            "subtotal": subtotal,
            "total": x.total if total is not None and "total" in keep else total,
        }
    )
