"""Tests of src/panky/ocr.py without the OCR models: an empty reading of a printed page is never kept."""

from dataclasses import dataclass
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


def photo(slope: float, keystone: float = 0.0, rows: int = 8) -> tuple[list, list]:
    """The line boxes of a page with a label at the left and an amount at the right of every row, as a camera
    held askew shows them: every line runs with the slope of its height on the page (slope + keystone * y)."""
    boxes, texts = [], []
    for row in range(rows):
        y = 200 + 60 * row
        lean = slope + keystone * y
        for left, right, text in ((100, 700, f"label {row}"), (1400, 1700, f"amount {row}")):
            top_left, top_right = y + lean * (left - 900), y + lean * (right - 900)
            boxes.append([[left, top_left], [right, top_right], [right, top_right + 36], [left, top_left + 36]])
            texts.append(text)
    return boxes, texts


EACH_AMOUNT_AT_ITS_LABEL = [f"label {row}   amount {row}" for row in range(8)]


def test_on_a_tilted_page_an_amount_stays_in_the_row_of_its_label():
    boxes, texts = photo(slope=0.05)  # about 3 degrees: the right end of a line stands a row lower than its left
    assert ocr.lines_from_boxes(boxes, texts) != EACH_AMOUNT_AT_ITS_LABEL
    assert ocr.lines_from_boxes(boxes, texts, level=True) == EACH_AMOUNT_AT_ITS_LABEL


def test_rows_follow_lines_that_run_together_on_a_photo_taken_at_an_angle():
    boxes, texts = photo(slope=-0.03, keystone=0.0002)  # tilted one way at the top, the other way at the bottom
    assert ocr.lines_from_boxes(boxes, texts, level=True) == EACH_AMOUNT_AT_ITS_LABEL


def test_a_page_that_lies_straight_keeps_its_rows():
    boxes, texts = photo(slope=0.01)  # about half a degree, below ocr.TILT
    assert ocr.tilt(boxes) is None
    assert ocr.lines_from_boxes(boxes, texts, level=True) == ocr.lines_from_boxes(boxes, texts)


def test_a_page_with_too_few_long_lines_keeps_its_rows():
    boxes, texts = photo(slope=0.05, rows=2)
    assert ocr.tilt(boxes) is None
    assert ocr.lines_from_boxes(boxes, texts, level=True) == ocr.lines_from_boxes(boxes, texts)


def test_a_page_lying_on_its_side_keeps_its_rows():
    boxes = [[[x, 100], [x + 30, 100], [x + 30, 700], [x, 700]] for x in range(100, 900, 100)]  # lines run downwards
    texts = [f"line {i}" for i in range(len(boxes))]
    assert ocr.tilt(boxes) is None
    assert ocr.lines_from_boxes(boxes, texts, level=True) == ocr.lines_from_boxes(boxes, texts)


def test_a_footer_alone_on_a_page_is_set_level_by_one_slope():
    boxes, texts = photo(slope=0.03, keystone=0.0001, rows=6)  # six lines close together, no two alike in slope
    boxes = [[[x, y + 2000] for x, y in box] for box in boxes]
    boxes.append([[100, 100], [900, 100], [900, 136], [100, 136]])  # and one line far above them
    texts.append("heading")
    lie = ocr.tilt(boxes)
    assert lie is not None and lie[1] == 0.0
    assert ocr.lines_from_boxes(boxes, texts, level=True) == ["heading", *EACH_AMOUNT_AT_ITS_LABEL[:6]]


def test_rows_along_the_tilt_have_a_cache_entry_of_their_own(invoice, monkeypatch):
    monkeypatch.setattr(ocr, "render", lambda path, index, scale: PRINTED)
    answers(monkeypatch, "Rechnung 2024-0007")
    ocr.page_text(invoice, 0)
    monkeypatch.setattr(ocr, "ROWS", "level")
    calls = answers(monkeypatch, "Rechnung 2024-0007")
    ocr.page_text(invoice, 0)
    assert len(calls) == 1 and len(list(ocr.CACHE.glob("*.json"))) == 2


@dataclass
class Found:
    boxes: list | None = None


@dataclass
class Guess:
    img_list: list | None = None


@dataclass
class Recognised:
    imgs: list | None = None
    txts: tuple | None = None
    scores: tuple = ()


class Pipeline:
    """A double of a RapidOCR pipeline with its steps. A line image holds one number and is read as that number;
    the guess turns the lines in `turns` (a turned line holds the negative number). Counts the work done."""

    def __init__(self, turns=(), lines=3):
        self.turns, self.lines, self.detections, self.recognitions, self.calls = set(turns), lines, 0, 0, 0

    def load_img(self, image):
        return image

    def preprocess_img(self, image):
        return image, {}

    def run_ocr_steps(self, page, record):
        self.detections += 1
        if not self.lines:
            return Found(), Guess(), Recognised(), []
        lines = [np.full((2, 4), at + 1) for at in range(self.lines)]
        kept = [-line if at in self.turns else line.copy() for at, line in enumerate(lines)]
        return Found([[at] for at in range(self.lines)]), Guess(kept), self.recognize_txt(kept), lines

    def recognize_txt(self, lines):
        self.recognitions += 1
        return Recognised(lines, tuple(str(int(line[0, 0])) for line in lines), tuple(0.9 for _ in lines))

    def build_final_output(self, original, found, guess, recognised, lines, record):
        if found.boxes is None:
            return NOTHING
        answer = SimpleNamespace(boxes=list(found.boxes), txts=recognised.txts, scores=recognised.scores)
        found.boxes, recognised.txts = None, None  # like RapidOCR, it changes what it was given
        return answer

    def __call__(self, image):
        self.calls += 1
        return self.build_final_output(image, *self.run_ocr_steps(image, {}), {})


def test_a_page_without_a_turned_line_is_detected_and_recognised_once():
    with_guess, without = Pipeline(), Pipeline()
    first, second = ocr.two_readings(PRINTED, with_guess, without)
    assert first.txts == second.txts == ("1", "2", "3") and first.boxes == second.boxes == [[0], [1], [2]]
    assert (with_guess.detections, with_guess.recognitions) == (1, 1)
    assert (without.detections, without.recognitions, without.calls) == (0, 0, 0)


def test_a_turned_line_is_recognised_again_as_it_stands_without_a_second_detection():
    with_guess, without = Pipeline(turns={1}), Pipeline()
    first, second = ocr.two_readings(PRINTED, with_guess, without)
    assert first.txts == ("1", "-2", "3")  # the reading with the guess read the turned line
    assert second.txts == ("1", "2", "3")  # the reading without it read the line as it stands
    assert (with_guess.detections, with_guess.recognitions) == (1, 2)
    assert (without.detections, without.calls) == (0, 0)


def test_a_page_on_which_nothing_is_found_is_left_to_each_engine():
    with_guess, without = Pipeline(lines=0), Pipeline(lines=0)
    first, second = ocr.two_readings(BLANK, with_guess, without)
    assert first is NOTHING and second is NOTHING
    assert with_guess.detections == 1 and without.calls == 1
