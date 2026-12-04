"""VAT lines: parsing and the arithmetic check. No network: the LLM is mocked."""

from panky import vat


def line(rate, base, amount):
    return {"rate": rate, "base": base, "amount": amount}


def test_check_total_not_subtotal_plus_vat():
    # VAT printed, but the total is the net amount (doc pattern seen on dev)
    assert vat.check([line(8.1, 22731.0, 1841.21)], 1841.21, 22731.0, 22731.0) == ["vat:total_not_subtotal_plus_vat"]
    # total computed at 8.1% while the VAT line says 3.8%
    assert vat.check([], 237.14, 6240.6, 6746.09) == ["vat:total_not_subtotal_plus_vat"]


def test_check_holds():
    assert vat.check([line(2.6, 4574.65, 118.94), line(8.1, 792.0, 64.15)], None, 5366.65, 5549.74) == []
    assert vat.check([], 0.0, 100.0, 100.0) == []


def test_check_ignores_misreadings():
    assert vat.check([], 42651.69, 39494.55, 42651.69) == []  # the gross total read as VAT
    assert vat.check([], 17.5, 37844.84, 38840.69) == []  # implausibly small VAT: a misread line
    # the subtotal read is the 8.1% base of a two-rate invoice
    assert vat.check([line(8.1, 3645.0, 295.25), line(2.6, 28.0, 0.73)], 295.98, 3645.0, 3968.98) == []
    assert vat.check([], None, 100.0, 108.1) == []


def test_parse_rates_and_page_filter():
    raw = {"vat_lines": [{"rate": "8,1 %", "base": "9'165.00", "amount": "742.37"},
                         {"rate": None, "base": None, "amount": None},
                         {"rate": "2.6%", "base": "1.00", "amount": "99.99"}],
           "vat_total": "742.37"}
    out = vat.parse(raw, printed={9165.0, 742.37, 1.0})
    assert out["vat_lines"] == [line(8.1, 9165.0, 742.37), line(2.6, 1.0, None)]
    assert out["vat_total"] == 742.37


def test_read_mocked(monkeypatch):
    monkeypatch.setattr(vat, "chat", lambda *a, **k: '{"vat_lines": [{"rate": "8.1%", "base": "842.-", '
                                                    '"amount": "68.20"}], "vat_total": null}')
    out = vat.read("Zwischensumme 842.-\nMWST 8.1% von 842.- 68.20\nTotalbetrag 910.20 CHF")
    assert out == {"vat_lines": [line(8.1, 842.0, 68.2)], "vat_total": None}
    assert vat.check(out["vat_lines"], out["vat_total"], 842.0, 910.2) == []
