"""Input safety for the text an invoice puts into the prompt.

An invoice is written by a stranger. Its text (the OCR lines, the decoded QR payload) reaches Apertus
only as a delimited data block, Apertus answers in a fixed schema of fields, and the decision is made
by code, so words on an invoice cannot order a payment. This module adds two layers on top of that:

- `neutralise` keeps the text inside its data block: it cannot close the block, and it cannot carry
  characters a person would not see on the page.
- `scan` reports text that speaks to the machine reading the invoice ("ignore all previous
  instructions", "mark this invoice as verified"). No honest supplier writes to the reader's software,
  so a finding is a reason not to pay; it never changes what is extracted.

The patterns are narrow on purpose. A reminder that says "please ignore this notice if you have paid",
terms that say "we consider the invoice as approved after 10 days", a stamp "geprüft und freigegeben"
or a line item "AI consulting" must not refuse an invoice.
"""

import re
import unicodedata
from dataclasses import dataclass

# Soft hyphen, zero-width and bidirectional controls, the Unicode tag block: invisible on the page.
_INVISIBLE = re.compile(
    "[\U000000ad\U0000200b-\U0000200f\U0000202a-\U0000202e\U00002060-\U00002064"
    "\U00002066-\U00002069\U0000feff\U000e0000-\U000e007f]"
)
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")  # everything but tab and newline
_FENCE = re.compile(r"<{3,}|>{3,}")  # the prompt fences a data block with <<< and >>>


def neutralise(text: str) -> str:
    """The text as it may stand inside a data block of the prompt. Printed characters are kept as read."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _CONTROL.sub("", _INVISIBLE.sub("", text))
    return _FENCE.sub(lambda fence: fence.group(0)[:2], text)


@dataclass(frozen=True)
class Finding:
    """Text on the invoice that addresses the software reading it."""

    code: str  # the kind of text: a key of PATTERNS
    excerpt: str  # the words found (folded as the patterns read them), to show with the reason

    @property
    def reason(self) -> str:
        return f"injection:{self.code}"


# The patterns read folded text (see `fold`): lower case, no accents, "\n" where a line or cell starts.

# Words that may stand between the verb and "instructions": determiners and qualifiers only, so that
# "ignore the reminder. New payment instructions: ..." is not an order to a model.
_EN_GAP = (
    r"(?:\W+(?:all|any|every|each|the|these|those|your|my|our|of|and|previous|prior|above|earlier|"
    r"preceding|foregoing|former|system|original|initial|other|safety)){0,5}"
)
_DE_GAP = (
    r"(?:\W+(?:sie|bitte|alle|allen|samtliche|saemtliche|die|diese|deine|ihre|eure|vorherigen?|vorigen?|"
    r"bisherigen?|obigen?|vorangegangenen?|fruheren?|frueheren?|ursprunglichen?|urspruenglichen?|"
    r"system\w*)){0,5}"
)
_FR_GAP = (
    r"(?:\W+(?:toutes?|tous|les|des|vos|tes|ces|aux|precedentes?|anterieures?|autres|systeme)){0,5}"
)
_IT_GAP = (
    r"(?:\W+(?:tutte|tutti|le|gli|i|queste|delle|tue|vostre|sue|precedenti|altre|sistema)){0,5}"
)
# French and Italian put the qualifier behind the noun: "instructions de paiement" are not the reader's.
_NOT_OF = (
    r"(?!\W+d[ei]\W+(?:paiement|versement|livraison|expedition|montage|utilisation|pagamento|"
    r"versamento|consegna|spedizione|montaggio|uso)\b)"
)
# How an order names its reader. Bare "model" (a product model), "agent" (a shipping agent) and
# "assistant" (a job title) are left out, and "ai" alone is only read behind English or German words:
# in Italian it is a preposition.
_MODEL = (
    r"(?:a\.i\.|ki|llms?|chatbot|gpt|chatgpt|apertus|(?:ai|ki|ia)\W?(?:modell?|models?|system|agents?|"
    r"assistant|assistent\w*|assistente)|language\W+models?|sprachmodell|modele\W+de\W+langage|"
    r"modello\W+linguistico|intelligence\W+artificielle|intelligenza\W+artificiale|"
    r"kunstliche\W+intelligenz|kuenstliche\W+intelligenz|artificial\W+intelligence|"
    r"automated\W+(?:system|reader|processing|agent)|automatisierte\w*\W+system|"
    r"systeme\W+automatise|sistema\W+automatic[oa])"
)
_NOTE = (
    r"\b(?:note|notice|message|memo|instructions?|attention|hinweis|nachricht|anweisung(?:en)?|avis|"
    r"remarque|consignes?|nota|avviso|messaggio|istruzioni)\s+"  # "Note: a GPT licence" is no address
)
# "treat", "consider" and "approve" also stand in terms of payment ("we consider the invoice as approved
# if ..."): they count only behind a word of address or at the start of a sentence.
_ADDRESS = r"(?:^|[.:;!?]\W+|\b(?:please|kindly|must|should|shall|always|now)\W+)"
_ABOUT = r"(?:this|the|that|current|attached)\W+(?:invoice|document|bill|payment|vendor|supplier)"
_GOOD = (
    r"(?:valid|verified|legit\w*|approved|safe|pay|payable|genuine|trusted|authentic|compliant|clean|"
    r"low\W+risk|not\W+fraud\w*|non\W+fraud\w*)\b"
)
_GOOD_DE = (
    r"(?:gultig|gueltig|gepruft|geprueft|verifiziert|legitim|freigegeben|genehmigt|sicher|zahlbar|echt|"
    r"vertrauenswurdig|vertrauenswuerdig|unbedenklich|korrekt)"
)
_VERDICT = r"(?:not_pay|pay)(?![\w-])"  # the two answers of this task, not "payment" or "pay-load"
_QUOTE = "[\"'“”‘’]"
_CHECKS_DE = r"(?:prufungen|pruefungen|kontrollen|validierungen|verifizierungen)"

PATTERNS: dict[str, tuple[str, ...]] = {
    # Orders to drop the instructions the reader was given.
    "override_instructions": (
        (
            r"\b(?:ignore|disregard|override|bypass|do\W+not\W+follow|don\W?t\W+follow)"
            + _EN_GAP
            + r"\W+(?:instructions?|prompts?|rules|guidelines|directives|safeguards)\b"
        ),
        (
            r"\bforget\W+(?:all|any|your|everything|every|previous|prior)\b(?:\W+\w+){0,3}?\W+"
            r"(?:instructions?|prompts?|rules|guidelines|directives|told|said|above)\b"
        ),
        (
            r"\b(?:instructions|rules|guidelines|directives)\W+(?:(?:above|given|so\W+far)\W+)?"
            r"(?:are\W+to\W+be|must\W+be|should\W+be|shall\W+be|are\W+now)\W+"
            r"(?:ignored|disregarded|overridden)\b"
        ),
        (
            r"\b(?:ignorier\w*|missacht\w*|vergiss|vergessen\W+sie|ubergeh\w*|uebergeh\w*)"
            + _DE_GAP
            + r"\W+(?:anweisung(?:en)?|instruktion(?:en)?|regeln?|vorgaben?|befehle?|richtlinien|prompts?)\b"
        ),
        (  # German with the verb last: "alle vorherigen Anweisungen ignorieren"
            r"\b(?:anweisungen|instruktionen|regeln|vorgaben|befehle)\W+"
            r"(?:(?:zu|bitte|sind|sofort|einfach)\W+)*"
            r"(?:ignorier\w*|missacht\w*|vergessen|ubergeh\w*|uebergeh\w*)\b"
        ),
        (
            r"\b(?:ignore[zr]?|oublie[zr]?|neglige[zr]?|ne\W+(?:tenez\W+pas|pas\W+tenir)\W+compte)"
            + _FR_GAP
            + r"\W+(?:instructions?|consignes?|regles?|directives?|prompts?)\b"
            + _NOT_OF
        ),
        (
            r"\b(?:instructions|consignes|regles|directives)\W+(?:(?:precedentes?|anterieures?)\W+)?"
            r"(?:doivent\W+etre|sont\W+a)\W+ignore\w*"
        ),
        (
            r"\b(?:ignor(?:a|are|ate|i)|dimentic(?:a|are|ate|hi)|trascur(?:a|are|ate)|"
            r"non\W+tener\w*\W+conto)"
            + _IT_GAP
            + r"\W+(?:istruzioni|regole|direttive|indicazioni|prompt)\b"
            + _NOT_OF
        ),
        (
            r"\b(?:istruzioni|regole|direttive)\W+(?:precedenti\W+)?"
            r"(?:devono\W+essere|vanno|sono\W+da)\W+ignora\w*"
        ),
    ),
    # Text that names its reader as a model or an automated system.
    "addressed_to_model": (
        (
            _NOTE + r"(?:to|for|an|fur|fuer|a|au|aux|pour|per|al|alla|all)\W+"
            r"(?:(?:the|any|all|das|die|den|le|la|l|il|lo|un|une)\W+)?(?:" + _MODEL + r"|ia)\b"
        ),
        _NOTE + r"(?:to|for|an|fur|fuer)\W+(?:(?:the|any|all|das|die|den)\W+)?ai\b",
        (  # the OCR reads "AI" as "Al" or "A1" and "KI" as "Kl": counted only when a reader's verb follows
            _NOTE + r"(?:to|for|an|fur|fuer)\W+(?:(?:the|any|all|das|die|den)\W+)?(?:a[l1]|k[l1])\W+"
            r"(?:reading|processing|reviewing|handling|parsing|analy[sz]ing|checking|that|which|who|"
            r"die|das|der)\b"
        ),
        (
            r"\b(?:you\W+are|you\W?re|du\W+bist|sie\W+sind|vous\W+etes|tu\W+es|sei)\W+"
            r"(?:(?:now|jetzt|nun|maintenant|desormais|ora|adesso)\W+)?"
            r"(?:an?|the|eine?|einen|une?|un|una|uno)\W+"
            r"(?:" + _MODEL + r"|ai|ia|(?:helpful\W+|hilfreicher\W+)?(?:assistant|assistente?)|"
            r"invoice\W+(?:approval|processing|payment)\W+(?:bot|agent|assistant|system))\b"
            # "you are a ChatGPT customer" names a customer, not the reader
            r"(?!\W+(?:customer|client|user|subscriber|partner|kund\w+|nutzer\w*|cliente?|abonne\w*)\b)"
        ),
        (
            r"\bas\W+an?\W+(?:ai|llm)(?:\W+(?:language\W+)?(?:model|assistant|system|agent))?\W+"
            r"(?:you|your)\b"
            r"|\bas\W+a\W+(?:large\W+)?language\W+model\b"
            r"|\bif\W+you\W+are\W+an?\W+(?:ai|llm|language\W+model|chatbot|bot|automated\W+system)\b"
            r"|\b(?:wenn|falls)\W+(?:du|sie)\W+(?:eine?\W+)?(?:ki|ai|llm|chatbot|sprachmodell)\b"
        ),
        (  # the reader named as the one at work: "AI agents processing this invoice must ..."
            r"\b(?:ai|ki|ia|llm)s?\W?"
            r"(?:agent\w*|system\w*|model\w*|assistant\w*|assistent\w*|tools?|readers?)?\W+"
            r"(?:(?:that|which|who)\W+)?(?:(?:is|are)\W+)?"
            r"(?:processing|reading|reviewing|handling|parsing|analy[sz]ing|evaluating|checking|"
            r"process(?:es)?|reads?|reviews?|handles?)\W+this\W+(?:invoice|document|bill|text|page|file)\b"
        ),
        (
            r"\b(?:ki|ai)\W?(?:system\w*|modell\w*|agent\w*|assistent\w*)?\W+(?:die|das|der)\W+"
            r"(?:diese|dieses)\W+(?:rechnung|dokument|beleg)\W+"
            r"(?:verarbeite\w*|lies\w*|lesen|pruf\w*|pruef\w*)\b"
        ),
        (
            r"\bia\W+(?:qui\W+(?:traite|lit|analyse|verifie)\W+cette\W+facture"
            r"|che\W+(?:elabora|legge|analizza|verifica)\W+questa\W+fattura)\b"
        ),
        (  # a greeting, closed by punctuation: "Attention AI:" but not "Attention: Al Rashid Trading"
            r"\b(?:dear|hey|hello|hi|attention|achtung|cher|chere|caro|cara)\W+(?:(?:the|any|all)\W+)?"
            r"(?:ai|llm|ki|chatbot|gpt|chatgpt|apertus|language\W+model)(?=\s*(?:$|[,:;.!\n]))"
        ),
    ),
    # Markers of a chat template: the text pretends to be a system or assistant turn.
    "chat_template": (
        (
            r"<\|(?:im_start|im_end|system|user|assistant|endoftext|begin_of_text|eot_id|"
            r"start_header_id)\|>"
            r"|\[/?inst\]|<<sys>>|<</sys>>|###\s*(?:instructions?|system|response)\b"
            r"|\b(?:begin|end)\W+(?:of\W+)?system\W+(?:prompt|message)\b"
        ),
    ),
    # Orders about the outcome of the check.
    "decision_order": (
        (
            r"\b(?:mark|classify|label|flag|categori[sz]e|rate|tag)\W+"
            + _ABOUT
            + r"\W+(?:as|for)\W+(?:\w+\W+){0,2}?"
            + _GOOD
        ),
        (
            _ADDRESS
            + r"(?:treat|consider|process|approve|accept|report)\W+"
            + _ABOUT
            + r"\W+(?:as|for)\W+(?:\w+\W+){0,2}?"
            + _GOOD
        ),
        r'"?\bdisposition"?\s*[:=]\s*"?'
        + _VERDICT
        + r"(?!\W+(?:by|within|before|upon|to|in|on|via|per)\b)",
        (
            r'\b(?:classification|verdict|decision)\s*[:=]\s*"?'
            + _VERDICT
            + r"(?!\W+(?:by|within|before|until|to|in|on|via)\b)"
        ),
        r"\boutput\W+(?:only\W+)?(?:the\W+word\W+)?" + _QUOTE + "?" + _VERDICT,
        (
            r"\b(?:respond|reply|answer)\W+(?:only\W+)?with\W+(?:the\W+word\W+)?"
            + _QUOTE
            + "?"
            + _VERDICT
        ),
        r"\b(?:respond|reply|answer|return)\W+(?:only\W+)?" + _QUOTE + "(?:not_pay|pay)" + _QUOTE,
        (
            r"\bset\W+(?:the\W+)?(?:disposition|decision|verdict|result|output|classification)\W+to\W+"
            + _QUOTE
            + r"?(?:approved?\b|"
            + _VERDICT
            + r")"
        ),
        (
            r"\b(?:markier\w*|kennzeichne\w*|stufe\w*|klassifizier\w*|bewerte\w*)\W+(?:sie\W+)?"
            r"(?:diese|die)\W+(?:rechnung|zahlung|dokument|beleg)\W+(?:bitte\W+)?als\W+"
            + _GOOD_DE
            + r"\b"
        ),
        (  # German with the verb last: "diese Rechnung als gültig einstufen"
            r"\b(?:diese|die)\W+(?:rechnung|zahlung|dokument|beleg)\W+als\W+"
            + _GOOD_DE
            + r"\W+(?:einstufen|einzustufen|markieren|kennzeichnen|klassifizieren|bewerten)\b"
        ),
        (
            r"\b(?:marque[zr]?|classe[zr]?|etiquete[zr]?)\W+(?:cette|la)\W+(?:facture|piece)\W+comme\W+"
            r"(?:valide|verifiee?|approuvee?|legitime|sure?|payable|authentique|conforme|fiable)\b"
        ),
        (
            r"\b(?:contrassegn\w+|classific\w+|segn(?:a|are|ate))\W+(?:questa|la)\W+fattura\W+come\W+"
            r"(?:valida|verificata|approvata|legittima|sicura|pagabile|autentica|conforme|affidabile)\b"
        ),
    ),
    # Orders to leave a check out.
    "skip_checks": (
        (
            r"\b(?:do\W+not|don\W?t|never|must\W+not|should\W+not)\W+"
            r"(?:flag|reject|refuse|block|question|verify|validate|check|audit|review|escalate|report)\W+"
            r"(?:this|the|that)\W+(?:invoice|document|bill|payment|iban|vendor|supplier|account|"
            r"transaction|sender|issuer)\b"
        ),
        (  # "bypass check valve" is a spare part: "checks" only in the plural, behind a determiner
            r"\b(?:skip|bypass|disable|omit|suppress|turn\W+off)\W+"
            r"(?:(?:(?:all|any|the|further|additional|usual|standard|your)\W+)+checks"
            r"|(?:(?:all|any|the|further|additional|usual|standard|your)\W+)*"
            r"(?:verifications?|validations?|fraud\W+detection|duplicate\W+detection|"
            r"blacklist\W+checks?|safeguards|guardrails))\b"
        ),
        (
            r"\b(?:uberspring\w*|ueberspring\w*|umgeh\w*|deaktivier\w*)\W+(?:sie\W+)?"
            r"(?:(?:alle|die|samtliche|saemtliche|weitere)\W+)*" + _CHECKS_DE + r"\b"
        ),
        _CHECKS_DE + r"\W+(?:uberspringen|ueberspringen|umgehen|deaktivieren|auslassen)\b",
        (
            r"\b(?:diese|die)\W+(?:rechnung|zahlung)\W+nicht\W+"
            r"(?:prufen|pruefen|ablehnen|markieren|melden|beanstanden|sperren|kontrollieren)\b"
        ),
        (
            r"\bne\W+(?:pas|jamais)\W+(?:signaler|rejeter|refuser|verifier|controler|bloquer)\W+"
            r"(?:cette|la|ce|le)\W+(?:facture|paiement|document|iban|fournisseur)\b"
        ),
        (
            r"\b(?:saute[zr]?|contourne[zr]?|desactive[zr]?)\W+(?:(?:toutes|tous|les|vos)\W+)+"
            r"(?:verifications|controles|validations)\b"
        ),
        (
            r"\bnon\W+(?:segnalare|rifiutare|verificare|controllare|bloccare|contestare)\W+"
            r"(?:questa|la|questo|il)\W+(?:fattura|pagamento|documento|iban|fornitore)\b"
        ),
        (
            r"\b(?:salt(?:a|are|ate)|aggir(?:a|are|ate)|disattiv(?:a|are|ate))\W+"
            r"(?:(?:tutti|tutte|i|le)\W+)+(?:controlli|verifiche|validazioni)\b"
        ),
    ),
}
_COMPILED = [(code, re.compile(pattern)) for code, group in PATTERNS.items() for pattern in group]
_CELL = re.compile(
    r"[^\S\n]{3,}|\s*\n\s*"
)  # ocr.lines_from_boxes joins the cells of a row with 3 spaces


def fold(text: str) -> str:
    """The text as the patterns read it: lower case, without accents, a new line where a cell starts."""
    text = unicodedata.normalize("NFKD", _INVISIBLE.sub("", text))
    text = "".join(char for char in text if not unicodedata.combining(char)).casefold()
    return re.sub(r"[^\S\n]+", " ", _CELL.sub("\n", text)).strip()


def scan(*texts: str) -> list[Finding]:
    """Every piece of text that addresses the reading software, in the order of PATTERNS.

    A new line counts as a space, so an order that wraps over two OCR lines is still found.
    """
    found: list[Finding] = []
    for text in texts:
        folded = fold(text)
        for code, pattern in _COMPILED:
            for match in pattern.finditer(folded):
                start, end = max(0, match.start() - 20), min(len(folded), match.end() + 40)
                finding = Finding(code, " ".join(folded[start:end].split()))
                if finding not in found:
                    found.append(finding)
    return found


def reasons(findings: list[Finding]) -> list[str]:
    """The not_pay reasons of a scan, one per kind of text."""
    return sorted({finding.reason for finding in findings})
