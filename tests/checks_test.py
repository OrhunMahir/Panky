"""Tests of src/panky/checks.py: the check digits, and the finders on OCR lines of real invoices."""

import pytest

from panky import checks

# OCR lines of the recorded invoices in app/recorded/, as RapidOCR read them.
PERRET_FOOTER = "Auttomatisme Perret SA   T6L 071 007 52 76   N° TVA: CHE-313-358 926 TVA   For juridique: Genive."
PERRET_SLIP = "CH-1290 Versoix   Rue du Nord 120   55 63897 67527 10985 14925 31345   Référence"
PERRET_ACCOUNT = "Récépissé   Section paiement   CH14 3159 0351 5426 8944 5   Auttomatisme Perret SA   Compte / Payable à"
BARONIE_FOOTER = "1 Mill Street   E-mail accounts@baronie-   IE84AYDB23129079811467   CHE-321.507.393   IE7715883N"
CERESIO_SENTENCE = (
    "Vi preghiamo di versare CHF 6'372.50 entro il 05.11.25 sul conto CH68 3121 0602 5126 3437 1."
)
CUSTOMER = frozenset({"030006295"})


# --- check digits ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "iban",
    [
        "CH93 0076 2011 6238 5295 7",
        "CH1431590351542689445",
        "ch68 3121 0602 5126 3437 1",
        "IE84AYDB23129079811467",
        "DE89 3704 0044 0532 0130 00",
    ],
)
def test_iban_with_correct_check_digits(iban):
    assert checks.iban_valid(iban)


@pytest.mark.parametrize(
    "iban",
    [
        "CH93 0076 2011 6238 5295 8",  # one digit off
        "CH93 0076 2011 6238 5295",  # a group short: wrong length for CH
        "CH93 0076 2011 6238 5295 7 1",  # too long for CH
        "93 0076 2011 6238 5295 7",
        "",
    ],
)
def test_iban_with_wrong_check_digits_or_shape(iban):
    assert not checks.iban_valid(iban)


@pytest.mark.parametrize(
    "uid",
    [
        "CHE-321.507.393",
        "CHE-313.358.926 TVA",
        "CHE 666 415 435 IVA",
        "CHE005891743",
        "CH-160.320.294",
    ],
)
def test_uid_with_correct_check_digit(uid):
    assert checks.uid_valid(uid)


@pytest.mark.parametrize(
    "uid", ["CHE-321.507.394", "CHE-321.507.39", "IE7715883N", "CHE-321.507.3934"]
)
def test_uid_with_wrong_check_digit_or_shape(uid):
    assert not checks.uid_valid(uid)


def test_qr_reference_check_digit():
    assert checks.qr_reference_valid("21 00000 00003 13947 14300 09017")
    assert checks.qr_reference_valid("556389767527109851492531345")
    assert not checks.qr_reference_valid("556389767527109851492531346")
    assert not checks.qr_reference_valid("5563897675271098514925313")


def test_rf_reference_check_digits():
    assert checks.rf_reference_valid("RF18 5390 0754 7034")
    assert not checks.rf_reference_valid("RF18 5390 0754 7035")
    assert checks.reference_valid("rf18539007547034")
    assert not checks.reference_valid("Fattura 2026-0001")


# --- finders ----------------------------------------------------------------------------------------


def test_finds_the_iban_printed_in_groups_and_stops_at_the_next_column():
    (found,) = checks.find_ibans(PERRET_ACCOUNT)
    assert (found.value, found.valid, found.repaired) == ("CH1431590351542689445", True, False)


def test_finds_the_iban_inside_a_sentence():
    (found,) = checks.find_ibans(CERESIO_SENTENCE)
    assert found.value == "CH6831210602512634371" and found.valid


def test_finds_a_foreign_iban_and_not_the_vat_id_next_to_it():
    (found,) = checks.find_ibans(BARONIE_FOOTER)
    assert found.value == "IE84AYDB23129079811467" and found.valid


def test_iban_followed_by_a_capital_word_is_not_swallowed():
    (found,) = checks.find_ibans("IBAN CH93 0076 2011 6238 5295 7 BIC POFICHBEXXX")
    assert found.value == "CH9300762011623852957"


def test_lookalike_letter_in_an_iban_is_read_as_its_digit_when_the_check_then_passes():
    (found,) = checks.find_ibans("Compte CH14 3159 O351 5426 8944 5")
    assert (found.value, found.valid, found.repaired) == ("CH1431590351542689445", True, True)


def test_misread_digit_in_an_iban_stays_as_read_and_is_marked_invalid():
    (found,) = checks.find_ibans("Compte CH14 3159 0351 5426 8944 6")
    assert (found.value, found.valid, found.repaired) == ("CH1431590351542689446", False, False)


def test_finds_the_uid_however_the_ocr_broke_its_groups():
    (found,) = checks.find_uids(PERRET_FOOTER)
    assert (found.value, found.valid) == ("CHE-313.358.926", True)


def test_finds_the_uid_in_a_footer_of_columns():
    (found,) = checks.find_uids(BARONIE_FOOTER)
    assert found.value == "CHE-321.507.393" and found.valid


def test_the_customers_uid_is_left_out_even_with_a_lookalike():
    assert checks.find_uids("MWST-Nr. CHE-O30.006.295 MWST", exclude=CUSTOMER) == []


def test_an_iban_is_not_taken_for_a_uid():
    assert checks.find_uids(PERRET_ACCOUNT) == []
    assert checks.find_uids("CH-1290 Versoix   CH-4052 Basel") == []


def test_finds_the_qr_reference_and_counts_its_two_prints():
    text = PERRET_SLIP + "\n55 63897 67527 10985 14925 31345   Référence   Facture 0002/2024"
    (found,) = checks.find_references(text)
    assert (found.value, found.valid, found.count) == ("556389767527109851492531345", True, 2)


def test_a_valid_reading_comes_before_a_misread_one():
    text = "55 63897 67527 10985 14925 31346\n55 63897 67527 10985 14925 31345"
    first, second = checks.find_references(text)
    assert first.valid and not second.valid


def test_finds_the_rf_reference_without_the_words_behind_it():
    for line in (
        "Zahlungsreferenz: RF18 5390 0754 7034 Betrag CHF 100.00",
        "Zahlungsreferenz: RF18 5390 0754 7034 CHF 100.00",
        "Ref. RF18539007547034",
    ):
        (found,) = checks.find_references(line)
        assert (found.value, found.valid) == ("RF18539007547034", True)


@pytest.mark.parametrize(
    "line",
    [
        "Telephone +41 63 033 75 86   E-mail accounts@pedrazzini-service.ch",
        "21   Transport de palette   TRA-977   25   pces   230.00   8.1%   5 750.00",
        "08.05.2024   R. Pittet   LS-108015   30.04.2024   18.05.2024   01.06.2024",
        "IE7715883N   CRO No. 303893",
        "RFID tag 2000 units",
        "Fattura 2026-0001",
        "IT IS A PLEASURE TO WORK WITH YOU AGAIN",
    ],
)
def test_ordinary_lines_hold_no_identifier(line):
    assert checks.find_ibans(line) == []
    assert checks.find_uids(line) == []
    assert checks.find_references(line) == []
