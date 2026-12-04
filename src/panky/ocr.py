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


class OcrError(RuntimeError):
    """The OCR read nothing from pages that are not blank: the invoice is reported, not read as empty."""


def engine(fresh: bool = False):
    """The one OCR engine of this process. It is built under a lock: the first invoices of a run arrive on
    several threads at once, and each would otherwise load (on a new machine: download) the models itself."""
    global _engine
    with ENGINE_LOCK:
        if _engine is None or fresh:
            from rapidocr import RapidOCR

            _engine = RapidOCR()
        return _engine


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
    result = engine(fresh)(image)
    return "\n".join(lines_from_boxes(result.boxes, result.txts)) if result.boxes is not None else ""


def read_page(pdf_path: Path, page_index: int, scale: float = 3.0) -> tuple[str, bool]:
    """The page's text, and whether it can be relied on.

    An empty answer for a page that is not blank is tried once more with a newly loaded engine. If it stays
    empty it is not relied on and never written to the cache, so a failed run cannot leave blank pages behind
    for the next one.
    """
    key = hashlib.sha256(f"{pdf_path.name}:{pdf_path.stat().st_size}:{page_index}:{scale}".encode()).hexdigest()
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
    pages = [read_page(pdf_path, i) for i in range(page_count(pdf_path))]
    if pages and not any(text.strip() for text, _ in pages) and not all(reliable for _, reliable in pages):
        raise OcrError(f"{pdf_path.name}: the OCR read no text from {len(pages)} page(s) that are not blank")
    return "\n\n".join(f"[page {i + 1}]\n{text}" for i, (text, _) in enumerate(pages))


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
