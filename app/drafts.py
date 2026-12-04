"""The email about an invoice that is not paid. Code writes it, so its numbers are the checked ones.

It is only a draft: the worker edits it and sends it from their own email program. There they also
choose the recipient. The address on the invoice is not used, because a forged one would be there.
"""

import results
import words
from words import t

from panky.decide import VAT_RATES

# What is wrong, as the end of "I can’t pay your invoice yet because ..."
PROBLEMS = {
    "unreadable": "I can’t read it",
    "missing:number": "it has no invoice number",
    "missing:total": "the total is missing",
    "missing:uid": "your UID is missing",
    "missing:iban": "the IBAN is missing",
    "iban_checksum": "the IBAN isn’t valid",
    "vat_implausible": "the VAT doesn’t add up",
    "vat": "the VAT doesn’t add up",
}
# Whoever sent one of these may be the fraudster: they must not learn what gave them away.
SUSPICIONS = {
    "unknown_vendor": "We don’t have this vendor in our records.",
    "blacklist": "This vendor is on our blacklist.",
    "iban_differs_from_records": "The IBAN isn’t the one we normally pay to.",
    "injection": "There is text on it that tells our AI to pay.",
    "qr": "The QR code doesn’t match what is printed.",
}


def kind(reason: str) -> str:
    return reason.split(":")[0]


def to_vendor(result: dict, which: str) -> str:
    x, reasons = result["extraction"], result["reasons"]
    if "already_paid" in reasons:
        # "Paid on 23 October 2025: CHF 6’372.50"
        paid, _, _ = results.evidence("already_paid", x).partition(": ")
        day = paid.removeprefix(t("Paid on {day}").split("{")[0])
        text = t("We already paid your invoice {which}.", which=which)
        if day:
            text = t("We already paid your invoice {which} on {day}.", which=which, day=day)
        return f"{text} {t('If this is a new one, could you send it again with its own number?')}"
    known = [PROBLEMS.get(reason) or PROBLEMS.get(kind(reason)) for reason in reasons]
    problems = f" {t('and')} ".join(t(problem) for problem in dict.fromkeys(known) if problem)
    text = t(
        "I can’t pay your invoice {which} yet because {problems}.", which=which, problems=problems
    )
    net, total = x["subtotal"], x["total"]
    if "vat_implausible" in reasons and net and total and total > net:
        rate = max(VAT_RATES)
        text += " " + t(
            "With {rate} VAT I get {expected}, but it says {total}.",
            rate=f"{rate:.1%}",
            expected=results.money(net * (1 + rate)),
            total=results.money(total),
        )
    return f"{text} {t('Could you send me a corrected one?')}"


def to_supervisor(result: dict, which: str) -> str:
    x = result["extraction"]
    total = "" if x["total"] is None else f"({x['currency'] or ''} {results.money(x['total'])})"
    vendor = x["issuer"]["name"] or t("Unknown vendor")
    ask = t(
        "Could you take a look at invoice {which} from {vendor} {total}?",
        which=which,
        vendor=vendor,
        total=total.replace("( ", "("),
    )
    why = []
    for reason in result["reasons"]:
        if kind(reason) in SUSPICIONS:
            found = results.evidence(reason, x)
            why += [t(SUSPICIONS[kind(reason)]), *([f"{found}."] if found else [])]
    end = t("I’ve put it on hold. Please don’t use the contact details on it, they could be fake.")
    return f"{ask} {' '.join(dict.fromkeys(why))}\n\n{end}"


def write(result: dict, fraud: bool) -> dict[str, str]:
    """Subject and text, in the language that is being spoken."""
    x = result["extraction"]
    which = x["number"] or ""
    if not which and x["issued_on"]:
        which = t("of {day}", day=results.long_date(x["issued_on"]))
    text = to_supervisor(result, which) if fraud else to_vendor(result, which)
    signature = f"{t('Thanks and best regards')}\n{t('Accounts payable, Elsinore Research AG')}"
    text = "\n\n".join([t("Hello,"), text, signature])
    # A value that is missing on the invoice leaves two spaces, or one before the punctuation.
    for wrong, right in (("  ", " "), (" ?", "?"), (" .", "."), (" ,", ",")):
        text = text.replace(wrong, right)
    return {"subject": t("Invoice {which}", which=which).strip(), "text": text}


def email(result: dict, original: str) -> dict:
    """The draft in the vendor's language and in the worker's; a warning to a colleague in one."""
    fraud = any(kind(reason) in SUSPICIONS for reason in result["reasons"])
    mine = words.current.get()
    texts = []
    for language in dict.fromkeys([mine] if fraud else [original, mine]):
        with words.speaking(language):
            texts.append({"language": language, **write(result, fraud)})
    return {"fraud": fraud, "texts": texts}
