"""Normalisers of the Apertus answer: no network, no model."""

import pytest

from panky.extract import parse_amount


@pytest.mark.parametrize("text, value", [
    ("Fr. 66'847.31", 66847.31), ("1.234,50 €", 1234.5), ("66 847.31", 66847.31),
    ("22'731.-", 22731.0), ("Total inkl. MWST CHF 12'500.-", 12500.0), ("Total CHF3'550.-", 3550.0),
    ("534.- Fr.", 534.0), ("1 078 253.-", 1078253.0), ("CHF 10185.-", 10185.0), ("1l'468.33", 11468.33),
    ("169.294,65", 169294.65), ("1 935,00", 1935.0), ("1,526.04", 1526.04), ("150.-", 150.0),
    ("MWST 8.1% 1'047.62", 1047.62), ("12.500", 12500.0), ("744.00", 744.0), (None, None), ("abc", None),
])
def test_parse_amount(text, value):
    assert parse_amount(text) == value


def test_amounts_on_page():
    from panky.extract import amounts_on_page
    text = "ZWISCHENSUMME   12'933.60\nMWST 8.10% VON 12'933.60   1'047.62\nTotal CHF 22'731.-"
    assert amounts_on_page(text) >= {12933.6, 1047.62, 22731.0}
    assert 13981.22 not in amounts_on_page(text)


def test_due_from_terms():
    from panky.extract import due_from_terms
    assert due_from_terms("2025-12-21", "30") == "2026-01-20"
    assert due_from_terms("2024-04-29", "60 giorni") == "2024-06-28"
    assert due_from_terms(None, "30") is None
    assert due_from_terms("2024-04-29", None) is None
    assert due_from_terms("2024-04-29", "0") is None


def test_currency_on_page():
    from panky.extract import currency_on_page
    assert currency_on_page("Total EUR 7'303.78\nIBAN: CH28 1859") == "EUR"
    assert currency_on_page("Kindly remit Fr. 20,366.04 to IE86 VOBD") == "CHF"
    assert currency_on_page("no amounts") is None


def test_on_page():
    from panky.extract import on_page
    page = "MWST-Nr.: CHE-391.318.294 MWST\nIBAN CH14 3159 O351 5426 8944 5\nCausale: RF51 7011 6276 2854"
    assert on_page("issuer_uid", "CHE-391.318.294", set(), page)
    assert not on_page("issuer_uid", "CHE-123.456.789", set(), page)
    assert on_page("iban", "CH1431590351542689445", set(), page)
    assert on_page("reference", "RF51701162762854", set(), page)
    assert not on_page("reference", "RF51701162762855", set(), page)
    assert on_page("total", 12.5, {12.5}, page) and not on_page("total", "13.50", {12.5}, page)
