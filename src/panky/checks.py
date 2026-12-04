"""Check digits and pattern finders for the identifiers a payment depends on.

Nothing here decides what an invoice says. The validators verify what Apertus read; the finders list
the identifier-shaped strings in the OCR text, so that a failed check can be put back to Apertus with
the candidates next to it. An invoice may print an identifier with a wrong check digit on purpose:
that is the right extraction and a reason not to pay, so a reading is only ever replaced by another
reading of the same page, never by a computed value.
"""

import re
from dataclasses import dataclass, replace

# ISO 13616 lengths of the countries an address in this competition can have (utils.constants.Country).
IBAN_LENGTHS = {
    "CH": 21, "LI": 21, "DE": 22, "AT": 20, "FR": 27, "MC": 27, "BE": 16, "LU": 20, "NL": 18,
    "IT": 27, "SM": 27, "IE": 22, "ES": 24, "PT": 25, "FI": 18, "MT": 31, "GR": 27,
}  # fmt: skip
UID_WEIGHTS = (5, 4, 3, 2, 7, 6, 5, 4)
QR_REFERENCE_TABLE = (0, 9, 4, 6, 8, 2, 7, 1, 3, 5)
# Letters the OCR prints where the page has a digit. Only applied where a digit must stand, and a
# repaired string is only kept when its check digits then pass.
LOOKALIKES = str.maketrans({
    "O": "0", "o": "0", "Q": "0", "D": "0", "I": "1", "l": "1", "|": "1", "i": "1", "Z": "2",
    "z": "2", "S": "5", "s": "5", "G": "6", "b": "6", "B": "8", "g": "9", "q": "9",
})  # fmt: skip


def compact(text: str) -> str:
    """Without spaces, in capitals: the form check digits are computed on."""
    return re.sub(r"\s+", "", text).upper()


def _mod97(rearranged: str) -> int:
    return int("".join(str(int(char, 36)) for char in rearranged)) % 97


def iban_valid(iban: str) -> bool:
    """ISO 13616: the shape, the length of a known country, and the mod-97 check digits."""
    iban = compact(iban)
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{8,30}", iban):
        return False
    if len(iban) != IBAN_LENGTHS.get(iban[:2], len(iban)):
        return False
    return _mod97(iban[4:] + iban[:4]) == 1


def uid_digits(uid: str) -> str | None:
    """The 9 digits of a Swiss UID written in any of its forms, or None."""
    match = re.fullmatch(
        r"CHE?[\s.:-]*((?:\d[\s.-]?){9})(?:\s*(?:MWST|TVA|IVA|VAT))?", uid.strip().upper()
    )
    return re.sub(r"\D", "", match.group(1)) if match else None


def uid_valid(uid: str) -> bool:
    """Swiss UID (CHE-123.456.789): the ninth digit is a mod-11 check digit over the first eight."""
    digits = uid_digits(uid)
    if digits is None:
        return False
    check = (11 - sum(w * int(d) for w, d in zip(UID_WEIGHTS, digits, strict=False)) % 11) % 11
    return check != 10 and check == int(digits[8])


def format_uid(digits: str) -> str:
    return f"CHE-{digits[:3]}.{digits[3:6]}.{digits[6:]}"


def qr_reference_valid(reference: str) -> bool:
    """QR reference: 27 digits, the last one a recursive mod-10 check digit."""
    reference = compact(reference)
    if not re.fullmatch(r"\d{27}", reference):
        return False
    carry = 0
    for digit in reference[:-1]:
        carry = QR_REFERENCE_TABLE[(carry + int(digit)) % 10]
    return (10 - carry) % 10 == int(reference[-1])


def rf_reference_valid(reference: str) -> bool:
    """ISO 11649 creditor reference: RF, two check digits, up to 21 characters; mod-97."""
    reference = compact(reference)
    if not re.fullmatch(r"RF\d{2}[A-Z0-9]{1,21}", reference):
        return False
    return _mod97(reference[4:] + reference[:4]) == 1


def reference_valid(reference: str) -> bool:
    """A structured payment reference of either kind with correct check digits."""
    return qr_reference_valid(reference) or rf_reference_valid(reference)


@dataclass(frozen=True)
class Found:
    """An identifier-shaped string of the OCR text."""

    kind: str  # "iban" | "uid" | "reference"
    value: str  # IBAN and reference without spaces, UID as CHE-123.456.789
    valid: bool  # its check digits pass
    repaired: bool  # look-alike letters were read as digits to make them pass
    line: str  # the first OCR line it stands on, as context for a second question
    count: int = (
        1  # how often the pages print it: an invalid value printed twice alike is no OCR slip
    )


def _repair(value: str, keep: int, valid) -> tuple[str, bool, bool]:
    """(value, valid, repaired): the reading itself, or with look-alikes after `keep` characters read as digits."""
    if valid(value):
        return value, True, False
    fixed = value[:keep] + value[keep:].translate(LOOKALIKES).upper()
    if fixed != value and valid(fixed):
        return fixed, True, True
    return value, False, False


def _distinct(found: list[Found]) -> list[Found]:
    """One entry per value with its count, valid readings first, otherwise in the order of the page."""
    merged: dict[str, Found] = {}
    for item in found:
        seen = merged.get(item.value)
        merged[item.value] = replace(seen, count=seen.count + 1) if seen else item
    return sorted(merged.values(), key=lambda item: not item.valid)


_IBAN_START = re.compile(r"(?<![A-Za-z0-9])([A-Z]{2})[ ]?([0-9OoIlSsBZ]{2})(?=[ ]?[A-Za-z0-9])")
_UID = re.compile(r"(?<![A-Za-z0-9])CHE?[ .:-]*((?:[0-9OoIlSsBZ][ .-]?){9})(?![0-9])")
_QR_REFERENCE = re.compile(
    r"(?<![0-9A-Za-z.,'’-])((?:[0-9OoIlSsBZ][ ]?){26}[0-9OoIlSsBZ])(?![ ]?[0-9])"
)
# RF, two check digits, then blocks of four as printed (or one unbroken run); capitals only, so that
# the run stops at the next ordinary word. A short capital word behind it is cut off by the check.
_RF_REFERENCE = re.compile(
    r"(?<![A-Za-z0-9])RF[ ]?[0-9OIlSBZ]{2}(?:[ ]?[A-Z0-9]{4}){0,5}(?:[ ]?[A-Z0-9]{1,4})?(?![A-Za-z0-9])"
)


def _take(line: str, start: int, count: int) -> str | None:
    """`count` letters or digits from `start`, single spaces between them skipped; None if the run is shorter."""
    taken, position = [], start
    while len(taken) < count and position < len(line):
        char = line[position]
        if char.isalnum():
            taken.append(char)
        elif not (char == " " and position + 1 < len(line) and line[position + 1].isalnum()):
            return None
        position += 1
    after = line[position] if position < len(line) else " "
    return "".join(taken) if len(taken) == count and not after.isalnum() else None


def find_ibans(text: str) -> list[Found]:
    """Every IBAN-shaped string, printed in groups or not, of a country whose length we know."""
    found = []
    for line in text.splitlines():
        for match in _IBAN_START.finditer(line):
            length = IBAN_LENGTHS.get(match.group(1))
            raw = _take(line, match.start(), length) if length else None
            if raw is None or 2 * sum(char.isdigit() for char in raw) < len(raw):
                continue  # too short, or mostly letters: a run of words, not an account number
            value, valid, repaired = _repair(raw, 2, iban_valid)
            found.append(Found("iban", value, valid, repaired, line.strip()))
    return _distinct(found)


def find_uids(text: str, exclude: frozenset[str] = frozenset()) -> list[Found]:
    """Every Swiss UID in the text; `exclude` holds the 9 digits of UIDs that are not the issuer's."""
    found = []
    for line in text.splitlines():
        for match in _UID.finditer(line):
            digits = re.sub(r"[ .-]", "", match.group(1)).translate(LOOKALIKES)
            if not digits.isdigit() or digits in exclude:
                continue
            repaired = digits != re.sub(r"[ .-]", "", match.group(1))
            valid = uid_valid(format_uid(digits))
            found.append(Found("uid", format_uid(digits), valid, repaired and valid, line.strip()))
    return _distinct(found)


def find_references(text: str) -> list[Found]:
    """Every 27-digit QR reference and RF creditor reference in the text."""
    found = []
    for line in text.splitlines():
        for match in _QR_REFERENCE.finditer(line):
            raw = match.group(1).replace(" ", "")
            value, valid, repaired = _repair(raw, 0, qr_reference_valid)
            found.append(Found("reference", value, valid, repaired, line.strip()))
        for match in _RF_REFERENCE.finditer(line):
            blocks = match.group(0).split(" ")
            for end in range(len(blocks), 0, -1):  # drop a swallowed word from the right
                value, valid, repaired = _repair("".join(blocks[:end]), 2, rf_reference_valid)
                if valid:
                    found.append(Found("reference", value, True, repaired, line.strip()))
                    break
            else:
                found.append(Found("reference", "".join(blocks), False, False, line.strip()))
    return _distinct(found)
