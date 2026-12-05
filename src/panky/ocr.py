"""Open-source OCR (RapidOCR, PP-OCR models, Apache-2.0) as reading help for Apertus.

The OCR text is evidence that Apertus reads; it never decides anything on its own. Results are cached per page.
"""

import copy
import dataclasses
import hashlib
import json
import os
import threading
from pathlib import Path

import numpy as np
import pypdfium2 as pdfium

from .qr import PDFIUM_LOCK

CACHE = Path("cache/ocr")
MAX_PIXELS = 40_000_000  # refuse absurd page sizes (decompression-bomb guard)
INK = 0.001  # a page with a larger share of dark pixels is not blank
ENGINE_LOCK = threading.Lock()
_engine = None
_plain_engine = None
# The way a page is read, part of the cache key. "2": two readings per line (see read) with the PP-OCRv6 small
# models RapidOCR ships. "m2" (PANKY_READER=m2): the same two readings with the PP-OCRv6 medium models, which
# RapidOCR downloads on first use (sha256 det 92078b73..., rec eef44482...; about 2.5 times slower). On damaged
# copies of dev the medium models read 0.933 of the fields against 0.919 and refuse 11 good invoices against 15.
READER = os.environ.get("PANKY_READER", "2")
if READER not in ("2", "m2", "v", "q"):
    raise ValueError(f"PANKY_READER must be 2, m2, v or q, not {READER!r}")
# "q": the page as transcribed by an open-weights vision model; Apertus still extracts every field from that text
# (rule B6(a)(i)). Only read from the cache. The committed transcriptions of the test pages are those of
# Qwen3-VL-32B-Instruct (panky/vlm_transcribe_job.py); panky/vlm_transcribe.py is the first trial with the 4B model.
# "v": the first reading is the second look's view of each page (view_text: 4.5x, grey, contrast stretched,
# straightened, small models), so a third run reads the invoices from a different image of them.
# How the lines of a page are put into rows, part of the cache key as well. "": by their height on the page, as
# the committed pages were read. "level" (PANKY_ROWS=level): along the tilt of the page (lines_from_boxes with
# level), for a second run of the same invoices (panky.second_opinion).
ROWS = os.environ.get("PANKY_ROWS", "")
if ROWS not in ("", "level"):
    raise ValueError(f"PANKY_ROWS must be empty or level, not {ROWS!r}")
# Speed settings for a deployment; neither is part of the cache key, and the defaults are how the committed pages
# were read. PANKY_OCR_ONE_DETECTION=1: the two readings of a page share one detection (two_readings).
# PANKY_OCR_THREADS: onnxruntime threads of the medium models (2 suits 8 invoices in parallel; one invoice at a
# time can use every core).
ONE_DETECTION = os.environ.get("PANKY_OCR_ONE_DETECTION", "") == "1"
THREADS = int(os.environ.get("PANKY_OCR_THREADS", "2"))
MARGIN = 0.05  # how much more confident the OCR must be of the other reading of a line to take it
TILT = 1.0  # degrees: on a page whose text lines lie flatter than this, rows are formed as on a straight page
STEEP = 0.2  # a slope beyond this is no text line of an upright page (a page lying on its side)


def reader_params() -> dict:
    """RapidOCR's parameters for READER: none for the small models it ships."""
    if READER != "m2":
        return {}
    from rapidocr import ModelType, OCRVersion

    return {
        "Det.model_type": ModelType.MEDIUM,
        "Rec.model_type": ModelType.MEDIUM,
        "Det.ocr_version": OCRVersion.PPOCRV6,
        "Rec.ocr_version": OCRVersion.PPOCRV6,
        "EngineConfig.onnxruntime.intra_op_num_threads": THREADS,
    }


class OcrError(RuntimeError):
    """The OCR read nothing from pages that are not blank: the invoice is reported, not read as empty."""


def engine(fresh: bool = False):
    """The one OCR engine of this process. It is built under a lock: the first invoices of a run arrive on
    several threads at once, and each would otherwise load (on a new machine: download) the models itself."""
    global _engine
    with ENGINE_LOCK:
        if _engine is None or fresh:
            from rapidocr import RapidOCR

            params = reader_params()
            _engine = RapidOCR(params=params) if params else RapidOCR()
        return _engine


def plain_engine(fresh: bool = False):
    """The same OCR without its guess whether a line stands on its head (see read). Same models, nothing to load
    from the network."""
    global _plain_engine
    with ENGINE_LOCK:
        if _plain_engine is None or fresh:
            from rapidocr import RapidOCR

            _plain_engine = RapidOCR(params={**reader_params(), "Global.use_cls": False})
        return _plain_engine


def corners(box) -> tuple[int, ...]:
    return tuple(round(float(value)) for point in box for value in point)


def better_lines(first, second) -> tuple[list, list[str]]:
    """Per detected line, the reading the OCR is clearly more confident of; (boxes, texts) for lines_from_boxes.

    Both readings find the same boxes. They differ where the first one turned a line by 180 degrees before
    reading it; a line that only one of them could read at all is kept.
    """
    if first.boxes is None:
        return (list(second.boxes), list(second.txts)) if second.boxes is not None else ([], [])
    boxes, texts, scores = list(first.boxes), list(first.txts), list(first.scores)
    if second.boxes is None:
        return boxes, texts
    place = {corners(box): at for at, box in enumerate(boxes)}
    for box, text, score in zip(second.boxes, second.txts, second.scores, strict=True):
        at = place.get(corners(box))
        if at is None:
            boxes.append(box)
            texts.append(text)
        elif score > scores[at] + MARGIN:
            texts[at] = text
    return boxes, texts


def tilt(boxes) -> tuple[float, float, float, float] | None:
    """How the text lines of a tilted page lie: (a, b, top, bottom) with slope = a + b * y for a line at height
    y between top and bottom (and the slope of top or bottom beyond them). None when the page lies straight
    (no line tilted by more than TILT degrees) or shows too few long lines to tell.

    b is not 0 on a photo taken at an angle, where the lines run together towards one side. a and b come
    from the median slope of the upper and of the lower half of the long line boxes, so single boxes (a
    stamp, a signature, a wrongly cut line) do not move them. Where the two halves stand close together (a
    page with a footer only) one slope holds for the page, and no slope is carried further beyond the two
    medians than they are apart: a line far from all others is not turned by a slope nothing shows there."""
    found = []
    for box in boxes:
        (x0, y0), (x1, y1), (x2, y2), (x3, y3) = [(float(x), float(y)) for x, y in box]
        long_side, short_side = np.hypot(x1 - x0, y1 - y0), np.hypot(x3 - x0, y3 - y0)
        if long_side > 4 * max(short_side, 1.0) and abs(x1 - x0) > 1 and abs(x2 - x3) > 1:
            slope = ((y1 - y0) / (x1 - x0) + (y2 - y3) / (x2 - x3)) / 2
            if abs(slope) < STEEP:
                found.append(((y0 + y1 + y2 + y3) / 4, slope))
    if len(found) < 6:
        return None
    found.sort()
    upper, lower = found[: len(found) // 2], found[len(found) // 2 :]
    y_up, s_up = float(np.median([y for y, _ in upper])), float(np.median([s for _, s in upper]))
    y_low, s_low = float(np.median([y for y, _ in lower])), float(np.median([s for _, s in lower]))
    apart = y_low - y_up
    ys = [float(p[1]) for box in boxes for p in box]
    if apart < 0.1 * (max(ys) - min(ys)):
        a, b = float(np.median([s for _, s in found])), 0.0
    else:
        b = (s_low - s_up) / apart
        a = s_up - b * y_up
    top, bottom = max(found[0][0], y_up - apart), min(found[-1][0], y_low + apart)
    if max(abs(a + b * top), abs(a + b * bottom)) <= np.tan(np.radians(TILT)):
        return None
    return a, b, top, bottom


def lines_from_boxes(boxes, texts, level: bool = False) -> list[str]:
    """Group word boxes into reading-order lines: same row if their vertical spans overlap enough.

    level: on a page whose lines lie tilted by more than TILT degrees (a photo, a scan put in askew), rows are
    formed along the tilt. Without it the right end of a line stands a row lower (or higher) than its left
    end, and an amount is joined to the label of the line above it: on a dev photo tilted by 3 degrees the rows
    read 'Total   973.62' and 'CHF 12 993.62', where the page prints 'zuzüglich MWST ... 973.62' and
    'Total   CHF 12 993.62'. Each box is set level around the middle of the page by the slope of the lines at
    its height; what stands in a box and the order inside a row (by the left edge) stay as they are. A page
    that lies straight keeps exactly the rows it had."""
    lie = tilt(boxes) if level else None
    middle = 0.0
    if lie:
        xs = [float(p[0]) for box in boxes for p in box]
        middle = (min(xs) + max(xs)) / 2
    items = []
    for box, text in zip(boxes, texts, strict=True):
        ys, xs = [p[1] for p in box], [p[0] for p in box]
        if lie:
            a, b, top, bottom = lie
            slope = a + b * min(max(sum(float(y) for y in ys) / len(ys), top), bottom)
            ys = [float(y) - slope * (float(x) - middle) for x, y in zip(xs, ys, strict=True)]
        items.append((min(ys), max(ys), min(xs), text))
    items.sort(key=lambda i: (i[0] + i[1]) / 2)
    rows: list[list] = []
    for top, bottom, left, text in items:
        if rows:
            r_top, r_bottom = rows[-1][0], rows[-1][1]
            overlap = min(bottom, r_bottom) - max(top, r_top)
            if overlap > 0.5 * min(bottom - top, r_bottom - r_top):
                rows[-1][2].append((left, text))
                rows[-1][0], rows[-1][1] = min(top, r_top), max(bottom, r_bottom)
                continue
        rows.append([top, bottom, [(left, text)]])
    return ["   ".join(t for _, t in sorted(r[2])) for r in rows]


def page_count(pdf_path: Path) -> int:
    with PDFIUM_LOCK:
        return len(pdfium.PdfDocument(str(pdf_path)))


def render(pdf_path: Path, page_index: int, scale: float) -> np.ndarray:
    with PDFIUM_LOCK:
        page = pdfium.PdfDocument(str(pdf_path))[page_index]
        width, height = page.get_size()
        if width * height * scale * scale > MAX_PIXELS:
            scale = (MAX_PIXELS / (width * height)) ** 0.5
        return np.array(page.render(scale=scale).to_pil().convert("RGB"))


def has_ink(image: np.ndarray) -> bool:
    """Whether something is printed on the page (dark pixels), so an empty OCR answer cannot be right."""
    return float((image.min(axis=2) < 128).mean()) > INK


def read(image: np.ndarray, fresh: bool = False) -> str:
    """The text of a page. Every line is read twice and the reading the OCR is more confident of is kept.

    The OCR guesses for each line whether it stands on its head and turns it before reading. On an upright page
    that guess is sometimes wrong, mostly for long lines, and the line is then read as noise: the line
    'INVOICE DATE 01.04.2025 · PAY BY 11.04.2025 · INVOICE NO 0001/2025' came out as 'IN 20 0 250000 02 000
    002025.'. The second reading skips the guess; on a page that really is upside down the first one wins.
    """
    boxes, texts = better_lines(*both(image, engine(fresh), plain_engine(fresh)))
    return "\n".join(lines_from_boxes(boxes, texts, level=bool(ROWS)))


def both(image: np.ndarray, with_cls, without_cls) -> tuple:
    """The two readings of a page: each engine on its own, as the committed pages were read, or with one
    detection for both (two_readings) when PANKY_OCR_ONE_DETECTION=1."""
    if ONE_DETECTION:
        return two_readings(image, with_cls, without_cls)
    return with_cls(image), without_cls(image)


def two_readings(image: np.ndarray, with_cls, without_cls) -> tuple:
    """(with_cls(image), without_cls(image)) for about half the work: the page is detected once, and its lines
    are recognised a second time only when the first reading turned one of them.

    The two engines must hold the same models and settings and differ only in the guess whether a line stands on
    its head (engine and plain_engine, or the two view engines). Then both find the same boxes and cut out the
    same line images, and a second recognition can differ from the first only if a line image differs, that
    is if the guess turned one. Without a turned line the second reading is the first one. With one, the
    unturned line images are recognised again, all of them, so the recogniser forms the batches a run of
    without_cls would form. The steps are RapidOCR's own (run_ocr_steps, build_final_output), in its order.

    Measured on dev (4 vCPU): 2.1 s instead of 4.0 s per page, and the same text character for character on
    every page compared. Anything that is no RapidOCR pipeline (the doubles of the tests) is called as it is.
    """
    if not hasattr(with_cls, "run_ocr_steps") or not hasattr(without_cls, "build_final_output"):
        return with_cls(image), without_cls(image)
    original = with_cls.load_img(image)
    page, record = with_cls.preprocess_img(original)
    found, cls, recognised, lines = with_cls.run_ocr_steps(page, record)
    if found.boxes is None or cls.img_list is None or recognised.txts is None:
        # nothing found, or a step gave up: there is no work to share, each engine answers for itself
        return with_cls.build_final_output(original, found, cls, recognised, lines, record), without_cls(image)
    turned = any(not np.array_equal(line, kept) for line, kept in zip(lines, cls.img_list, strict=True))
    # build_final_output filters what it is given in place, so the second reading gets its own copies first
    again = with_cls.recognize_txt(lines) if turned else dataclasses.replace(recognised, imgs=lines)
    found_again = copy.deepcopy(found)
    first = with_cls.build_final_output(original, found, cls, recognised, lines, record)
    second = without_cls.build_final_output(original, found_again, type(cls)(), again, lines, record)
    return first, second


def read_page(pdf_path: Path, page_index: int, scale: float = 3.0) -> tuple[str, bool]:
    """The page's text, and whether it can be relied on.

    An empty answer for a page that is not blank is tried once more with a newly loaded engine. If it stays
    empty it is not relied on and never written to the cache, so a failed run cannot leave blank pages behind
    for the next one.
    """
    if READER == "v":  # the third reader reads the second look's view (view_text)
        text = view_page(pdf_path, page_index)
        return text, bool(text.strip()) or not has_ink(render(pdf_path, page_index, scale))
    if READER == "q":
        name = f"{pdf_path.name}:{pdf_path.stat().st_size}:{page_index}:q"
        cached = CACHE / f"{hashlib.sha256(name.encode()).hexdigest()}.json"
        if not cached.exists():  # the vision model runs outside the pipeline; a missing page is an error, never a guess
            raise OcrError(f"{pdf_path.name} page {page_index + 1}: no vision-model transcription in {CACHE}")
        text = json.loads(cached.read_text())["text"]
        return text, bool(text.strip())
    name = f"{pdf_path.name}:{pdf_path.stat().st_size}:{page_index}:{scale}:{READER}" + (":level1" if ROWS else "")
    key = hashlib.sha256(name.encode()).hexdigest()
    cached = CACHE / f"{key}.json"
    if cached.exists():
        text = json.loads(cached.read_text())["text"]
        if text.strip():
            return text, True
    image = render(pdf_path, page_index, scale)
    text = read(image)
    if not text.strip() and has_ink(image):
        text = read(image, fresh=True)
        if not text.strip():
            return "", False
    CACHE.mkdir(parents=True, exist_ok=True)
    partial = cached.with_suffix(f".{os.getpid()}.{threading.get_ident()}.tmp")
    partial.write_text(json.dumps({"text": text}))
    partial.replace(cached)  # a reader never sees half a file
    return text, True


def page_text(pdf_path: Path, page_index: int, scale: float = 3.0) -> str:
    return read_page(pdf_path, page_index, scale)[0]


def document_text(pdf_path: Path) -> str:
    if READER == "v":
        return view_text(pdf_path)
    pages = [read_page(pdf_path, i) for i in range(page_count(pdf_path))]
    if pages and not any(text.strip() for text, _ in pages) and not all(reliable for _, reliable in pages):
        raise OcrError(f"{pdf_path.name}: the OCR read no text from {len(pages)} page(s) that are not blank")
    return "\n\n".join(f"[page {i + 1}]\n{text}" for i, (text, _) in enumerate(pages))


VIEW = "view1"  # the second view of a page (view_text): part of its cache key, apart from the first reading's
VIEW_SCALE = 4.5  # a higher resolution than read_page's 3.0
# The second view has its own engines, fixed to the small PP-OCRv6 models it was measured and cached with, and
# its own cache key ("2" is the READER the committed views were read with). A change of the first reading's
# OCR (READER, engine models) leaves the second view and its committed cache as they are.
VIEW_READER = "2"
VIEW_MODELS = {"Det": ("PP-OCRv6", "small"), "Rec": ("PP-OCRv6", "small"), "Cls": ("PP-OCRv4", "mobile")}
_view_engines: dict[bool, object] = {}


def view_engine(cls: bool):
    """The second view's engine: with the guess whether a line stands on its head (cls), or without."""
    with ENGINE_LOCK:
        if cls not in _view_engines:
            from rapidocr import ModelType, OCRVersion, RapidOCR

            models = {}
            for part, (version, size) in VIEW_MODELS.items():
                models[f"{part}.ocr_version"], models[f"{part}.model_type"] = OCRVersion(version), ModelType(size)
            _view_engines[cls] = RapidOCR(params={**models, "Global.use_cls": cls})
        return _view_engines[cls]


def skew(image: np.ndarray) -> float:
    """The angle in degrees by which the text lines of a page are tilted: the median slope of the wide line boxes
    the OCR detects (0 when it finds too few)."""
    found = view_engine(True)(image)
    angles = []
    for box in found.boxes if found.boxes is not None else []:
        (x0, y0), (x1, y1) = box[0], box[1]
        width, height = abs(x1 - x0), abs(float(box[3][1]) - float(box[0][1]))
        if width > 3 * max(height, 1):
            angles.append(float(np.degrees(np.arctan2(y1 - y0, x1 - x0))))
    return float(np.median(angles)) if len(angles) >= 5 else 0.0


def view(image: np.ndarray) -> np.ndarray:
    """Another view of a page for a second reading: grey, contrast stretched, and turned straight when its
    lines are tilted by more than a third of a degree."""
    from PIL import Image, ImageOps

    grey = ImageOps.autocontrast(Image.fromarray(image).convert("L"), cutoff=1)
    angle = skew(image)
    if 0.33 < abs(angle) < 15:
        grey = grey.rotate(angle, resample=Image.BICUBIC, expand=True, fillcolor=255)
    return np.array(grey.convert("RGB"))


def view_text(pdf_path: Path) -> str:
    """The pages read a second time, from another view (higher resolution, straightened, more contrast) than
    document_text. Used only to read a field again before an invoice is refused for it (panky.reread)."""
    pages = [view_page(pdf_path, index) for index in range(page_count(pdf_path))]
    return "\n\n".join(f"[page {index + 1}]\n{text}" for index, text in enumerate(pages))


def view_page(pdf_path: Path, index: int) -> str:
    """One page of view_text, cached under its own key."""
    name = f"{pdf_path.name}:{pdf_path.stat().st_size}:{index}:{VIEW_SCALE}:{VIEW_READER}:{VIEW}"
    cached = CACHE / f"{hashlib.sha256(name.encode()).hexdigest()}.json"
    if cached.exists():
        return json.loads(cached.read_text())["text"]
    image = view(render(pdf_path, index, VIEW_SCALE))
    boxes, texts = better_lines(*both(image, view_engine(True), view_engine(False)))
    text = "\n".join(lines_from_boxes(boxes, texts))
    if text.strip():
        CACHE.mkdir(parents=True, exist_ok=True)
        partial = cached.with_suffix(f".{os.getpid()}.{threading.get_ident()}.tmp")
        partial.write_text(json.dumps({"text": text}))
        partial.replace(cached)
    return text


def _warm(path: Path) -> str:
    document_text(path)
    return path.stem


if __name__ == "__main__":  # fill the OCR cache for all invoices: uv run python -m panky.ocr
    import os
    from concurrent.futures import ProcessPoolExecutor

    files = sorted(Path("data/train").glob("*.pdf")) + sorted(Path("data/test").glob("*.pdf"))
    with ProcessPoolExecutor(int(os.environ.get("OCR_WORKERS", "3"))) as pool:
        for i, _ in enumerate(pool.map(_warm, files), 1):
            if i % 50 == 0:
                print(i, "done", flush=True)
