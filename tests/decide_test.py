"""The decision rules of panky.decide, on made-up records: no data files, no network."""

from datetime import date

from panky.decide import (
    Records,
    checked,
    closed_name,
    legal_form_case,
    corrected,
    decide,
    decide_all,
    iban_valid,
    invoice_date,
    invoice_number,
    printed_city,
    printed_postcode,
    summed_net,
    term_dates,
    whole_reference,
)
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
    text = (
        "Alpha AG  UID CHE-111.222.333 MWST\nIBAN CH93 0076 2011 6238 5295 7\nClient CHE-030.006.295\n"
        "Rechnung Nr. 2024-0002\nTotal CHF 108.10"
    )
    assert decide(misread, RECORDS)[0] == "not_pay"
    assert decide(misread, RECORDS, text) == ("pay", [])


def test_an_rf_reference_is_not_taken_for_a_missing_iban():
    reasons = decide(invoice(iban=None), RECORDS, "Referenz RF88440532999789\nCHE-111.222.333")[1]
    assert "missing:iban" in reasons


def test_decide_all_refuses_an_invoice_that_could_not_be_read():
    assert decide_all([(invoice(), ""), (None, "")], RECORDS) == [
        ("pay", []),
        ("not_pay", ["unreadable"]),
    ]


def test_a_total_the_page_does_not_print_counts_as_missing():
    page = "Alpha AG CHE-111.222.333\nIBAN CH93 0076 2011 6238 5295 7\nRechnung Nr. 2024-0002\nNet 100.00  VAT 8.10"
    assert "missing:total" in decide(invoice(), RECORDS, page)[1]
    assert decide(invoice(), RECORDS, page + "\nTotal CHF 108.10") == ("pay", [])


def test_a_vat_amount_taken_for_the_net_is_corrected():
    assert decide(invoice(subtotal=8.1, total=108.1), RECORDS) == ("pay", [])


PAGE = "Alpha AG CHE-111.222.333\nIBAN CH93 0076 2011 6238 5295 7\n"
NUMBERED = PAGE + "Rechnung Nr. 2024-0002\n"  # with the number of invoice() at its label


def test_printed_vat_lines_that_do_not_add_up_refuse():
    vat_not_added = NUMBERED + "Net 100.00\nMWST 8.1% 100.00 8.10\nTotal CHF 100.00"
    assert decide(invoice(total=100.0), RECORDS, vat_not_added)[1] == [
        "vat_implausible:printed_vat"
    ]
    consistent = NUMBERED + "Net 100.00\nMWST 8.1% 100.00 8.10\nTotal CHF 108.10"
    assert decide(invoice(), RECORDS, consistent) == ("pay", [])


def test_a_total_one_digit_short_of_a_printed_amount_is_a_misread():
    page = NUMBERED + "Net 12'140.00\nMWST 8.1% 12'140.00 983.34\nTotal CHF 13'123.34"
    assert decide(invoice(subtotal=12140.0, total=13123.3), RECORDS, page) == ("pay", [])


def test_the_invoice_number_comes_from_its_label_not_from_any_printed_number():
    # a customer code, an amount or a delivery note in the reading never beats the labelled number
    assert (
        invoice_number("K 66285", "Kundennummer   K 66285\nRechnung Nr. 2024-0007") == "2024-0007"
    )
    assert invoice_number("12345.00", "Rechnung Nr. 2024-0007\nTotal CHF 12345.00") == "2024-0007"
    assert invoice_number("LS 23753", "Lieferschein LS 23753\nRechnung Nr. 00041") == "00041"
    # a header line, then the value in its column on the next line; a title line counts as column 0
    header = "Rechnungsdatum   Rechnung Nr.   Kunde\n04.12.2024   2024-0007   66285"
    assert invoice_number("C74556", header) == "2024-0007"
    assert invoice_number("C74556", "Rechnung\n0014/2026   Faktura-Nr.   C74556") == "0014/2026"
    # a number glued to a letter is a customer code; words that only start like a label are not one
    assert invoice_number("C74556", "Faktura-Nr.   C74556   Ihre Kundennummer") is None
    assert invoice_number("C74556", "Fakturadatum: 04.12.2024   Kundennummer: 66285") is None
    assert invoice_number("C74556", "Ware-Nr. 66285") is None
    # the whole part of an amount is not an invoice number
    assert invoice_number("C74556", "Rechnung Nr.   CHF 15314.53") is None
    assert invoice_number(None, "Faktura 00028") == "00028"


def test_a_shapeless_invoice_number_is_taken_from_the_page_or_missing():
    page = PAGE + "Total CHF 108.10\n"
    delivery_note = invoice(number="BL237537")
    assert decide(delivery_note, RECORDS, page + "Rechnung Nr. 2024-0007") == ("pay", [])
    assert decide(delivery_note, RECORDS, page)[1] == ["missing:number"]
    shaped = invoice(number="2024-0007")
    assert decide(shaped, RECORDS, page + "Rechnung Nr. 2024-0007") == ("pay", [])
    # a shaped reading that is not printed at an invoice-number label is another number: missing
    assert decide(shaped, RECORDS, page + "Projekt 2024-0007") == ("not_pay", ["missing:number"])
    assert decide(shaped, RECORDS, page) == ("not_pay", ["missing:number"])
    assert corrected(shaped, page + "Projekt 2024-0007", rec=RECORDS).number == "2024-0007"  # written as read
    assert checked(shaped, page + "Projekt 2024-0007", RECORDS).unlabelled_number == "2024-0007"


def test_fields_are_written_as_the_page_prints_them():
    # a city with a typo on the page (one letter doubled, dropped or swapped), accents the OCR lost elsewhere
    assert printed_city("Sarnen", "6060", "CH-6060 SSarnen\nPlace of jurisdiction: Sarnen") == "SSarnen"
    assert printed_city("Genève", "1201", "1201 enève") == "enève"
    assert printed_city("Pfaffikon SZ", "8808", "8808 Pfäffikon SZ\n8808 Pfaffikon SZ") == "Pfäffikon SZ"
    assert printed_postcode("Luxemburg", "Luxemburg", "2163 Luxemburg   16, Rue de la Montagne") == "2163"
    assert printed_postcode("8808", "Pfäffikon SZ", "8001 Pfäffikon SZ") == "8808"  # a reading with digits stays
    assert printed_postcode(None, "Luxemburg", "2163 Luxemburg") is None  # an empty reading stays empty
    wrapped = "Conto:   CH9521652955810716347   Causale: RF71 0352 4150\nWeb www.ruffoni-   6555\nregazzoni.ch"
    assert whole_reference("RF7103524150", wrapped) == "RF71035241506555"
    assert whole_reference("RF7103524150", "Causale: RF71 0352 4150\nWeb   6556") == "RF7103524150"  # no check digit
    assert whole_reference("RF71035241506555", wrapped) == "RF71035241506555"
    assert closed_name("Placement Schitlz S.à r.L", "Placement Schitlz S.à r.l.\n133, Route") == "Placement Schitlz S.à r.L."
    assert closed_name("Alpha AG", "Alpha AG. Danke") == "Alpha AG"


def test_the_net_read_as_a_total_the_page_does_not_print_refuses():
    page = PAGE + "Invoice number 2024-0002\nNet 100.00\nVAT 8.1% 100.00 8.10\nTotal"
    assert decide(invoice(subtotal=None, total=100.0), RECORDS, page) == (
        "not_pay",
        ["vat_implausible:net_as_total"],
    )


# Vendor 1 paid 2024-0001: its invoice numbers have the shape dddd-dddd. Vendor 2 has no history.
def test_each_vendor_with_history_has_the_one_shape_of_its_paid_invoices():
    assert RECORDS.shapes == {1: "dddd-dddd"}


def test_a_number_in_the_vendors_shape_corrects_a_reading_but_never_fills_in_a_missed_one():
    page = PAGE + "Total CHF 108.10\nLieferung vom 12.03.2024   Rechnung Nr.   2024-0009"
    assert decide(invoice(number="C74556"), RECORDS, page) == ("pay", [])  # a customer code is corrected
    under = PAGE + "Total CHF 108.10\nDatum   Rechnung Nr.\n12.03.2024   2024-0009"
    assert decide(invoice(number="C74556"), RECORDS, under) == ("pay", [])  # a header line, then its values
    # rule 6a(i): Apertus read no number, so none is filled in; the number found serves the duplicate check
    assert decide(invoice(number=None), RECORDS, page) == ("not_pay", ["missing:number"])
    assert checked(invoice(number=None), page, RECORDS).unread_number == "2024-0009"
    assert corrected(invoice(number=None), page, rec=RECORDS).number is None
    duplicate = PAGE + "Total CHF 108.10\nRechnung Nr. 2024-0001"
    assert "already_paid" in decide(invoice(number=None), RECORDS, duplicate)[1]


def test_a_number_in_the_vendors_shape_away_from_an_invoice_number_label_is_not_taken():
    for line in ("Projekt 2024-0009", "Lieferung vom 12.03.2024   2024-0009", "Total 2024-0009"):
        page = PAGE + "Total CHF 108.10\n" + line
        assert decide(invoice(number=None), RECORDS, page)[1] == ["missing:number"], line


def test_a_reading_in_another_shape_gives_way_to_the_one_number_in_the_vendors_shape():
    page = PAGE + "Total CHF 108.10\nRechnung   2024-0001\nKontakt 66285"
    assert decide(invoice(number="66285"), RECORDS, page)[1] == ["already_paid"]
    # two numbers in the vendor's shape: none is taken; the reading is at no invoice-number label: missing
    two = PAGE + "Total CHF 108.10\nProjekt 2024-0009   Projekt 2024-0010\nKontakt 66285"
    assert decide(invoice(number="66285"), RECORDS, two) == ("not_pay", ["missing:number"])


def test_a_postcode_is_never_taken_for_the_invoice_number():
    rec = Records(vendors=RECORDS.vendors, blacklist=[], paid={(1, "00041")})
    zip_page = PAGE + "Total CHF 108.10\nVia Milano 150\n23900 Lecco"
    x = invoice(number=None)
    x.issuer.address.zip = "23900"
    assert decide(x, rec, zip_page)[1] == ["missing:number"]
    assert checked(x, zip_page, rec).unread_number is None  # the postcode is never the number
    assert checked(x, zip_page + "\nFacture n° 00042", rec).unread_number == "00042"


def test_a_number_printed_only_after_a_customer_or_order_label_is_not_the_invoice_number():
    page = PAGE + "Total CHF 108.10\n"
    customer = invoice(number="2024-0007")
    assert decide(customer, RECORDS, page + "Kunden-Nr.: 2024-0007")[1] == ["missing:number"]
    assert decide(customer, RECORDS, page + "Codice cliente   2024-0007\nFattura N. 2024-0008")[0] == "pay"
    assert decide(customer, RECORDS, page + "Kunden-Nr.   Bestellung\n2024-0007   B-1")[1] == [
        "missing:number"
    ]  # a header line, then its values
    # printed after an invoice label too, or under a merged header row: it stays
    assert decide(customer, RECORDS, page + "Kunden-Nr. 2024-0007\nRechnung 2024-0007")[0] == "pay"
    merged = page + "Rechnungsdatum   Kundennummer   04.12.2024   2024-0007"
    assert decide(customer, RECORDS, merged)[1] == ["missing:number"]  # no invoice-number label at all
    merged = page + "Rechnungs-Nr.   Kundennummer\n2024-0007   C74556"
    assert decide(customer, RECORDS, merged)[0] == "pay"
    # without the records (the prompts of panky.extract) the labels are not read
    assert invoice_number("2024-0007", page + "Kunden-Nr.: 2024-0007") == "2024-0007"


def test_a_delivery_or_order_date_is_never_the_invoice_date():
    delivered = date(2024, 12, 3)
    both = "Lieferdatum: 03.12.2024\nRechnungsdatum: 04.12.2024"
    assert invoice_date(delivered, both) == date(2024, 12, 4)
    assert invoice_date(delivered, "CONSEGNATO IL   03.12.24   SCADENZA   20.12.24") is None
    assert invoice_date(delivered, "Date de livraison   03.12.2024\nFacture du 04.12.2024") == date(
        2024, 12, 4
    )
    # an invoice date printed after its own label, the due-date label, a merged header row, or no
    # date printed at all: the reading stays
    assert invoice_date(delivered, "Rechnungsdatum 03.12.2024   Lieferdatum 03.12.2024") == delivered
    assert invoice_date(delivered, "Fällig am: 03.12.2024") == delivered
    assert invoice_date(delivered, "Datum   Lieferdatum   03.12.2024   01.12.2024") == delivered
    assert invoice_date(delivered, "Lieferung erfolgt") == delivered
    page = PAGE + "Total CHF 108.10\n" + both
    x = invoice().model_copy(update={"issued_on": delivered})
    assert corrected(x, page).issued_on == date(2024, 12, 4)


def test_a_number_alone_under_a_line_ending_with_the_invoice_number_label_is_taken():
    page = PAGE + "Total CHF 108.10\nDATA EMISSIONE 29/04/2024 · NUMERO FATTURA\n2024-0009"
    assert checked(invoice(number=None), page, RECORDS).unread_number == "2024-0009"
    assert decide(invoice(number="C74556"), RECORDS, page) == ("pay", [])
    page = PAGE + "Total CHF 108.10\nDate   Réf. facture\n31/12/2025   2024-0009"
    assert checked(invoice(number=None), page, RECORDS).unread_number == "2024-0009"
    assert decide(invoice(number="C74556"), RECORDS, page) == ("pay", [])


def test_a_number_under_its_label_after_a_date_in_words_counts():
    from panky.decide import at_invoice_label

    page = "Issue date   Pay by   Invoice No\n1 january 2025   31 january 2025   0060/2024\n"
    assert at_invoice_label("0060/2024", page)


def test_numero_de_facture_and_document_no_are_invoice_number_labels():
    from panky.decide import at_invoice_label

    assert at_invoice_label("0123/2025", "Numéro de facture : 0123/2025")
    assert at_invoice_label("44871", "Document no.   44871")


def test_a_postcode_under_the_invoice_header_is_no_invoice_number():
    from panky.decide import at_invoice_label

    assert not at_invoice_label("20121", "FATTURA\n20121 Milano")
    assert at_invoice_label("20121", "FATTURA\n20121")


def test_dates_that_do_not_fit_the_payment_terms_are_taken_from_the_printed_pair_that_does():
    d = date
    # a delivery date read as the invoice date: the due date's invoice date is printed
    page = "Consegnato il 09.03.26   Data 17.03.26   Scadenza 27.03.26"
    assert term_dates(d(2026, 3, 9), d(2026, 3, 27), "10", page) == (d(2026, 3, 17), d(2026, 3, 27), True)
    # an invented due date: the invoice date's due date is printed
    page = "Rechnungsdatum 10.02.2026   Fällig 27.03.2026"
    assert term_dates(d(2026, 2, 10), d(2026, 4, 25), "45 Tage", page)[:2] == (d(2026, 2, 10), d(2026, 3, 27))
    # a tilted row: the model's due date is the invoice date
    page = "Consegnato il 05.10.25   Scadenza 17.10.25\n27.10.25"
    assert term_dates(d(2025, 10, 5), d(2025, 10, 17), "10", page)[:2] == (d(2025, 10, 17), d(2025, 10, 27))
    # fitting dates, no terms, or no printed pair: unchanged
    assert term_dates(d(2026, 3, 17), d(2026, 3, 27), "10", "x") == (d(2026, 3, 17), d(2026, 3, 27), True)
    assert term_dates(d(2026, 3, 9), d(2026, 3, 27), None, page)[:2] == (d(2026, 3, 9), d(2026, 3, 27))
    assert term_dates(d(2026, 3, 9), d(2026, 3, 27), "10", "nothing printed")[2] is False


def test_the_city_is_written_as_printed_after_its_postcode():
    assert printed_city("Ecublens", "1024", "Route du Lac 5\n1024 Ecublens VD") == "Ecublens VD"
    assert printed_city("Urdorf", "8902", "Bahnhofstrasse 1, 8902 Urdofr") == "Urdofr"
    # an OCR misreading is not copied over the reading, nor another postcode's city
    assert printed_city("Locarno", "6600", "6600 Locamo") == "Locarno"
    assert printed_city("Basel", "4052", "4052 Basel\n1024 Ecublens VD") == "Basel"


def test_the_net_is_the_sum_of_the_bases_the_vat_lines_name():
    page = "Total before VAT   CHF 13'412.70\nPlus VAT 2.6% on 13'288.95   345.51\nPlus VAT 8.1% on 123.75   10.02"
    assert summed_net(13288.95, 13768.23, page) == 13412.70
    # the VAT amount next to the net label (the OCR merged two rows)
    page = "Total before VAT   1,526.04\nVAT 8.1% on 18,840.00   Fr. 20,366.04"
    assert summed_net(1526.04, 20366.04, page) == 18840.0
    # a net printed at its label stays, even when the VAT lines do not fit it (a tampered net)
    page = "Total before VAT   7'701.30\nVAT 8.1% on 10'000.80   810.06\nTotal 10'810.86"
    assert summed_net(7701.30, 10810.86, page) == 7701.30
    # one rate's base printed in its VAT line is the whole net
    assert summed_net(50.0, 108.1, "VAT 8.1% on 100.00 8.10\nTotal 108.10") == 100.0
    # bases that do not give the total: unchanged
    assert summed_net(100.0, 999.0, "VAT 8.1% on 100.00 8.10") == 100.0
    assert summed_net(50.0, 113.5, "VAT 8.1% on 60.00\nVAT 2.6% on 50.00\nTotal 113.50") == 50.0


def test_on_label_line_skips_a_customer_number_next_to_the_invoice_label():
    from panky.decide import on_label_line

    assert not on_label_line("66285", "Invoice No 2024-0007   Kunden-Nr. 66285")
    assert on_label_line("2024-0007", "Invoice No 2024-0007   Kunden-Nr. 66285")


def test_on_label_line_takes_a_number_before_its_label():
    from panky.decide import on_label_line

    assert on_label_line("2026-0020", "2026-0020   Invoice No   21.03.2026")


def test_on_label_line_takes_only_the_number_next_to_the_label():
    from panky.decide import on_label_line

    line = "Invoice No   2024-0007   2024-0008"
    assert on_label_line("2024-0007", line)
    assert not on_label_line("2024-0008", line)


def test_a_number_in_the_vendors_own_numbering_needs_no_label():
    page = PAGE + "Total CHF 108.10\n"
    own = invoice(number="2024-0007")  # vendor 1 numbers its invoices dddd-dddd
    assert decide(own, RECORDS, page + "2024-0007   04.12.2024") == ("pay", [])  # at no label, in the vendor's shape
    assert decide(own, RECORDS, page + "Projekt 2024-0007")[1] == ["missing:number"]  # a project number
    assert decide(own, RECORDS, page + "Kundennummer\n2024-0007")[1] == ["missing:number"]  # under a customer label
    assert decide(own, RECORDS, page)[1] == ["missing:number"]  # not printed at all


def test_legal_form_case():
    assert legal_form_case("Moretti S.r.L.s.") == "Moretti S.r.l.s."
    assert legal_form_case("Moretti S.r.I.s.") == "Moretti S.r.l.s."
    assert legal_form_case("Placement Schitlz S.à r.L.") == "Placement Schitlz S.à r.l."
    assert legal_form_case("Telecom Bianchi S.p.A.") == "Telecom Bianchi S.p.A."
    assert legal_form_case("MORETTI S.R.L.S.") == "MORETTI S.R.L.S."  # capitals as printed
    assert legal_form_case("Alpha GMBH") == "Alpha GMBH"
    assert legal_form_case("X S.r.ll.") == "X S.r.ll."  # a slip stays
    assert legal_form_case(None) is None
