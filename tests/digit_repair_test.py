import hashlib
import json
from decimal import Decimal
from pathlib import Path

import numpy as np
import pytest

from panky import digit_ocr as ocr
from panky import digit_repair as repair
from panky import digit_run, llm
from panky.checks import uid_valid
from panky.decide import Records
from panky.extract import to_extraction

UID = "CHE-111.222.338"
IBAN = "CH9300762011623852957"
PAGE = (
    f"Alpha AG {UID}\nIBAN {IBAN}\nRechnung Nr. 2024-0002\nNetto CHF 100.00\n"
    "MWST 8.1% 100.00 8.10\nTotal CHF 108.10"
)
RAW = {
    "issuer_name": "Alpha AG",
    "issuer_uid": UID,
    "iban": IBAN,
    "number": "2024-0002",
    "subtotal": "100.00",
    "total": "103.10",
    "currency": "CHF",
}
VENDOR = {"vendor_key": 1, "uid": UID, "name": "Alpha AG", "iban": IBAN}
RECORDS = Records([VENDOR], [], set())


def row(text, *positions):
    return {"text": text, "digits": [{"at": i, "top": top, "p": 0.64} for i, top in positions]}


def gross():
    text = "Total CHF 103.10"
    return [[row(text, (text.index("3"), {}))]]


def test_ctc_collapses_blanks_uses_strongest_frame_and_keeps_alternatives():
    # Decoder blank, then repeated 8, blank, another 8, then a weak 1.
    alphabet = ["blank", "8", "3", "1", "7", "A", "B"]
    preds = np.array(
        [
            [1, 0, 0, 0, 0, 0, 0],
            [0.02, 0.58, 0.4, 0, 0, 0, 0],
            [0.01, 0.98, 0.01, 0, 0, 0, 0],
            [1, 0, 0, 0, 0, 0, 0],
            [0.01, 0.55, 0.4, 0.02, 0.01, 0.01, 0],
            [0.1, 0.01, 0.01, 0.6, 0.25, 0.02, 0.01],
        ]
    )
    result = ocr.ctc_line(preds, alphabet)
    assert result["text"] == "881"
    assert [d["at"] for d in result["digits"]] == [1, 2]
    assert result["digits"][0]["top"]["3"] == 0.4
    assert result["digits"][1]["top"]["7"] == 0.25


def test_unique_gross_must_be_read_verbatim_by_apertus(monkeypatch):
    x = to_extraction(RAW)
    w = repair.unique_candidate(x, ["vat_implausible"], gross(), [PAGE])
    assert w == repair.Witness("total", Decimal("108.10"), "Total CHF 108.10")
    good = {"value": "108.10", "evidence": w.line, "decision": "pay"}

    def model(messages, *, model, schema, max_tokens):
        assert (
            model == "apertus-v1-5-70b"
            and schema is repair.SCHEMA
            and w.line in messages[0]["content"]
        )
        return json.dumps(good)

    monkeypatch.setattr(repair, "chat", model)
    new = repair.confirm(x, w, PAGE, RECORDS, repair.ask(w, PAGE))
    assert new.total == 108.1
    assert new.model_dump(exclude={"total"}) == x.model_dump(exclude={"total"})
    for override in [
        {"value": None},
        {"value": "108.1"},
        {"value": "103.10"},
        {"decision": "not_pay"},
        {"evidence": "CHF 108.10"},
    ]:
        assert repair.confirm(x, w, PAGE, RECORDS, good | override) is None


def test_amount_requires_positive_printed_arithmetic_and_same_page_field():
    x = to_extraction(RAW)
    for other in [
        PAGE.replace("Total CHF", "Item CHF"),
        PAGE.replace("8.10\nTotal", "8.18\nTotal"),
        PAGE.replace("Netto CHF", "Delivery CHF"),
        PAGE.replace("108.10", "103.10"),
    ]:
        assert repair.unique_candidate(x, ["vat_implausible"], gross(), [other]) is None
    assert (
        repair.unique_candidate(
            x, ["vat_implausible"], gross() + [[]], [PAGE.replace("Total CHF 108.10", ""), PAGE]
        )
        is None
    )
    assert (
        repair.unique_candidate(x, ["vat_implausible"], [[row("Total CHF 103.10")]], [PAGE]) is None
    )
    assert repair.unique_candidate(x, ["missing:uid", "vat_implausible"], gross(), [PAGE]) is None
    assert repair.vat_fits(
        Decimal(300), Decimal("313.30"), "MWST 8.1% 100.00 8.10\nTVA 2.6% 200.00 5.20"
    )
    assert repair.vat_fits(Decimal(100), Decimal(100), "VAT 0% 0.00")
    assert not repair.vat_fits(Decimal(100), Decimal(100), "No tax data")


def test_field_anchors_accept_complete_pairs_and_standalone_accounts():
    paired = repair.tokens("Subtotal CHF 100.00   Total CHF 108.10")
    assert [(t.key, t.text) for t in paired] == [("subtotal", "100.00"), ("total", "108.10")]
    assert not repair.tokens("Net amount   Total   100.00   108.10")
    assert not repair.tokens("Total   1.00   108.10")
    assert [t.text for t in repair.tokens(IBAN)] == [IBAN]
    assert not repair.tokens("Reference " + IBAN)
    assert not repair.tokens(IBAN + " 123")


def test_an_unscored_tax_reading_can_clear_only_the_decision():
    x = to_extraction(RAW | {"total": "108.10"})
    weak = "MWST 8.1% 100.00 3.10"
    primary = [[row(weak, (weak.rindex("3"), {}))]]
    reasons = ["vat_implausible:printed_vat"]
    w = repair.unique_candidate(x, reasons, primary, [PAGE])
    assert w == repair.Witness("printed_vat", Decimal("8.10"), "MWST 8.1% 100.00 8.10")
    answer = {"value": "8.10", "evidence": w.line, "decision": "pay"}
    assert repair.confirm(x, w, PAGE, RECORDS, answer) is x
    assert repair.unique_candidate(x, reasons, primary, [PAGE.replace(w.line, weak)]) is None
    assert repair.unique_candidate(x, reasons, primary, [PAGE + "\nVAT 2.6% 100.00 2.60"]) is None


@pytest.mark.parametrize(
    "key,reason,good,bad",
    [
        ("iban", "missing:iban", IBAN, IBAN[:3] + "8" + IBAN[4:]),
        ("issuer_uid", "missing:uid", UID, UID[:-1] + "3"),
        ("subtotal", "vat_implausible", "100.00", "107.00"),
    ],
)
def test_each_field_uses_one_digit_and_independent_witness(key, reason, good, bad):
    prefix = {"iban": "IBAN ", "issuer_uid": "Alpha AG ", "subtotal": "Netto CHF "}[key]
    at = next(i for i, (a, b) in enumerate(zip(good, bad, strict=True)) if a != b)
    primary = [[row(prefix + bad, (len(prefix) + at, {good[at]: 0.18}))]]
    x = to_extraction(RAW | {"total": "108.10", key: bad if key == "subtotal" else None})
    witness = repair.unique_candidate(x, [reason], primary, [PAGE])
    assert witness is not None and witness.key == key
    assert repair.unique_candidate(x, [reason], primary, [PAGE.replace(good, bad)]) is None
    assert (
        repair.confirm(
            x, witness, PAGE, RECORDS, {"value": good, "evidence": prefix + good, "decision": "pay"}
        )
        is not None
    )


def test_two_checksum_valid_uid_edits_abstain_even_with_only_one_witness():
    bad = UID[:-1] + "3"
    other = next(
        (i, d)
        for i, c in enumerate(bad[:-1])
        if c.isdigit()
        for d in "0123456789"
        if c != d and uid_valid(bad[:i] + d + bad[i + 1 :])
    )
    x = to_extraction(RAW | {"issuer_uid": bad})
    primary = [[row(bad, (len(bad) - 1, {}), (other[0], {other[1]: 0.2}))]]
    assert repair.unique_candidate(x, ["missing:uid"], primary, [PAGE]) is None


@pytest.mark.parametrize(
    "why",
    [
        "blacklist",
        "already_paid",
        "iban_differs_from_records",
        "iban_checksum",
        "unknown_vendor",
        "missing:number",
    ],
)
def test_firm_or_unanswered_reason_in_any_reader_stops_before_ocr(why, monkeypatch):
    monkeypatch.setattr(ocr, "read", lambda *a: pytest.fail("firm refusal reached OCR"))
    row = {
        "id": "mock",
        "disposition": "not_pay",
        "extraction": to_extraction(RAW).model_dump_json(),
    }
    a = row | {
        "source": {"split": "train", "sha256": "mock"},
        "raw": {},
        "reasons": ["vat_implausible"],
    }
    b = a | {"reasons": [why]}
    output, counts = digit_run.apply([row], [{"mock": a}, {"mock": b}], RECORDS, "train")
    assert output == [row] and not counts


@pytest.mark.parametrize(
    "rec",
    [
        Records([VENDOR], [], {(1, "2024-0002")}),
        Records([VENDOR], [{"uid": UID, "iban": "", "name": ""}], set()),
        Records([VENDOR | {"iban": "CH5604835012345678009"}], [], set()),
    ],
)
def test_model_pay_cannot_override_records(rec):
    x = to_extraction(RAW)
    w = repair.unique_candidate(x, ["vat_implausible"], gross(), [PAGE])
    assert (
        repair.confirm(x, w, PAGE, rec, {"value": "108.10", "evidence": w.line, "decision": "pay"})
        is None
    )


def test_cache_only_fails_on_missing_evidence_and_answer(tmp_path, monkeypatch):
    monkeypatch.setattr(ocr, "CACHE", tmp_path / "ocr")
    with pytest.raises(FileNotFoundError):
        ocr.read(Path("absent.pdf"), hashlib.sha256(b"pdf").hexdigest(), False)
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path / "llm")
    monkeypatch.setenv("PANKY_CACHE_ONLY", "1")
    monkeypatch.setattr(
        llm.httpx, "post", lambda *a, **kw: pytest.fail("offline call used network")
    )
    with pytest.raises(llm.httpx.RequestError, match="missing Apertus"):
        llm.chat([{"role": "user", "content": "sample"}], model=repair.MODEL)
