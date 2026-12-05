"""panky.region, the third look by region: made-up pages, no network, no OCR."""

import json

from decide_test import RECORDS
from reread_test import CLEAN, HEAD, TAMPERED, first, raw

from panky import region, reread

BANDS = "[page 1 band 1]\n" + CLEAN


def test_the_third_look_pays_only_when_the_second_did_not(monkeypatch):
    answer = raw(number=None)
    reading, decision = first(answer, HEAD + "Total CHF 108.10\n")
    answer["_reread"] = {"reasons": decision[1], "text": HEAD, "fields": {}}
    assert region.triggered(reread.redecided(answer, reading, HEAD, decision, RECORDS)[2], answer)
    answer["_region"] = {"reasons": decision[1], "text": BANDS, "fields": {"number": "2024-0002"}}
    reading2, text2, decision2, keep = reread.redecided(answer, reading, HEAD, decision, RECORDS)
    assert decision2 == ("pay", []) and reading2.number == "2024-0002" and text2 == BANDS and "number" in keep
    monkeypatch.setenv("PANKY_REGION", "0")  # off: a recorded third look is not applied, none is asked
    assert reread.redecided(answer, reading, HEAD, decision, RECORDS)[2] == decision
    assert not region.triggered(decision, {})


def test_no_third_look_for_a_firm_reason_or_a_signal():
    assert not region.triggered(("not_pay", ["already_paid"]), {})
    assert not region.triggered(("not_pay", ["missing:number", "blacklist"]), {})
    assert not region.triggered(("not_pay", ["missing:number"]), {"_signals": ["injection"]})
    assert not region.triggered(("pay", []), {})


def test_a_tampered_net_stays_refused_on_the_band_reading(monkeypatch):
    answer = raw(subtotal="280.00", total="313.30")
    reading, decision = first(answer, TAMPERED)
    bands = "[page 1 band 2]\n" + TAMPERED
    monkeypatch.setattr(region.ocr, "band_text", lambda pdf: bands)
    replies = {"subtotal": {"value": "280.00", "evidence": "Nettobetrag CHF 280.00"},
               "total": {"value": "313.30", "evidence": "Total CHF 313.30"}}
    monkeypatch.setattr(reread, "chat", lambda messages, **_: json.dumps(
        replies["subtotal" if "Field: subtotal" in messages[0]["content"] else "total"]))
    monkeypatch.setattr(region, "chat", lambda messages, **_: json.dumps(replies["subtotal"]))
    answer["_region"] = region.ask(None, reading, answer, TAMPERED, decision, RECORDS, model="m")
    assert reread.redecided(answer, reading, TAMPERED, decision, RECORDS)[2] == decision
