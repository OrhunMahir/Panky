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
