"""The demo site: finding a value on the page, and the words for a decision."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import results


def boxes(*texts):
    return [{"text": text, "corners": [[0, 0]] * 4} for text in texts]


def test_finds_a_value_however_it_is_printed():
    page = boxes(
        "Total CHF 1'129'224.00", "AMOUNT DUE CHF 29’224.00", "IBAN CH49 3012 6236 3619 7034 1"
    )
    assert results.find_on_page(["29224.00"], page) == [page[1]]
    assert results.find_on_page(["CH4930126236361970341"], page) == [page[2]]
    assert results.find_on_page(["00045"], page) == []


def test_a_check_that_could_not_run_is_not_shown_as_passed():
    rows = dict(results.check_rows(["unknown_vendor"]))
    assert rows["Vendor is in our records"] == "failed"
    assert rows["Not already paid"] == "not checked"
    assert rows["VAT is plausible"] == "passed"


def test_tags_and_explanations_appear_once():
    reasons = ["vat_implausible", "vat:total_not_subtotal_plus_vat", "missing:total"]
    assert results.tags(reasons) == ["Wrong VAT", "No total"]


def test_marks_the_digit_that_differs_from_our_records():
    extraction = {"issuer": {"uid": "CHE-261.595.751"}, "payment": {"iban": None}}
    marked = results.mark_wrong_digits("On file for this name: CHE-261.535.751", extraction)
    assert "".join(text for text, _ in marked) == "On file for this name: CHE-261.535.751"
    assert [text for text, wrong in marked if wrong] == ["3"]
    other = results.mark_wrong_digits("On file for this name: CHE-795.122.289", extraction)
    assert not any(wrong for _, wrong in other)
