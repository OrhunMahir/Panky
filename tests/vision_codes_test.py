import json

import pytest

from panky.vision_codes import combine, merged

BASE = {
    "number": "0012/2025",
    "issued_on": "2025-03-01",
    "due_on": "2025-03-31",
    "currency": "CHF",
    "issuer": {
        "name": "Brunneer Repairs AG",
        "address": {"street": "Rue de l'Usine", "house_number": "4", "zip": "1200", "city": "Lugnao", "country": "CH"},
        "uid": None,
    },
    "subtotal": 100.0,
    "total": None,
    "payment": {"iban": "CH93007620116238529G7", "reference": "RF36213034621231"},
}
VISION = {
    "number": "0012/2025",
    "issued_on": "2025-02-20",
    "due_on": "2025-03-31",
    "currency": "CHF",
    "issuer": {
        "name": "Brunner Repairs AG",
        "address": {"street": "Rue de l’Usine", "house_number": "4a", "zip": "1200", "city": "Lugano", "country": "CH"},
        "uid": "CHE-116.281.710",
    },
    "subtotal": 110.0,
    "total": 118.91,
    "payment": {"iban": "CH9300762011623852957", "reference": "RF36213034621232"},
}


def test_codes_and_amounts_come_from_the_vision_reading_names_and_dates_do_not():
    answer = merged(BASE, VISION)
    assert answer["payment"]["iban"] == "CH9300762011623852957"  # check digit right: taken
    assert answer["subtotal"] == 110.0 and answer["issuer"]["address"]["house_number"] == "4a"
    assert answer["issuer"]["name"] == "Brunneer Repairs AG"  # the printed typo stays
    assert answer["issuer"]["address"]["city"] == "Lugnao" and answer["issuer"]["address"]["street"] == "Rue de l'Usine"
    assert answer["issued_on"] == "2025-03-01"  # which printed date counts is the base's call


def test_an_empty_field_stays_empty_and_a_failing_check_digit_is_not_taken():
    answer = merged(BASE, VISION)
    assert answer["total"] is None and answer["issuer"]["uid"] is None  # never filled: the field may be hidden
    assert answer["payment"]["reference"] == "RF36213034621231"  # the vision reading's reference fails its check


def test_the_decision_and_the_order_are_the_base_runs():
    base = [{"id": "b", "extraction": json.dumps(BASE), "disposition": "not_pay"},
            {"id": "a", "extraction": json.dumps(BASE), "disposition": "pay"}]
    vision = [{"id": "a", "extraction": json.dumps(VISION), "disposition": "not_pay"},
              {"id": "b", "extraction": json.dumps(VISION), "disposition": "pay"}]
    rows = combine(base, vision)
    assert [(r["id"], r["disposition"]) for r in rows] == [("b", "not_pay"), ("a", "pay")]
    with pytest.raises(ValueError):
        combine(base, vision[:1])


def test_dates_come_from_the_vision_reading_only_when_the_base_breaks_the_payment_terms_and_it_keeps_them():
    # the base is due 44 days after its date, which no invoice is; the vision reading is due 30 days after
    broken = BASE | {"issued_on": "2024-03-01", "due_on": "2024-04-14"}
    kept = VISION | {"issued_on": "2024-03-15", "due_on": "2024-04-14"}
    answer = merged(broken, kept)
    assert (answer["issued_on"], answer["due_on"]) == ("2024-03-15", "2024-04-14")
    # the base keeps the terms: its dates stay, whatever the vision reading says
    assert merged(BASE, kept)["issued_on"] == BASE["issued_on"]
    # the vision reading breaks them too, or the base has no date: nothing is taken
    assert merged(broken, VISION | {"issued_on": "2024-03-02", "due_on": "2024-04-14"})["issued_on"] == "2024-03-01"
    assert merged(broken | {"due_on": None}, kept)["due_on"] is None
    # candidates C10 and C11 were built without the rule
    assert merged(broken, kept, dates=False)["issued_on"] == "2024-03-01"
