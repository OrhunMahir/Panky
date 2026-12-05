import json

import pytest

from panky.agreement import agreed


def row(invoice, number, disposition="pay"):
    return {"id": invoice, "extraction": json.dumps({"number": number}), "disposition": disposition}


def test_a_pay_needs_two_readings_with_its_number():
    combined = [row("a", "2025-0012"), row("b", "2025-0013"), row("c", "2025-0014", "not_pay")]
    runs = [[row("a", "2025-0012"), row("b", "2025-0013"), row("c", None)],
            [row("a", "2025-0012"), row("b", "2025-0031"), row("c", None)],
            [row("a", None), row("b", None), row("c", None)]]
    rows, refused = agreed(combined, runs)
    assert [r["disposition"] for r in rows] == ["pay", "not_pay", "not_pay"] and refused == ["b"]
    assert rows[1]["extraction"] == combined[1]["extraction"]  # the fields stay as they were
    with pytest.raises(ValueError):
        agreed(combined, [runs[0][:2]])
