"""Reading bench: which OCR variant puts more of the true field values into the text Apertus reads?

    uv run python eval/reading_bench.py --variants base,orient --set degraded --limit 100

Prototype for docs/stream_d/B10_reading_ideas.md. It does not change the pipeline (src/panky/ocr.py is untouched);
it calls the pipeline's own reader on differently prepared page images and scores each text with the OCR-ceiling
test of src/evaluation/ocr_bench.py (one pass/fail per non-null true field, weighted like the Kaggle score).
Training invoices only (dev split, or degraded copies of dev made by `make degrade`). Never test.

Variants:
  base    the pipeline today: page at scale 3, panky.ocr.read (two readings per line)
  orient  first find the page's quarter turn (0/90/180/270, the turn whose small-scale OCR is most confident),
          then remove the residual skew (median slope of the long text boxes), then panky.ocr.read
  deskew  only the residual skew removed (no quarter turn): the real train and test pages are all portrait
  medium  like base, with RapidOCR's PP-OCRv6 medium detection and recognition models
  union   base text + orient text, one after the other (what Apertus would see if given both readings)
Texts are cached in eval/cache/reading_bench/<variant>/<id>.txt.
"""

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, "src")
from evaluation.common import ground_truths, invoice_pdf, split_ids
from evaluation.ocr_bench import TESTS, WEIGHTS, field_value, passes
from panky import ocr

CACHE = Path("eval/cache/reading_bench")
_medium = None
ONE_THREAD = {
    "EngineConfig.onnxruntime.intra_op_num_threads": 1,
    "EngineConfig.onnxruntime.inter_op_num_threads": 1,
}


def one_thread_engines() -> None:
    """The pipeline's two engines, one CPU thread each, so that the worker processes do not fight for cores."""
    from rapidocr import RapidOCR

    if ocr._engine is None:
        ocr._engine = RapidOCR(params=ONE_THREAD)
        ocr._plain_engine = RapidOCR(params={**ONE_THREAD, "Global.use_cls": False})


def quarter_turn(image: np.ndarray) -> int:
    """The counter-clockwise turn (degrees) that makes the page upright: the most confident small-scale reading."""
    small = Image.fromarray(image)
    small.thumbnail((1100, 1100))
    best, best_score = 0, -1.0
    for turn in (0, 90, 180, 270):
        result = ocr.plain_engine()(
            np.array(small.rotate(turn, expand=True, fillcolor=(255, 255, 255)))
        )
        if result.boxes is None:
            continue
        score = sum(s * len(t) for t, s in zip(result.txts, result.scores, strict=True) if s > 0.8)
        if score > best_score:
            best, best_score = turn, score
    return best


def skew_degrees(image: np.ndarray) -> float:
    """The page's residual tilt, from the median slope of its long text boxes."""
    result = ocr.plain_engine()(image)
    if result.boxes is None:
        return 0.0
    width = image.shape[1]
    slopes = [
        np.degrees(np.arctan2(b[1][1] - b[0][1], b[1][0] - b[0][0]))
        for b in result.boxes
        if b[1][0] - b[0][0] > 0.15 * width
    ]
    return float(np.median(slopes)) if len(slopes) >= 3 else 0.0


def upright(image: np.ndarray, quarter: bool = True) -> np.ndarray:
    page = Image.fromarray(image)
    turn = quarter_turn(image) if quarter else 0
    if turn:
        page = page.rotate(turn, expand=True, fillcolor=(255, 255, 255))
    small = page.copy()
    small.thumbnail((1600, 1600))
    tilt = skew_degrees(np.array(small))
    if abs(tilt) > 0.3:
        page = page.rotate(tilt, expand=True, fillcolor=(255, 255, 255), resample=Image.BICUBIC)
    return np.array(page)


def medium_read(image: np.ndarray) -> str:
    global _medium
    if _medium is None:
        from rapidocr import ModelType, RapidOCR

        _medium = (
            RapidOCR(
                params={
                    **ONE_THREAD,
                    "Det.model_type": ModelType.MEDIUM,
                    "Rec.model_type": ModelType.MEDIUM,
                }
            ),
            RapidOCR(
                params={
                    **ONE_THREAD,
                    "Det.model_type": ModelType.MEDIUM,
                    "Rec.model_type": ModelType.MEDIUM,
                    "Global.use_cls": False,
                }
            ),
        )
    boxes, texts = ocr.better_lines(_medium[0](image), _medium[1](image))
    return "\n".join(ocr.lines_from_boxes(boxes, texts))


def text_of(args: tuple[str, str, bool]) -> tuple[str, str]:
    variant, invoice_id, degraded = args
    one_thread_engines()
    path = invoice_pdf(invoice_id, degraded=degraded)
    if variant == "base" and not degraded:  # the pipeline's own cached reading
        return invoice_id, ocr.document_text(path)
    pages = []
    for i in range(ocr.page_count(path)):
        image = ocr.render(path, i, 3.0)
        if variant == "base":
            pages.append(ocr.read(image))
        elif variant == "orient":
            pages.append(ocr.read(upright(image)))
        elif variant == "deskew":
            pages.append(ocr.read(upright(image, quarter=False)))
        elif variant == "medium":
            pages.append(medium_read(image))
    return invoice_id, "\n\n".join(f"[page {i + 1}]\n{t}" for i, t in enumerate(pages))


def texts(variant: str, ids: list[str], degraded: bool, workers: int) -> dict[str, str]:
    folder = CACHE / ("degraded" if degraded else "clean") / variant
    if variant == "union":
        a, b = texts("base", ids, degraded, workers), texts("orient", ids, degraded, workers)
        return {i: a[i] + "\n\n[second reading]\n" + b[i] for i in ids}
    folder.mkdir(parents=True, exist_ok=True)
    todo = [i for i in ids if not (folder / f"{i}.txt").exists()]
    with ProcessPoolExecutor(workers) as pool:
        for invoice_id, text in pool.map(text_of, [(variant, i, degraded) for i in todo]):
            (folder / f"{invoice_id}.txt").write_text(text)
    return {i: (folder / f"{i}.txt").read_text() for i in ids}


def score(text_by_id: dict[str, str]) -> tuple[float, dict[str, float], dict[str, list[str]]]:
    truths = {t.id: t for t in ground_truths()}
    got = total = 0.0
    per_field: dict[str, list[int]] = {}
    misses: dict[str, list[str]] = {}
    for invoice_id, text in text_by_id.items():
        for name, path in TESTS:
            value = field_value(truths[invoice_id], path)
            if value is None or value == "":
                continue
            ok = passes(name, value, text)
            weight = WEIGHTS[name]
            total += weight
            got += weight * ok
            per_field.setdefault(name, [0, 0])
            per_field[name][0] += ok
            per_field[name][1] += 1
            if not ok:
                misses.setdefault(invoice_id, []).append(name)
    return got / total, {k: round(v[0] / v[1], 4) for k, v in per_field.items()}, misses


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--variants", default="base,orient,union")
    ap.add_argument("--set", choices=["clean", "degraded"], default="degraded")
    ap.add_argument("--split", default="dev")
    ap.add_argument("--limit", type=int, default=100)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument(
        "--ids",
        default=None,
        help="file with one invoice id per line (instead of the first --limit)",
    )
    args = ap.parse_args()
    ids = sorted(split_ids(args.split))
    if args.set == "degraded":
        ids = [i for i in ids if invoice_pdf(i, degraded=True).exists()]
    ids = (
        [i for i in ids if i in set(Path(args.ids).read_text().split())]
        if args.ids
        else ids[: args.limit]
    )
    out = {}
    for variant in args.variants.split(","):
        ceiling, per_field, misses = score(
            texts(variant, ids, args.set == "degraded", args.workers)
        )
        out[variant] = {
            "n": len(ids),
            "ceiling": round(ceiling, 4),
            "per_field": per_field,
            "invoices_with_a_miss": len(misses),
        }
        print(variant, json.dumps(out[variant]), flush=True)
    tag = Path(args.ids).stem if args.ids else f"{args.split}{args.limit}"
    target = Path(f"eval/reading_bench_{args.set}_{tag}.json")
    target.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
