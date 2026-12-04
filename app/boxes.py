"""Where the words of an invoice are on its pages, so that the site can highlight them.

    uv run --group demo python app/boxes.py    (reads every dev invoice once, stopped ones first)

A page that was never read is read when somebody opens the invoice, which takes a few seconds.
"""

import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from panky import ocr

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "cache" / "boxes"
RECORDED = ROOT / "app" / "recorded" / "boxes"
SCALE = 3.0


def page_boxes(pdf: Path, page: int) -> list[dict]:
    """The lines of text of a page, each with its four corners as shares of the page's size, and
    with the middle of each of its characters (not the spaces) as a share of the line's length."""
    name = f"{pdf.stem}-{page}.json"
    for folder in (RECORDED, CACHE):
        if (folder / name).exists():
            return json.loads((folder / name).read_text(encoding="utf-8"))
    return read_page(pdf, page)


def read_page(pdf: Path, page: int) -> list[dict]:
    name = f"{pdf.stem}-{page}.json"
    image = ocr.render(pdf, page, SCALE)
    height, width = image.shape[:2]
    result = ocr.engine()(image, return_word_box=True, return_single_char_box=True)
    boxes = []
    if result.boxes is not None:
        for box, text, found in zip(result.boxes, result.txts, result.word_results, strict=True):
            corners = [[round(float(x) / width, 4), round(float(y) / height, 4)] for x, y in box]
            boxes.append({"text": text, "corners": corners})
            if "".join(character[0] for character in found) == "".join(text.split()):
                along = box[1] - box[0]
                middles = [np.mean(character[2], axis=0) - box[0] for character in found]
                shares = [round(float(m @ along / (along @ along)), 4) for m in middles]
                boxes[-1]["characters"] = shares
    if boxes:  # an empty answer is not kept: it may be a hiccup of the OCR
        CACHE.mkdir(parents=True, exist_ok=True)
        (CACHE / name).write_text(json.dumps(boxes, ensure_ascii=False), encoding="utf-8")
    return boxes


def _start_worker() -> None:
    from rapidocr import RapidOCR

    threads = {"EngineConfig.onnxruntime.intra_op_num_threads": 2}
    ocr._engine = RapidOCR(params=threads)


def _read(pdf: Path) -> None:
    for page in range(ocr.page_count(pdf)):
        # A page that an older version read is read again.
        if not any("characters" in box for box in page_boxes(pdf, page)):
            read_page(pdf, page)


def main() -> None:
    from results import find_pdf, load_results

    results = sorted(load_results().values(), key=lambda r: r["disposition"] == "pay")
    pdfs = [find_pdf(result["id"]) for result in results]
    with ProcessPoolExecutor(5, initializer=_start_worker) as pool:
        for count, _ in enumerate(pool.map(_read, pdfs), 1):
            if count % 25 == 0:
                print(f"{count} of {len(pdfs)} invoices", flush=True)


if __name__ == "__main__":
    main()
