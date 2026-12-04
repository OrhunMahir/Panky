"""The decision rules of panky.decide, on made-up records: no data files, no network."""

from panky.decide import Records, decide, decide_all, iban_valid
from utils.models import InvoiceExtraction

IBAN_A = "CH9300762011623852957"  # valid check digits
IBAN_B = "CH5604835012345678009"  # valid check digits
IBAN_C = "CH4431999123000889012"  # valid check digits
RECORDS = Records(
    vendors=[
        {"vendor_key": 1, "uid": "CHE-111.222.333", "name": "Alpha AG", "iban": IBAN_A},
        {"vendor_key": 2, "uid": "CHE-444.555.666", "name": "Beta GmbH", "iban": None},
    ],
    blacklist=[{"name": "Shady SA", "uid": "CHE-999.888.777", "iban": IBAN_B, "reason": "fraud"}],
    paid={(1, "2024-0001")},
)


def invoice(uid="CHE-111.222.333", iban=IBAN_A, number="2024-0002", subtotal=100.0, total=108.1):
    return InvoiceExtraction.model_validate(
        {
            "number": number,
            "subtotal": subtotal,
            "total": total,
            "issuer": {"name": "Alpha AG", "uid": uid},
            "payment": {"iban": iban},
        }
    )


def test_a_clean_invoice_of_a_known_vendor_is_paid():
    assert iban_valid(IBAN_A) and iban_valid(IBAN_B) and iban_valid(IBAN_C)
    assert decide(invoice(), RECORDS) == ("pay", [])


def test_each_defect_gives_its_reason():
    cases = {
        "unknown_vendor": invoice(uid="CHE-123.123.123"),
        "missing:uid": invoice(uid=None),
        "missing:total": invoice(total=None),
        "iban_checksum": invoice(iban="CH9300762011623852958"),
        "iban_differs_from_records": invoice(iban=IBAN_B),
        "already_paid": invoice(number=" 2024-0001"),
        "vat_implausible": invoice(total=120.0),
        "blacklist": invoice(uid="CHE-999.888.777"),
    }
    for reason, x in cases.items():
        disposition, reasons = decide(x, RECORDS)
        assert disposition == "not_pay" and reason in reasons, (reason, reasons)


def test_the_printed_uid_and_iban_win_over_the_models_misread():
    misread = invoice(uid="CHE-111.222.338", iban="CH9300762011623852951")
    text = "Alpha AG  UID CHE-111.222.333 MWST\nIBAN CH93 0076 2011 6238 5295 7\nClient CHE-030.006.295\nTotal CHF 108.10"
    assert decide(misread, RECORDS)[0] == "not_pay"
    assert decide(misread, RECORDS, text) == ("pay", [])


def test_an_rf_reference_is_not_taken_for_a_missing_iban():
    reasons = decide(invoice(iban=None), RECORDS, "Referenz RF88440532999789\nCHE-111.222.333")[1]
    assert "missing:iban" in reasons


def test_the_batch_refuses_an_iban_that_differs_from_the_vendors_usual_one():
    beta = [invoice(uid="CHE-444.555.666", iban=IBAN_A, number=f"2024-000{n}") for n in range(3)]
    odd = invoice(uid="CHE-444.555.666", iban=IBAN_C, number="2024-0009")
    results = decide_all([(x, "") for x in [*beta, odd]] + [(None, "")], RECORDS)
    assert [d for d, _ in results] == ["pay", "pay", "pay", "not_pay", "not_pay"]
    assert results[3][1] == ["iban_differs_from_records:usual"] and results[4][1] == ["unreadable"]


def test_a_total_the_page_does_not_print_counts_as_missing():
    page = "Alpha AG CHE-111.222.333\nIBAN CH93 0076 2011 6238 5295 7\nNet 100.00  VAT 8.10"
    assert "missing:total" in decide(invoice(), RECORDS, page)[1]
    assert decide(invoice(), RECORDS, page + "\nTotal CHF 108.10") == ("pay", [])


def test_a_vat_amount_taken_for_the_net_is_corrected():
    assert decide(invoice(subtotal=8.1, total=108.1), RECORDS) == ("pay", [])


PAGE = "Alpha AG CHE-111.222.333\nIBAN CH93 0076 2011 6238 5295 7\n"


def test_printed_vat_lines_that_do_not_add_up_refuse():
    vat_not_added = PAGE + "Net 100.00\nMWST 8.1% 100.00 8.10\nTotal CHF 100.00"
    assert decide(invoice(total=100.0), RECORDS, vat_not_added)[1] == [
        "vat_implausible:printed_vat"
    ]
    consistent = PAGE + "Net 100.00\nMWST 8.1% 100.00 8.10\nTotal CHF 108.10"
    assert decide(invoice(), RECORDS, consistent) == ("pay", [])


def test_a_total_one_digit_short_of_a_printed_amount_is_a_misread():
    page = PAGE + "Net 12'140.00\nMWST 8.1% 12'140.00 983.34\nTotal CHF 13'123.34"
    assert decide(invoice(subtotal=12140.0, total=13123.3), RECORDS, page) == ("pay", [])


def test_a_shapeless_invoice_number_is_taken_from_the_page_or_missing():
    page = PAGE + "Total CHF 108.10\n"
    delivery_note = invoice(number="BL237537")
    assert decide(delivery_note, RECORDS, page + "Rechnung Nr. 2024-0007") == ("pay", [])
    assert decide(delivery_note, RECORDS, page)[1] == ["missing:number"]
    assert decide(invoice(number="2024-0007"), RECORDS, page) == (
        "pay",
        [],
    )  # a shaped reading stays
