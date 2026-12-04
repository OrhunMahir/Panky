"""Check digits of the identifiers on a Swiss invoice, computed in code.

These checks never produce a value. They tell whether a value Apertus read is well formed, and they
filter the candidates Apertus may choose from when it re-reads a field (see extract.correct_by_checksum).
"""

import itertools
import re

UID_WEIGHTS = (5, 4, 3, 2, 7, 6, 5, 4)
QR_TABLE = (0, 9, 4, 6, 8, 2, 7, 1, 3, 5)

# Characters OCR confuses with each other, in both directions.
LOOKALIKES = {
    "0": "O", "O": "0", "1": "IL", "I": "1L", "L": "1I", "5": "S", "S": "5",
    "8": "B", "B": "8", "2": "Z", "Z": "2", "6": "G", "G": "6",
}


def _mod97(s: str) -> int:
    return int("".join(str(int(c, 36)) for c in s)) % 97


def iban_valid(iban: str | None) -> bool:
    """ISO 13616: country, two check digits, then the account; mod 97 of the rearranged digits is 1."""
    s = re.sub(r"\s+", "", iban or "").upper()
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{8,30}", s):
        return False
    if s[:2] in ("CH", "LI") and len(s) != 21:
        return False
    return _mod97(s[4:] + s[:4]) == 1


def uid_valid(uid: str | None) -> bool:
    """Swiss UID CHE-123.456.789: the last digit is 11 - (weighted sum mod 11), weights 5,4,3,2,7,6,5,4."""
    digits = re.sub(r"\D", "", uid or "")
    if len(digits) != 9:
        return False
    check = 11 - sum(int(d) * w for d, w in zip(digits[:8], UID_WEIGHTS, strict=True)) % 11
    if check == 11:
        check = 0
    return check != 10 and check == int(digits[8])


def qr_reference_valid(ref: str | None) -> bool:
    """27-digit QR reference, recursive mod-10 check digit."""
    ref = re.sub(r"\s+", "", ref or "")
    if not re.fullmatch(r"\d{27}", ref):
        return False
    carry = 0
    for ch in ref[:-1]:
        carry = QR_TABLE[(carry + int(ch)) % 10]
    return (10 - carry) % 10 == int(ref[-1])


def rf_reference_valid(ref: str | None) -> bool:
    """ISO 11649 creditor reference RFxx..., mod 97."""
    ref = re.sub(r"\s+", "", ref or "").upper()
    if not re.fullmatch(r"RF\d{2}[A-Z0-9]{1,21}", ref):
        return False
    return _mod97(ref[4:] + ref[:4]) == 1


def reference_valid(ref: str | None) -> bool:
    return qr_reference_valid(ref) or rf_reference_valid(ref)


def lookalike_variants(value: str, max_changes: int = 2, limit: int = 5000) -> list[str]:
    """Every spelling of value that swaps at most max_changes OCR look-alike characters (value excluded)."""
    value = value.upper()
    spots = [i for i, ch in enumerate(value) if ch in LOOKALIKES]
    out: list[str] = []
    for k in range(1, max_changes + 1):
        for positions in itertools.combinations(spots, k):
            for swaps in itertools.product(*(LOOKALIKES[value[i]] for i in positions)):
                chars = list(value)
                for i, ch in zip(positions, swaps, strict=True):
                    chars[i] = ch
                out.append("".join(chars))
                if len(out) >= limit:
                    return out
    return out


def passing_variants(value: str, check, max_changes: int = 2) -> list[str]:
    """The look-alike spellings of value that pass check, value itself excluded."""
    return sorted({v for v in lookalike_variants(value, max_changes) if check(v)})
