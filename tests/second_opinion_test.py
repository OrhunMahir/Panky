import json

import pytest

from panky.second_opinion import combine, reading_only


def row(invoice, disposition, number="2024-0001"):
    return {"id": invoice, "extraction": f'{{"number": "{number}"}}', "disposition": disposition}


def test_only_reading_reasons_can_be_overruled():
    assert reading_only(["missing:number", "vat_implausible:printed_vat"])
    assert not reading_only(["iban_checksum"]) and not reading_only(["vat_implausible:net_as_total"])
    assert not reading_only(["missing:number", "already_paid"])
    assert not reading_only([])  # nothing to overrule


def test_the_second_reading_pays_what_the_first_refused_for_reading_only():
    first = [row("a", "not_pay"), row("b", "not_pay"), row("c", "pay"), row("d", "not_pay")]
    second = [row("a", "pay", "S"), row("b", "pay", "S"), row("c", "not_pay", "S"), row("d", "pay", "S")]
    rows, taken = combine(
        first, {"a": ["missing:number"], "b": ["missing:number", "blacklist"], "c": [], "d": ["missing:total"]},
        second, {"a": [], "b": [], "c": ["missing:uid"], "d": ["qr:iban_not_printed"]})
    assert taken == ["a"]
    assert [r["disposition"] for r in rows] == ["pay", "not_pay", "pay", "not_pay"]
    assert rows[0] is second[0]  # fields and decision of the reading that passed every check
    assert rows[2] is first[2]  # the second opinion never refuses what the first run pays


def test_the_runs_must_answer_the_same_invoices():
    with pytest.raises(ValueError):
        combine([row("a", "pay")], {}, [row("b", "pay")], {})


def test_a_reference_that_fails_its_check_digit_gives_way_to_one_that_passes():
    good, bad = "RF18539007547034", "RF18539007547035"

    def with_reference(invoice, reference):
        extraction = json.dumps({"number": "1", "payment": {"iban": None, "reference": reference}}, separators=(",", ":"))
        return {"id": invoice, "extraction": extraction, "disposition": "not_pay"}

    first, second = [with_reference("a", bad), with_reference("b", good)], [with_reference("a", good), with_reference("b", bad)]
    rows, taken = combine(first, {"a": ["blacklist"], "b": ["blacklist"]}, second, {"a": [], "b": []})
    assert taken == [] and good in rows[0]["extraction"] and bad not in rows[0]["extraction"]
    assert rows[1] is first[1]  # a reference that passes is never replaced
