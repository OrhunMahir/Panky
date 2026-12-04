"""Questions about the invoices: what Apertus makes of them is checked, and code does the sums."""

import json
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import ask


def result(name, total, due="2026-12-10", reasons=(), number="1"):
    fields = {"issuer": {"name": name, "uid": None}, "total": total, "due_on": due}
    return {"extraction": fields | {"currency": "CHF", "number": number}, "reasons": list(reasons)}


INVOICES = [
    (result("Brunner Repairs AG", 100.0), "ready"),
    (result("Brunnner Repairs AG", 300.0, due="2026-12-03"), "ready"),
    (
        result("Weber AG", 50.0, reasons=["iban_differs_from_records:x"], number="23/2026"),
        "stopped",
    ),
    ({"reasons": ["unreadable"]}, "unsure"),
]


def totals(**search):
    found = ask.find(ask.NONE | search, INVOICES, date(2026, 12, 4))
    return [r["extraction"]["total"] for r, _ in found]


def test_finds_what_was_asked_for():
    assert totals() == [300, 100, 50]
    assert totals(vendor="Brunner Repairs") == [300, 100]  # also where a letter is wrong
    assert totals(status="refused") == totals(problem="bank_account_changed") == [50]
    assert totals(invoice_number="23/2026") == [50]
    assert totals(due="overdue") == [300]
    assert totals(due="next_week", more_than=60) == [100]


def test_due_dates_at_the_end_of_the_year():
    assert ask.due_dates("next_month", date(2026, 12, 31)) == (date(2027, 1, 1), date(2027, 1, 31))
    assert ask.due_dates("this_week", date(2027, 1, 1)) == (date(2026, 12, 28), date(2027, 1, 3))


def test_every_choice_has_words():
    assert set(ask.PROBLEMS.values()) == set(ask.results.TAGS.values())


def test_apertus_cannot_make_up_a_vendor(monkeypatch):
    reply = ask.NONE | {"vendor": "Evil AG", "invoice_number": "23/2026", "status": "to_pay"}
    monkeypatch.setattr(ask.llm, "chat", lambda *_: json.dumps(reply))
    search = ask.understand("Why is 23/2026 not paid?")
    assert (search["vendor"], search["invoice_number"], search["status"]) == ("", "23/2026", "any")
    monkeypatch.setattr(ask.llm, "chat", lambda *_: "{}")
    with pytest.raises(ValueError, match="not a search"):
        ask.understand("Hello")
