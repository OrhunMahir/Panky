"""The demo site: finding a value on the page, and the words for a decision."""

import io
import re
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import ask
import drafts
import mistakes
import payments
import people
import repaint
import repaint
import results
import translate
import tricks
import words
from openpyxl import load_workbook
from PIL import Image, ImageDraw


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
    assert results.tags(reasons) == ["Wrong VAT"]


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
    used |= set(tricks.TRICKS.values()) | set(ask.DUE.values()) | {p[1] for p in ask.PILES.values()}
    used |= {*drafts.PROBLEMS.values(), *people.ACTIONS.values(), *people.ROLES.values()}
    used |= {name for name, _ in mistakes.FIELDS.values()}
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
    honest = drafts.emails(RESULT | {"reasons": ["missing:iban"]}, "de")
    assert [text["language"] for text in honest] == ["de", "en"]
    start = "Ich kann Ihre Rechnung 00045 noch nicht bezahlen, weil die IBAN fehlt."
    assert start in honest[0]["text"]
    assert drafts.emails(RESULT | {"reasons": ["missing:iban", "injection:x"]}, "de") == []


def test_a_vendor_who_writes_in_another_language_gets_an_english_email():
    unnumbered = {
        "extraction": RESULT["extraction"] | {"number": None},
        "reasons": ["missing:number"],
    }
    assert [text["language"] for text in drafts.emails(RESULT | unnumbered, "unknown")] == ["en"]


def test_only_the_accountant_can_pay_what_was_refused():
    refused, ready_to_pay = {"disposition": "not_pay"}, {"disposition": "pay"}
    question = {"disposition": "ask", "by": "worker"}
    answer = {"disposition": "pay", "by": "accountant"}
    assert people.choices("worker", refused, None) == ["not_pay", "ask"]
    assert people.choices("accountant", refused, None) == ["not_pay", "pay"]
    assert people.choices("accountant", ready_to_pay, None) == ["not_pay"]
    assert people.choices("accountant", ready_to_pay, question) == ["not_pay", "pay"]
    assert people.choices("worker", refused, question) == [""]  # take it back
    assert people.choices("worker", refused, answer) == []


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
    assert [line[start:end] for start, end in places] == ["30", "CHF 1'200.50"]
    assert translate.same_values(key, "{2} due in {1} days")
    assert not translate.same_values(key, "{2} due in 60 days")
    known = {"de-en": {key: "{2} due in {1} days"}}
    monkeypatch.setattr(translate, "translations", lambda: known)
    assert translate.translated(line, (), "de", "en") == "{2} due in {1} days"
    assert translate.translated("Zwischensumme", (), "de", "en") == "Subtotal"
    assert translate.translated("CH-4052 Basel", (), "de", "en") is None


def test_codes_and_currencies_are_never_translated():
    for line, key in {
        "3D measurement report": "{1} measurement report",
        "Messing CuZn39Pb3": "Messing {1}",
        "12pcs": "{1}pcs",
        "Price Fr.": "Price {1}",
        "Totale €": "Totale {1}",
        "270.00 Fr.": "{1}",
    }.items():
        assert translate.template(line)[0] == key
    assert not translate.same_values("Price {1}", "Prix € {1}")


def test_a_translation_does_not_make_up_vat():
    assert not translate.same_values("Summe {1}", "Total {1} MWST")
    assert translate.same_values("Total HT {1}", "Total excl. VAT {1}")
    assert translate.same_values("N° IDE: {1}", "VAT ID: {1}")
    assert translate.fixed("Total {1}", "de", "it") == "Totale {1}"


def test_usual_words_have_one_translation():
    line = "07.05.2025 · Bolla n. LS-941675"
    assert translate.translated(line, (), "it", "en") == "{1} · Delivery note no. {2}"
    assert translate.translated("Qty.", (), "en", "de") == "Menge"
    assert translate.translated(" LS", (), "en", "de") is None


def test_a_translated_line_leaves_its_neighbours_alone():
    page = Image.new("RGB", (400, 100), "white")
    draw = ImageDraw.Draw(page)
    draw.text((20, 40), "1.00", "black", repaint.font(20))
    draw.text((70, 40), "Unit", "black", repaint.font(20))
    before = page.crop((0, 0, 60, 100)).tobytes()

    def box(text, left, right):
        corners = [[left, 0.38], [right, 0.38], [right, 0.68], [left, 0.68]]
        return {"text": text, "corners": corners}

    boxes = [box("1.00", 0.045, 0.165), box("Unit", 0.14, 0.28)]  # they overlap, as OCR boxes do
    old = page.copy()
    repaint.paint(page, {}, boxes, "en", "de")
    assert page.tobytes() != old.tobytes()
    assert page.crop((0, 0, 60, 100)).tobytes() == before


def test_lines_of_a_new_invoice_are_translated_when_it_is_opened(monkeypatch, tmp_path):
    known = {}
    monkeypatch.setattr(translate, "translations", lambda: known)
    monkeypatch.setattr(translate, "LEARNED", tmp_path / "learned.json")
    monkeypatch.setenv("LLM_API_KEY", "test")
    asked = []

    def answer(lines, source, target):
        asked.extend(lines)
        return {"Gartenpflege {1}": "Garden care {1}"}

    monkeypatch.setattr(translate, "translate_batch", answer)
    page = [{"text": "Gartenpflege 2026"}, {"text": "Menge"}, {"text": "CHF 12.50"}]
    assert translate.learn(page, (), "de", "en")
    assert translate.learn(page, (), "de", "en")
    assert asked == ["Gartenpflege {1}"]  # only what is new, and once
    assert translate.translated("Gartenpflege 2026", (), "de", "en") == "Garden care {1}"

    def down(lines, source, target):
        raise OSError

    monkeypatch.setattr(translate, "translate_batch", down)
    monkeypatch.setattr(translate, "_pause", {"until": 0.0})
    assert not translate.learn([{"text": "Winterdienst"}], (), "de", "en")
    assert translate.translated("Winterdienst", (), "de", "en") is None


def ready(number, iban="CH93 0076 2011 6238 5295 7", reference=None, currency="CHF", **more):
    address = {
        "street": "Weg",
        "house_number": "1",
        "zip": "4052",
        "city": "Basel",
        "country": "CH",
    }
    extraction = {
        "number": number,
        "issued_on": "2026-11-01",
        "due_on": "2026-12-13",  # a Sunday
        "subtotal": None,
        "total": 100.1,
        "currency": currency,
        "issuer": {"name": "=Müller & Söhne", "uid": "CHE-116.281.710", "address": address},
        "payment": {"iban": iban, "reference": reference},
    }
    return {"id": f"doc-{number}", "reasons": [], "extraction": extraction | more}


def test_the_bank_file_holds_what_is_ready_and_nothing_twice():
    qr = ready("1", "CH44 3199 9123 0008 8901 2", "210000000003139471430009017")
    sepa = ready("2", "DE89 3704 0044 0532 0130 00", "RF18 5390 0754 7034", "EUR")
    by_hand = [
        ready("3", "CH44 3199 9123 0008 8901 2"),  # this account needs a QR reference
        ready("4", "CH93 0076 2011 6238 5295 8"),  # wrong check digits
        ready("5", total=None),
        ready("1"),  # the vendor and number of the first
    ]
    chosen, left = payments.sort_out([qr, sepa, *by_hand])
    assert chosen == [qr, sepa]
    assert [result for result, _ in left] == by_hand
    account = payments.account_to_pay_from("CH93 0076 2011 6238 5295 7")
    xml = payments.bank_file(chosen, account, "PANKY-1", datetime(2026, 12, 4, 20)).decode()
    for part in (
        "<NbOfTxs>2</NbOfTxs>",
        "<CtrlSum>200.20</CtrlSum>",
        "<Dt>2026-12-11</Dt>",  # the Friday before
        "<Prtry>QRR</Prtry>",
        "<Cd>SCOR</Cd>",
        "<Ref>RF18539007547034</Ref>",
        "Müller &amp; Söhne",
    ):
        assert part in xml
    assert xml.count("<Cd>SEPA</Cd>") == 1
    assert payments.account_to_pay_from("CH44 3199 9123 0008 8901 2") is None


def test_the_bank_gets_the_vendor_without_typos_but_never_another_name(monkeypatch, tmp_path):
    monkeypatch.setattr(results, "RECORDS", tmp_path / "none.sqlite")
    chosen = [ready(number) for number in "1234"]
    for result, name in zip(chosen, ("ofer AG", "Hofer AG", "Hofer AG", "Evil Ltd"), strict=True):
        result["extraction"]["issuer"]["name"] = name
    names = [payee["name"] for payee in payments.payees(chosen).values()]
    assert names == ["Hofer AG", "Hofer AG", "Hofer AG", "Evil Ltd"]


def test_what_is_overdue_is_paid_on_the_next_working_day():
    late = ready("1", due_on="2026-01-01")
    assert payments.pay_on(late, date(2026, 12, 4)) == date(2026, 12, 4)
    assert payments.pay_on(late, date(2026, 12, 5)) == date(2026, 12, 7)


def test_the_excel_list_runs_no_formula_and_keeps_long_numbers():
    reference = "210000000003139471430009017"
    content = payments.excel_list([ready("007", reference=reference)], date(2026, 12, 4))
    row = load_workbook(io.BytesIO(content)).active[2]
    assert (row[0].value, row[0].data_type) == ("=Müller & Söhne", "s")
    assert (row[2].value, row[10].value) == ("007", reference)


def test_a_person_checks_what_was_not_found_but_not_what_is_wrong():
    assert results.is_unsure(["missing:iban"])
    assert not results.is_unsure(["missing:iban", "blacklist"])
    assert not results.is_unsure([])
    assert results.tags(["missing:uid", "vat"]) == ["Wrong VAT"]
    assert results.tags(["missing:uid"]) == ["No company number"]


def test_on_a_tilted_photo_the_words_of_a_column_start_at_the_same_place_again():
    def lying(x: float, y: float) -> list[list[float]]:  # on a page that is turned by 3 degrees
        corners = [(x, y), (x + 0.3, y), (x + 0.3, y + 0.01), (x, y + 0.01)]
        return [[a - 0.052 * (b - 0.5), b + 0.052 * (a - 0.5)] for a, b in corners]

    boxes = [{"text": "Erdgas", "corners": lying(0.2, 0.1 * n)} for n in range(1, 10)]
    starts = [box["corners"][0][0] for box in repaint.level(boxes, (1000, 1000))]
    assert boxes[0]["corners"][0][0] - boxes[-1]["corners"][0][0] > 0.04
    assert max(starts) - min(starts) < 0.002
