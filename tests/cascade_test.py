import copy
import itertools
import json

from panky import agreement, second_opinion, vision_codes
from panky.cascade import answer, why_more

FULL = {
    "number": "2025-0012",
    "issued_on": "2025-03-01",
    "due_on": "2025-03-31",
    "currency": "CHF",
    "issuer": {
        "name": "Brunneer Repairs AG",
        "address": {"street": "Rue de l'Usine", "house_number": "4", "zip": "1200", "city": "Genève", "country": "CH"},
        "uid": "CHE-116.281.710",
    },
    "subtotal": 100.0,
    "total": 108.1,
    "payment": {"iban": "CH9300762011623852957", "reference": None},
}


def row(invoice="a", disposition="pay", **changes):
    x = copy.deepcopy(FULL)
    for key, value in changes.items():
        if key in ("city", "zip"):
            x["issuer"]["address"][key] = value
        elif key == "reference":
            x["payment"]["reference"] = value
        else:
            x[key] = value
    return {"id": invoice, "extraction": json.dumps(x, ensure_ascii=False), "disposition": disposition}


def test_a_clean_pay_that_the_vision_reading_confirms_needs_no_more_readings():
    assert why_more(row(), [], row()) == []
    assert why_more(row(disposition="not_pay"), ["blacklist"], row()) == []  # a firm refusal stands anyway


def test_each_case_in_which_the_small_readings_can_change_the_answer():
    assert why_more(row(disposition="not_pay"), ["missing:uid"], row()) == ["reading_refusal"]
    assert why_more(row(reference="RF00000000000000"), [], row()) == ["reference_check"]
    assert why_more(row(due_on="2025-03-29"), [], row()) == ["dates"]
    assert why_more(row(due_on=None), [], row()) == ["dates", "empty_field"]
    assert why_more(row(city=None), [], row()) == ["empty_address"]
    assert why_more(row(), [], row(number="2025-0021")) == ["agreement"]


def full_pipeline(first, second, third, vision):
    """C12's steps as the Makefile runs them, on one invoice."""
    (r1, s1), (r2, s2), (r3, s3) = first, second, third
    base, _ = second_opinion.combine([r1], {"a": s1}, [r2], {"a": s2}, ([r3], {"a": s3}))
    agreed, _ = agreement.agreed(base, [[r1], [r2], [r3], [vision]])
    return vision_codes.combine(agreed, [vision])[0]


def test_the_cascade_gives_the_full_pipelines_answer_and_asks_for_more_only_when_needed():
    readings = [
        (row(), []),
        (row(disposition="not_pay"), ["missing:uid"]),
        (row(number="2025-0021"), []),
        (row(due_on="2025-03-29"), []),
        (row(reference="RF00000000000000"), []),
        (row(currency=None), []),
        (row(city=None, zip="1201"), []),
        (row(disposition="not_pay"), ["blacklist"]),
    ]
    for first, second, third in itertools.product(readings, repeat=3):
        for vision, _ in readings[:3]:
            calls = []

            def more(second=second, third=third, calls=calls):
                calls.append(1)
                return [second, third]

            got, why = answer(first, vision, more)
            assert got == full_pipeline(first, second, third, vision)
            assert bool(calls) == bool(why)
