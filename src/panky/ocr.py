"""Open-source OCR (RapidOCR, PP-OCR models, Apache-2.0) as reading help for Apertus.

The OCR text is evidence that Apertus reads; it never decides anything on its own. Results are cached per page.
"""

import hashlib
import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import pypdfium2 as pdfium

from .qr import PDFIUM_LOCK

CACHE = Path("cache/ocr")
MAX_PIXELS = 40_000_000  # refuse absurd page sizes (decompression-bomb guard)


@lru_cache(maxsize=1)
def engine():
    from rapidocr import RapidOCR

    return RapidOCR()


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


def page_text(pdf_path: Path, page_index: int, scale: float = 3.0) -> str:
    key = hashlib.sha256(f"{pdf_path.name}:{pdf_path.stat().st_size}:{page_index}:{scale}".encode()).hexdigest()
    cached = CACHE / f"{key}.json"
    if cached.exists():
        return json.loads(cached.read_text())["text"]
    with PDFIUM_LOCK:
        page = pdfium.PdfDocument(str(pdf_path))[page_index]
        width, height = page.get_size()
        if width * height * scale * scale > MAX_PIXELS:
            scale = (MAX_PIXELS / (width * height)) ** 0.5
        image = np.array(page.render(scale=scale).to_pil().convert("RGB"))
    result = engine()(image)
    text = "\n".join(lines_from_boxes(result.boxes, result.txts)) if result.boxes is not None else ""
    CACHE.mkdir(parents=True, exist_ok=True)
    cached.write_text(json.dumps({"text": text}))
    return text


def document_text(pdf_path: Path) -> str:
    with PDFIUM_LOCK:
        n = len(pdfium.PdfDocument(str(pdf_path)))
    return "\n\n".join(f"[page {i + 1}]\n{page_text(pdf_path, i)}" for i in range(n))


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
