import json
import sys
import time

import httpx
import pytest

from panky import extract, llm, run
from panky.decide import Records
from panky.run import safe_cell, with_timeout


@pytest.mark.parametrize("cell", ["=HYPERLINK(\"x\")", "+1", "-2+3", "@SUM(A1)", "\tx", "\rx"])
def test_formula_cells_are_neutralised(cell):
    assert safe_cell(cell) == "'" + cell


@pytest.mark.parametrize("cell", ["{}", "{\"number\": \"=1\"}", "doc-0123", "pay", "not_pay", ""])
def test_normal_cells_are_unchanged(cell):
    assert safe_cell(cell) == cell


def test_with_timeout_returns_the_value():
    assert with_timeout(lambda: 42, 1) == 42


def test_with_timeout_gives_up_on_a_hanging_call():
    start = time.time()
    with pytest.raises(TimeoutError):
        with_timeout(lambda: time.sleep(5), 0.2)
    assert time.time() - start < 2


def test_with_timeout_passes_errors_on():
    def boom():
        raise ValueError("bad pdf")

    with pytest.raises(ValueError, match="bad pdf"):
        with_timeout(boom, 1)


ANSWER = {"number": "2024-0001", "issued_on": "2024-01-02", "due_on": "2024-02-01", "currency": "CHF",
          "issuer_name": "Alpha AG", "total": "108.10", "subtotal": "100.00"}
PAGE = "Alpha AG  Invoice 2024-0001  2024-01-02  2024-02-01  Net CHF 100.00  Total CHF 108.10"


def reply(content: str = json.dumps(ANSWER), status: int = 200) -> httpx.Response:
    return httpx.Response(status, json={"choices": [{"message": {"content": content}}]},
                          request=httpx.Request("POST", "http://model"))


@pytest.fixture
def submission(tmp_path, monkeypatch):
    """Runs the whole (made-up) test set of two invoices; returns the exit message and the CSV."""
    test = tmp_path / "data" / "test"
    test.mkdir(parents=True)
    for name in ("doc-a", "doc-b"):
        (test / f"{name}.pdf").write_bytes(name.encode())
    (tmp_path / "data" / "submission.csv").write_text("id,extraction,disposition\ndoc-a,,\ndoc-b,,\n")
    monkeypatch.chdir(tmp_path)  # logs/ and data/ are relative
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(time, "sleep", lambda seconds: None)
    for name, value in {"LLM_NAME": "base", "LLM_NAME_STRONG": "strong", "LLM_ROUTE": "all",
                        "LLM_BASE_URL": "http://model", "LLM_API_KEY": "test"}.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(run.Records, "load", lambda path: Records(vendors=[], blacklist=[], paid=set()))
    monkeypatch.setattr(extract.qr, "find_file", lambda pdf: None)
    monkeypatch.setattr(extract.ocr, "document_text", lambda pdf: PAGE)
    monkeypatch.setattr(run, "document_text", lambda pdf: PAGE)
    monkeypatch.setattr(run, "page_count", lambda pdf: 1)
    monkeypatch.setattr(run, "read_page", lambda pdf, page: (PAGE, True))
    monkeypatch.setattr(run, "triggered", lambda reasons, raw: False)  # no second look (panky.reread): no PDF here
    monkeypatch.setattr(run.region, "triggered", lambda decision, raw: False)  # no third look either

    def start(answer, *options):
        monkeypatch.setattr(httpx, "post", lambda url, json, **_: answer(json["model"]))
        monkeypatch.setattr(sys, "argv", ["run", "--split", "test", "--out", "out.csv", *options])
        message = None
        try:
            run.main()
        except SystemExit as stop:
            message = stop.code  # a text: exit code 1
        out = tmp_path / "out.csv"
        return message, out.read_bytes().decode() if out.exists() else None

    return start


def timeout(model):
    raise httpx.ReadTimeout("too slow")


def test_a_good_submission_is_written(submission):
    message, csv = submission(lambda model: reply())
    assert message is None
    assert [line.split(",")[0] for line in csv.splitlines()] == ["id", "doc-a", "doc-b"]


@pytest.mark.parametrize(("answer", "problem"), [
    (lambda model: reply(status=429), "429"),
    (timeout, "ReadTimeout"),
    (lambda model: reply(""), "JSONDecodeError"),
    (lambda model: reply("{}"), "every field is empty"),
    # only the strong model is down: the base model must not take its place unnoticed
    (lambda model: reply(status=429) if model == "strong" else reply(), "429"),
])
def test_a_submission_with_failures_is_not_written(submission, capsys, answer, problem):
    message, csv = submission(answer)
    assert "NOT written" in message and csv is None
    assert problem in capsys.readouterr().err


def test_a_busy_server_is_asked_again(submission):
    calls = []

    def busy_at_first(model):
        calls.append(model)
        return reply(status=429) if len(calls) <= 8 else reply()

    message, csv = submission(busy_at_first)
    assert message is None and csv


def test_the_base_model_still_replaces_a_broken_answer_of_the_strong_one(submission):
    message, csv = submission(lambda model: reply("no json") if model == "strong" else reply())
    assert message is None and csv


def test_a_missing_invoice_stops_the_submission(submission, capsys):
    (run.DATA / "test" / "doc-b.pdf").unlink()
    message, csv = submission(lambda model: reply())
    assert message and csv is None and "doc-b: missing" in capsys.readouterr().err


def test_a_page_the_ocr_could_not_read_stops_the_submission(submission, monkeypatch, capsys):
    monkeypatch.setattr(run, "read_page", lambda pdf, page: ("", False))
    message, csv = submission(lambda model: reply())
    assert message and csv is None and "OCR" in capsys.readouterr().err


def test_errors_can_be_allowed_on_purpose(submission, capsys):
    message, csv = submission(timeout, "--allow-errors")
    assert message is None and csv.count("{}") == 2
    assert "PROBLEM" in capsys.readouterr().err


def test_the_base_model_never_reads_in_place_of_an_unreachable_strong_one(submission, capsys):
    asked = []

    def strong_down(model):
        asked.append(model)
        return reply(status=503) if model == "strong" else reply()

    message, csv = submission(strong_down)
    assert "NOT written" in message and csv is None
    assert "base" not in asked
