"""The demo site: finding a value on the page, and the words for a decision."""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import drafts
import results
import translate
import tricks
import words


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


def test_every_text_of_the_site_is_there_in_all_languages():
    app = Path(results.__file__).parent
    code = "".join(
        p.read_text(encoding="utf-8") for p in [*app.glob("*.py"), *app.glob("templates/*")]
    )
    used = {text for _, text in re.findall(r"""\bt\(\s*(["'])(.+?)\1\s*[,)]""", code)}
    used |= {*results.EXPLANATIONS.values(), *results.TAGS.values(), *results.CHECKS}
    used |= set(tricks.TRICKS.values())
    used |= {*drafts.PROBLEMS.values(), *drafts.SUSPICIONS.values()}
    assert len(used) > 80
    assert used - set(words.WORDS) == set()
    for english, others in words.WORDS.items():
        fields = re.findall(r"{\w+}", english)
        assert all(sorted(re.findall(r"{\w+}", o)) == sorted(fields) for o in others), english


RESULT = {
    "extraction": {
        "number": "00045",
        "issued_on": "2026-01-21",
        "subtotal": None,
        "total": 1500.0,
        "currency": "CHF",
        "issuer": {"name": "Muster AG", "uid": None},
        "payment": {"iban": None},
    }
}


def test_the_email_is_in_the_language_of_the_vendor_but_a_possible_fraudster_gets_none():
    honest = drafts.email(RESULT | {"reasons": ["missing:iban"]}, "de")
    assert [text["language"] for text in honest["texts"]] == ["de", "en"]
    start = "Ich kann Ihre Rechnung 00045 noch nicht bezahlen, weil die IBAN fehlt."
    assert start in honest["texts"][0]["text"]
    fraud = drafts.email(RESULT | {"reasons": ["missing:iban", "injection:x"]}, "de")
    assert fraud["fraud"] and [text["language"] for text in fraud["texts"]] == ["en"]


def test_only_words_are_translated_and_values_keep_their_place(monkeypatch):
    names = ("Muster AG", "Dorfweg")
    assert (
        translate.template("RÉF. DE PAIEMENT: RF88 4405 3299 9789", names)[0]
        == "RÉF. DE PAIEMENT: {1}"
    )
    assert (
        translate.template("Muster AG · Dorfweg 3 · UID: CHE-123.456.789", names)[0]
        == "{1} · UID: {2}"
    )
    line = "Zahlbar innert 30 Tagen: CHF 1'200.50"
    key, places = translate.template(line)
    assert [line[start:end] for start, end in places] == ["30", "1'200.50"]
    assert translate.same_numbers(key, "CHF {2} due in {1} days")
    assert not translate.same_numbers(key, "CHF {2} due in 60 days")
    known = {"de-en": {key: "CHF {2} due in {1} days"}}
    monkeypatch.setattr(translate, "translations", lambda: known)
    assert translate.translated(line, (), "de", "en") == "CHF {2} due in {1} days"
    assert translate.translated("Zwischensumme", (), "de", "en") == "Subtotal"
    assert translate.translated("CH-4052 Basel", (), "de", "en") is None
