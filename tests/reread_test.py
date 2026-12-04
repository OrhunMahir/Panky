"""panky.reread, the second look before a refusal for a reading problem: made-up pages, no network, no OCR."""

import json

from decide_test import IBAN_A, RECORDS

from panky import reread
from panky.decide import decide_all

HEAD = "Alpha AG CHE-111.222.333\nIBAN CH93 0076 2011 6238 5295 7\n"
CLEAN = HEAD + "Rechnung Nr. 2024-0002\nNetto CHF 100.00\nMWST 8.1% 100.00 8.10\nTotal CHF 108.10\n"
# PR 48 review: the printed net (280.00) is not the sum of the rate bases (100 + 200), gross 313.30
TAMPERED = HEAD + ("Rechnung Nr. 2024-0002\nNettobetrag CHF 280.00\nMWST 8.1% auf 100.00 8.10\n"
                   "MWST 2.6% auf 200.00 5.20\nTotal CHF 313.30\n")


def raw(**fields) -> dict:
    base = {"number": "2024-0002", "issuer_name": "Alpha AG", "issuer_uid": "CHE-111.222.333", "iban": IBAN_A,
            "subtotal": "100.00", "total": "108.10", "currency": "CHF"}
    return {**base, **fields}


def first(answer: dict, text: str):
    reading = reread.to_extraction(answer)
    return reading, decide_all([(reading, text)], RECORDS)[0]


def test_only_reading_reasons_trigger_a_second_look():
    assert reread.triggered(["missing:number"], {})
    assert reread.triggered(["missing:total", "vat_implausible"], {})
    for firm in (["blacklist"], ["already_paid"], ["unknown_vendor"], ["iban_differs_from_records"],
                 ["missing:number", "already_paid"], ["missing:iban", "iban_checksum"]):
        assert not reread.triggered(firm, {})
    assert not reread.triggered(["missing:number"], {"_signals": ["vat_mismatch"]})
    assert not reread.triggered([], {})


def test_an_answer_counts_only_with_its_span_in_the_second_reading():
    assert reread.supported("number", "2024-0002", "Rechnung Nr. 2024-0002", CLEAN)
    assert not reread.supported("number", "2024-0002", "Invoice 2024-0002", CLEAN)  # span not printed
    assert not reread.supported("subtotal", "300.00", "Nettobetrag CHF 280.00", TAMPERED)  # value not in span
    assert reread.supported("total", "108.10", "Total CHF 108.10", CLEAN)


def test_a_number_found_in_the_second_reading_pays():
    answer = raw(number=None)
    reading, decision = first(answer, HEAD + "Total CHF 108.10\n")
    assert decision == ("not_pay", ["missing:number"])
    answer["_reread"] = {"text": CLEAN, "fields": {"number": "2024-0002"}}
    reading2, _, decision2, keep = reread.redecided(answer, reading, HEAD, decision, RECORDS)
    assert decision2 == ("pay", []) and reading2.number == "2024-0002" and "number" in keep


def test_a_tampered_net_stays_refused(monkeypatch):
    answer = raw(subtotal="280.00", total="313.30")
    reading, decision = first(answer, TAMPERED)
    assert decision[0] == "not_pay" and reread.triggered(decision[1], answer)
    monkeypatch.setattr(reread.ocr, "view_text", lambda pdf: TAMPERED)
    replies = {"subtotal": {"value": "280.00", "evidence": "Nettobetrag CHF 280.00"},
               "total": {"value": "313.30", "evidence": "Total CHF 313.30"}}
    monkeypatch.setattr(reread, "chat", lambda messages, **_: json.dumps(
        replies["subtotal" if "Field: subtotal" in messages[0]["content"] else "total"]))
    answer["_reread"] = reread.ask(None, reading, answer, TAMPERED, decision[1], model="m")
    assert answer["_reread"]["fields"] == {}  # the second reading confirms the first
    assert reread.redecided(answer, reading, TAMPERED, decision, RECORDS)[2] == decision
    # even a value forced into the reading cannot pay it: the printed VAT does not add up
    answer["_reread"]["fields"] = {"subtotal": "280.00"}
    assert reread.redecided(answer, reading, TAMPERED, decision, RECORDS)[2] == decision


def test_a_blank_number_the_second_reading_cannot_find_stays_refused(monkeypatch):
    page = HEAD + "Netto CHF 100.00\nMWST 8.1% 100.00 8.10\nTotal CHF 108.10\n"
    answer = raw(number=None)
    reading, decision = first(answer, page)
    monkeypatch.setattr(reread.ocr, "view_text", lambda pdf: page)
    monkeypatch.setattr(reread, "chat", lambda messages, **_: json.dumps({"value": "2024-0003",
                                                                          "evidence": "Rechnung Nr. 2024-0003"}))
    answer["_reread"] = reread.ask(None, reading, answer, page, decision[1], model="m")
    assert answer["_reread"]["fields"] == {}  # an invented number is not in the second reading
    assert reread.redecided(answer, reading, page, decision, RECORDS)[2] == ("not_pay", ["missing:number"])


def test_the_total_line_read_again_as_the_net_does_not_pay():
    page = HEAD + "Rechnung Nr. 2024-0002\nTotal CHF 108.10\n"
    answer = raw(subtotal="10.00", total="108.10")
    reading, decision = first(answer, page)
    assert decision[0] == "not_pay"
    answer["_reread"] = {"text": page, "fields": {"subtotal": "CHF 108.10"}}
    assert reread.redecided(answer, reading, page, decision, RECORDS)[2] == decision


def test_a_delivery_note_number_is_not_taken_for_the_invoice_number():
    page = HEAD + "Lieferschein-Nr.   2024-0007\nTotal CHF 108.10\n"
    assert not reread.supported("number", "2024-0007", "Lieferschein-Nr.   2024-0007", page)
    assert reread.supported("number", "2024-0007", "Rechnung Nr. 2024-0007", "Rechnung Nr. 2024-0007")
