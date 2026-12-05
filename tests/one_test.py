import json

import httpx

from panky import ocr, one, vlm_client
from tests.cascade_test import row


def fake_reading(vision_has: bool = True):
    calls = []

    def reading(files, reader, rows, work, stem, workers):
        calls.append((stem, [file.stem for file in files]))
        answers = {
            "a": (row("a"), []),
            "b": (row("b", disposition="not_pay") if stem == "first" else row("b"), ["missing:uid"] if stem == "first" else []),
        }
        return ({f.stem: answers[f.stem][0] for f in files}, {f.stem: answers[f.stem][1] for f in files}, 0.1, {})

    return reading, calls


def test_the_small_readings_are_run_only_for_the_invoice_that_needs_them(tmp_path, monkeypatch):
    files = [tmp_path / "a.pdf", tmp_path / "b.pdf"]
    records = tmp_path / "elsinore.sqlite"
    for file in (*files, records):
        file.write_bytes(b"x")
    reading, calls = fake_reading()
    monkeypatch.setattr(one, "reading", reading)
    monkeypatch.setattr(vlm_client, "transcribe", lambda file: 0)
    monkeypatch.setattr(vlm_client, "available", lambda file: True)
    a, b = one.answers(files, records)
    assert calls == [("first", ["a", "b"]), ("vision", ["a", "b"]), ("second", ["b"]), ("third", ["b"])]
    assert (a["disposition"], a["readings"], a["why_more_readings"]) == ("pay", ["first", "vision"], [])
    # the second reading pays the invoice the first refused for a reading reason only
    assert (b["disposition"], b["reasons"], b["why_more_readings"]) == ("pay", [], ["reading_refusal"])
    assert b["readings"] == ["first", "second", "third", "vision"]


def test_without_a_vision_reading_the_three_ocr_readings_answer(tmp_path, monkeypatch):
    files = [tmp_path / "a.pdf"]
    records = tmp_path / "elsinore.sqlite"
    for file in (*files, records):
        file.write_bytes(b"x")
    reading, calls = fake_reading()
    monkeypatch.setattr(one, "reading", reading)
    monkeypatch.setattr(vlm_client, "transcribe", lambda file: 0)
    monkeypatch.setattr(vlm_client, "available", lambda file: False)
    (a,) = one.answers(files, records)
    assert [stem for stem, _ in calls] == ["first", "second", "third"]
    assert (a["disposition"], a["readings"], a["why_more_readings"]) == ("pay", ["first", "second", "third"], ["no_vision_reading"])


def test_a_page_is_transcribed_by_the_server_once_and_cached(tmp_path, monkeypatch):
    pdf = tmp_path / "doc-x.pdf"
    pdf.write_bytes(b"%PDF-1.4 stub")
    monkeypatch.setattr(ocr, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(ocr, "page_count", lambda path: 1)
    monkeypatch.setattr(vlm_client, "page_png", lambda path, index: b"png")
    monkeypatch.delenv("VLM_BASE_URL", raising=False)
    assert vlm_client.transcribe(pdf) == 0 and not vlm_client.available(pdf)  # no server: nothing is sent
    sent = []

    def post(url, json, headers, timeout):
        sent.append((url, json))
        return httpx.Response(200, json={"choices": [{"message": {"content": "Rechnung Nr. 00012"}}]},
                              request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", post)
    monkeypatch.setenv("VLM_BASE_URL", "http://vision/v1")
    assert vlm_client.transcribe(pdf) == 1 and vlm_client.transcribe(pdf) == 0
    (url, body), = sent
    assert url == "http://vision/v1/chat/completions" and body["temperature"] == 0
    assert body["messages"][0]["content"][1]["text"].startswith("Transcribe all text")
    monkeypatch.setattr(ocr, "READER", "q")
    assert ocr.read_page(pdf, 0) == ("Rechnung Nr. 00012", True)
    assert json.loads(vlm_client.cached(pdf, 0).read_text())["trimmed"] is False
