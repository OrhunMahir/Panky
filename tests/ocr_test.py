"""Tests of src/panky/ocr.py without the OCR models: an empty reading of a printed page is never kept."""

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from panky import ocr

PRINTED = np.full((100, 100, 3), 255, dtype=np.uint8)
PRINTED[40:60, 10:90] = 0  # a black bar: the page is not blank
BLANK = np.full((100, 100, 3), 255, dtype=np.uint8)
BOX = [[0, 0], [10, 0], [10, 5], [0, 5]]
LOWER = [[0, 20], [10, 20], [10, 25], [0, 25]]
NOTHING = SimpleNamespace(boxes=None, txts=None, scores=None)


def reading(*lines):
    """An OCR answer: (box, text, confidence) per line."""
    return SimpleNamespace(boxes=[b for b, _, _ in lines], txts=[t for _, t, _ in lines], scores=[c for _, _, c in lines])


@pytest.fixture
def invoice(tmp_path, monkeypatch):
    """A one-page file whose rendering and OCR answers the test sets."""
    monkeypatch.setattr(ocr, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(ocr, "page_count", lambda path: 1)
    path = tmp_path / "invoice.pdf"
    path.write_bytes(b"%PDF")
    return path


def answers(monkeypatch, *texts):
    """The engine gives these answers in turn (None: it finds nothing); returns the list of calls made."""
    calls = []
    left = list(texts)

    def engine(fresh=False):
        calls.append(fresh)
        text = left.pop(0)
        found = NOTHING if text is None else SimpleNamespace(boxes=[BOX], txts=[text], scores=[0.99])
        return lambda image: found

    monkeypatch.setattr(ocr, "engine", engine)
    monkeypatch.setattr(ocr, "plain_engine", lambda fresh=False: lambda image: NOTHING)  # the second reading
    return calls


def test_a_page_that_reads_empty_although_printed_is_tried_again_and_not_cached(invoice, monkeypatch):
    monkeypatch.setattr(ocr, "render", lambda path, index, scale: PRINTED)
    calls = answers(monkeypatch, None, None)
    with pytest.raises(ocr.OcrError, match="no text from 1 page"):
        ocr.document_text(invoice)
    assert calls == [False, True]  # the second try loads the engine anew
    assert not list(ocr.CACHE.glob("*.json")) if ocr.CACHE.exists() else True
    # the next run reads the page properly: nothing blank was left behind
    answers(monkeypatch, "Rechnung 2024-0007")
    assert ocr.document_text(invoice) == "[page 1]\nRechnung 2024-0007"


def test_the_second_try_can_read_the_page(invoice, monkeypatch):
    monkeypatch.setattr(ocr, "render", lambda path, index, scale: PRINTED)
    answers(monkeypatch, None, "Total CHF 10.00")
    assert ocr.document_text(invoice) == "[page 1]\nTotal CHF 10.00"
    answers(monkeypatch)  # the cache answers: the engine is not asked again
    assert ocr.page_text(invoice, 0) == "Total CHF 10.00"


def test_a_blank_page_is_read_as_empty_without_an_error(invoice, monkeypatch):
    monkeypatch.setattr(ocr, "render", lambda path, index, scale: BLANK)
    calls = answers(monkeypatch, None)
    assert ocr.document_text(invoice) == "[page 1]\n"
    assert calls == [False]


def test_an_empty_page_among_read_pages_does_not_stop_the_invoice(invoice, monkeypatch):
    monkeypatch.setattr(ocr, "page_count", lambda path: 2)
    monkeypatch.setattr(ocr, "render", lambda path, index, scale: PRINTED)
    answers(monkeypatch, "Rechnung 2024-0007", None, None)
    assert ocr.document_text(invoice) == "[page 1]\nRechnung 2024-0007\n\n[page 2]\n"


def test_an_empty_cache_entry_from_an_earlier_run_is_read_again(invoice, monkeypatch):
    monkeypatch.setattr(ocr, "render", lambda path, index, scale: PRINTED)
    answers(monkeypatch, "Rechnung 2024-0007")
    ocr.page_text(invoice, 0)
    (entry,) = ocr.CACHE.glob("*.json")
    entry.write_text('{"text": ""}')  # as a failed run of the old code left it
    answers(monkeypatch, "Rechnung 2024-0007")
    assert ocr.page_text(invoice, 0) == "Rechnung 2024-0007"


def test_a_line_the_ocr_turned_upside_down_is_taken_from_the_reading_without_that_step(monkeypatch):
    garbled = reading((BOX, "IN 20 0 250000 02 000 002025.", 0.62), (LOWER, "Total CHF 10.00", 0.99))
    plain = reading((BOX, "INVOICE DATE 01.04.2025 · PAY BY 11.04.2025", 0.98), (LOWER, "Total CHF 10.00", 0.99))
    monkeypatch.setattr(ocr, "engine", lambda fresh=False: lambda image: garbled)
    monkeypatch.setattr(ocr, "plain_engine", lambda fresh=False: lambda image: plain)
    assert ocr.read(PRINTED) == "INVOICE DATE 01.04.2025 · PAY BY 11.04.2025\nTotal CHF 10.00"


def test_the_first_reading_stays_unless_the_other_is_clearly_more_confident():
    first = reading((BOX, "Rechnung 2024-0007", 0.93))
    assert ocr.better_lines(first, reading((BOX, "L000-4202 gnunhceR", 0.55))) == ([BOX], ["Rechnung 2024-0007"])
    assert ocr.better_lines(first, reading((BOX, "Rechnung 2024-0001", 0.95)))[1] == ["Rechnung 2024-0007"]  # within the margin
    assert ocr.better_lines(first, NOTHING) == ([BOX], ["Rechnung 2024-0007"])
    # a line only one reading could read at all is kept, whichever reading it is
    assert ocr.better_lines(first, reading((LOWER, "Total CHF 10.00", 0.9))) == ([BOX, LOWER], ["Rechnung 2024-0007", "Total CHF 10.00"])
    assert ocr.better_lines(NOTHING, first) == ([BOX], ["Rechnung 2024-0007"])
    assert ocr.better_lines(NOTHING, NOTHING) == ([], [])


def test_the_engine_is_built_once(monkeypatch):
    import sys
    from concurrent.futures import ThreadPoolExecutor

    built = []
    monkeypatch.setitem(sys.modules, "rapidocr", SimpleNamespace(RapidOCR=lambda: built.append(1) or object()))
    monkeypatch.setattr(ocr, "_engine", None)
    with ThreadPoolExecutor(8) as pool:
        engines = list(pool.map(lambda _: ocr.engine(), range(32)))
    assert len(built) == 1 and len({id(e) for e in engines}) == 1
    assert Path(ocr.__file__).exists()
