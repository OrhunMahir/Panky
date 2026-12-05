"""The page with our mistakes: only where the right answers are known, and said correctly."""

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import mistakes

from utils.constants import Disposition, ExtractionScoringField
from utils.models import ExtractedAddress, InvoiceExtraction

ADDRESS = ExtractionScoringField.ISSUER_ADDRESS.value


def test_shows_the_right_value_and_ours(monkeypatch):
    truth = SimpleNamespace(
        extraction=InvoiceExtraction(total=100.0, due_on="2026-03-27"), disposition=Disposition.PAY
    )
    monkeypatch.setattr(mistakes, "answers", lambda: {"a": truth})
    ours = InvoiceExtraction(total=100.0, due_on="2026-04-25").model_dump(mode="json")
    result = {"id": "a", "extraction": ours, "disposition": "not_pay"}
    decision, due = mistakes.explained(result)
    assert (decision["text"], decision["ours"]) == ("The right decision: Pay", "We said: Don’t pay")
    assert (due["text"], due["ours"]) == ("Due: 27 March 2026", "We read: 25 April 2026")
    assert due["fields"] == "due"


def test_every_scored_field_has_a_name():
    fields = {field.value for field in ExtractionScoringField} - {ADDRESS}
    fields |= {f"{ADDRESS}.{part}" for part in ExtractedAddress.model_fields}
    assert set(mistakes.FIELDS) == fields


def test_kaggle_scores_are_those_better_than_before(monkeypatch, tmp_path):
    runs = tmp_path / "runs.csv"
    runs.write_text("commit,kaggle_public\na,0.9\nb,\nc,0.95\nd,0.91\ne,0.95\n", encoding="utf-8")
    monkeypatch.setattr(mistakes, "RUNS", runs)
    assert mistakes.kaggle_scores() == [0.9, 0.95]
