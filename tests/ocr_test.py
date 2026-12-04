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
        found = SimpleNamespace(boxes=None, txts=None) if text is None else SimpleNamespace(boxes=[BOX], txts=[text])
        return lambda image: found

    monkeypatch.setattr(ocr, "engine", engine)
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
