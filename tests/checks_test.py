"""Check digits: no network, no model."""

from panky.checks import (iban_valid, lookalike_variants, passing_variants, qr_reference_valid,
                          rf_reference_valid, uid_valid)


def test_iban():
    assert iban_valid("CH1431590351542689445")
    assert iban_valid("CH14 3159 0351 5426 8944 5")
    assert not iban_valid("CH1431590351542689446")
    assert not iban_valid("CH143159035154268944")  # too short for CH
    assert not iban_valid(None)


def test_uid():
    assert uid_valid("CHE-313.358.926")
    assert uid_valid("CHE-116.281.710 MWST")  # check digit computed: 11 - (sum mod 11)
    assert not uid_valid("CHE-313.358.927")
    assert not uid_valid("CHE-313.358.92")


def test_qr_reference():
    assert qr_reference_valid("556389767527109851492531345")
    assert qr_reference_valid("21 00000 00003 13947 14300 09017")
    assert not qr_reference_valid("556389767527109851492531346")


def test_rf_reference():
    assert rf_reference_valid("RF18539007547034")
    assert rf_reference_valid("rf18 5390 0754 7034")
    assert not rf_reference_valid("RF19539007547034")


def test_lookalikes():
    assert "CH14" in lookalike_variants("CHI4")
    assert "CHI4" not in lookalike_variants("CHI4")
    assert "CH1431590351542689445" in passing_variants("CH143159035154268944S", iban_valid)
