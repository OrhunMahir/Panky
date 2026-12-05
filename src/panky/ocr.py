"""Open-source OCR (RapidOCR, PP-OCR models, Apache-2.0) as reading help for Apertus.

The OCR text is evidence that Apertus reads; it never decides anything on its own. Results are cached per page.
"""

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
# "q": the page as transcribed by an open-weight vision model (Qwen3-VL-4B-Instruct, Apache-2.0, 4-bit MLX) with
# panky/vlm_transcribe.py; Apertus still extracts every field from that text (rule 6a(i)). Only read from the cache.
# "v": the first reading is the second look's view of each page (view_text: 4.5x, grey, contrast stretched,
# straightened, small models), so a third run reads the invoices from a different image of them.
MARGIN = 0.05  # how much more confident the OCR must be of the other reading of a line to take it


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
        "EngineConfig.onnxruntime.intra_op_num_threads": 2,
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


def lines_from_boxes(boxes, texts) -> list[str]:
    """Group word boxes into reading-order lines: same row if their vertical spans overlap enough."""
    items = []
    for box, text in zip(boxes, texts, strict=True):
        ys, xs = [p[1] for p in box], [p[0] for p in box]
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
    boxes, texts = better_lines(engine(fresh)(image), plain_engine(fresh)(image))
    return "\n".join(lines_from_boxes(boxes, texts))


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
    name = f"{pdf_path.name}:{pdf_path.stat().st_size}:{page_index}:{scale}:{READER}"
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
    boxes, texts = better_lines(view_engine(True)(image), view_engine(False)(image))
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
