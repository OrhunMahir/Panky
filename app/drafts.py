"""The email about an invoice that is not paid. Code writes it, so its numbers are the checked ones.

It is only a draft: the worker edits it and sends it from their own email program. There they also
choose the recipient. The address on the invoice is not used, because a forged one would be there.
"""

import re

import results
import words
from words import t

# Whoever sent one of these may be the fraudster: they must not learn what gave them away.
FRAUD = {"blacklist", "unknown_vendor", "iban_differs_from_records", "injection", "qr"}


def write(result: dict, fraud: bool) -> dict[str, str]:
    """Subject and text, in the language that is being spoken."""
    x = result["extraction"]
    total = "" if x["total"] is None else f"{x['currency'] or ''} {results.money(x['total'])}"
    about = ", ".join(filter(None, [results.long_date(x["issued_on"]), total.strip()]))
    values = {
        "number": x["number"] or "",
        "vendor": x["issuer"]["name"] or t("Unknown vendor"),
        "about": f"({about})" if about else "",
    }
    if fraud:
        subject = "Please check: invoice {number} from {vendor}"
        start = "We stopped invoice {number} from {vendor} {about}. It may be fraud."
        end = "Could you have a look? Until then, please don’t use the contact details on the invoice."
    else:
        subject = "Your invoice {number}"
        start = "We can’t pay your invoice {number} {about} yet."
        end = "Could you send us a corrected invoice? If you think we are wrong, just reply to this email."
        if result["reasons"] == ["already_paid"]:
            start = "We can’t pay your invoice {number} {about}."
            end = "If you think we are wrong, just reply to this email."
    why = []
    for reason, text in results.explanations(result["reasons"]):
        found = results.evidence(reason, x)
        why.append(f"{text} {found}".strip())
    signature = [t("Kind regards"), t("Accounts payable"), "Elsinore Research AG"]
    parts = [t("Hello,"), t(start, **values), "\n".join(why), t(end), "\n".join(signature)]
    subject, text = t(subject, **values), "\n\n".join(parts)
    # A value that is missing on the invoice leaves two spaces, or one before the full stop.
    return {"subject": " ".join(subject.split()), "text": re.sub(r" +(?=[ .])", "", text)}


def email(result: dict, original: str) -> dict:
    """The draft in the vendor's language and in the worker's; a warning to a colleague in one."""
    fraud = any(reason.split(":")[0] in FRAUD for reason in result["reasons"])
    mine = words.current.get()
    texts = []
    for language in dict.fromkeys([mine] if fraud else [original, mine]):
        with words.speaking(language):
            texts.append({"language": language, **write(result, fraud)})
    return {"fraud": fraud, "texts": texts}
