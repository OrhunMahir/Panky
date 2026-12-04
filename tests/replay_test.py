"""evaluation.replay: re-deciding saved raw answers, offline (in-memory records, no OCR, no model)."""

import json

import pandas as pd

from evaluation.replay import replay
from panky.decide import Records

RECORDS = Records(
    vendors=[
        {
            "vendor_key": 1,
            "uid": "CHE-111.222.333",
            "name": "Alpha AG",
            "iban": "CH9300762011623852957",
        }
    ],
    blacklist=[],
    paid=set(),
)
RAW = {
    "number": "2024-0001",
    "issuer_uid": "CHE-111.222.333",
    "iban": "CH9300762011623852957",
    "subtotal": "100.00",
    "total": "108.10",
    "currency": "CHF",
}


def test_replay_decides_saved_answers_and_keeps_run_signals(tmp_path):
    detail = tmp_path / "run_detail.jsonl"
    rows = [
        {"id": "doc-a", "raw": RAW},
        {"id": "doc-b", "raw": RAW | {"_signals": ["vat:sum"]}},
        {"id": "doc-c", "error": "JSONDecodeError"},
    ]
    detail.write_text("".join(json.dumps(row) + "\n" for row in rows))
    out = tmp_path / "replay.csv"
    assert replay(detail, out, records=RECORDS, text=lambda pdf: "") == 3
    table = pd.read_csv(out, dtype=str, keep_default_na=False).set_index("id")
    assert table.disposition.to_dict() == {"doc-a": "pay", "doc-b": "not_pay", "doc-c": "not_pay"}
    assert (
        json.loads(table.extraction["doc-a"])["total"] == 108.1
        and table.extraction["doc-c"] == "{}"
    )
