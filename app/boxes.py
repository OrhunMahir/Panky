"""Where the words of an invoice are on its pages, so that the site can highlight them.

    uv run --group demo python app/boxes.py    (reads every dev invoice once, stopped ones first)

A page that was never read is read when somebody opens the invoice, which takes a few seconds.
"""

import ctypes
import json
import multiprocessing
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from threading import Thread

import numpy as np

from panky import ocr

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "cache" / "boxes"
RECORDED = ROOT / "app" / "recorded" / "boxes"
SCALE = 3.0
WITH_PLACES = {"return_word_box": True, "return_single_char_box": True}


def page_boxes(pdf: Path, page: int) -> list[dict]:
    """The lines of text of a page, each with its four corners as shares of the page's size, and
    with the middle of each of its characters (not the spaces) as a share of the line's length."""
    name = f"{pdf.stem}-{page}.json"
    for folder in (RECORDED, CACHE):
        if (folder / name).exists():
            return json.loads((folder / name).read_text(encoding="utf-8"))
    return read_page(pdf, page)


def read_page(pdf: Path, page: int) -> list[dict]:
    image = ocr.render(pdf, page, SCALE)
    return keep(pdf, page, image.shape, ocr.engine()(image, **WITH_PLACES))


def keep(pdf: Path, page: int, size: tuple, result: object) -> list[dict]:
    name = f"{pdf.stem}-{page}.json"
    height, width = size[:2]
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


class Noting:
    """The OCR of the pipeline, which also remembers where everything was, so that a page is read once."""

    def __init__(self, engine: object) -> None:
        self.engine, self.seen = engine, None

    def __call__(self, image: np.ndarray, **options: object) -> object:
        result = self.engine(image, **{**options, **WITH_PLACES})
        self.seen = image.shape, result
        return result

    def __getattr__(self, name: str) -> object:
        return getattr(self.engine, name)


def read(pdf: Path) -> None:
    """Read a new invoice, for the pipeline (its text) and for the site (its boxes)."""
    for page in range(ocr.page_count(pdf)):
        engine = ocr.engine()
        if isinstance(engine, Noting):
            engine.seen = None
        ocr.read_page(pdf, page)
        if seen := getattr(engine, "seen", None):
            keep(pdf, page, *seen)
        else:
            page_boxes(pdf, page)


def full_speed() -> None:
    """Windows slows programs without a window down: an invoice then takes over three times as long."""
    if sys.platform == "win32":
        kernel = ctypes.WinDLL("kernel32")
        kernel.GetCurrentProcess.restype = ctypes.c_void_p
        # PROCESS_POWER_THROTTLING_STATE: version 1, execution speed, not throttled
        state = (ctypes.c_ulong * 3)(1, 1, 0)
        process = ctypes.c_void_p(kernel.GetCurrentProcess())
        kernel.SetProcessInformation(process, 4, state, ctypes.sizeof(state))


def start_reader(threads: int) -> None:
    """A process that only reads pages. Several of them, each on a part of the processor, are faster than one."""
    import rapidocr

    full_speed()
    site = multiprocessing.parent_process()
    if site:  # however the site was stopped, its readers end with it
        Thread(target=lambda: (site.join(), os._exit(0)), daemon=True).start()
    original, own = rapidocr.RapidOCR, {"EngineConfig.onnxruntime.intra_op_num_threads": threads}
    rapidocr.RapidOCR = lambda params=None: original(params={**own, **(params or {})})
    ocr._engine = Noting(ocr.engine())


def _read(pdf: Path) -> None:
    for page in range(ocr.page_count(pdf)):
        # A page that an older version read is read again.
        if not any("characters" in box for box in page_boxes(pdf, page)):
            read_page(pdf, page)


def main() -> None:
    from results import find_pdf, load_results

    results = sorted(load_results().values(), key=lambda r: r["disposition"] == "pay")
    pdfs = [find_pdf(result["id"]) for result in results]
    with ProcessPoolExecutor(5, initializer=start_reader, initargs=(2,)) as pool:
        for count, _ in enumerate(pool.map(_read, pdfs), 1):
            if count % 25 == 0:
                print(f"{count} of {len(pdfs)} invoices", flush=True)


if __name__ == "__main__":
    main()
